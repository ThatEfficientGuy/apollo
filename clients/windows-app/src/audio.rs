//! Push-to-talk recording: the default microphone through WASAPI (cpal),
//! mixed down to mono and resampled to the brain's PCM16 24 kHz. Recording
//! runs only while the talk keys are held; nothing is kept on disk.

#[cfg(windows)]
pub use mic::{Level, Recording, level, record};

pub const RATE: u32 = 24_000;

/// Mono, any rate in, 24 kHz PCM16 little endian out. Linear interpolation:
/// plenty for speech-to-text.
pub struct Resampler {
    step: f64,
    pos: f64,
    last: f32,
}

impl Resampler {
    pub fn new(in_rate: u32) -> Self {
        Resampler {
            step: in_rate as f64 / RATE as f64,
            pos: 0.0,
            last: 0.0,
        }
    }

    /// Feed mono samples in [-1, 1]; returns PCM16 LE bytes.
    pub fn push(&mut self, input: &[f32]) -> Vec<u8> {
        let mut out = Vec::with_capacity((input.len() as f64 / self.step) as usize * 2 + 4);
        // `pos` is relative to `last` (index -1) .. input (index 0..n).
        while self.pos < input.len() as f64 {
            let i = self.pos.floor();
            let frac = (self.pos - i) as f32;
            let i = i as isize;
            let a = if i == 0 { self.last } else { input[(i - 1) as usize] };
            let b = input[i as usize];
            let v = a + (b - a) * frac;
            let s = (v.clamp(-1.0, 1.0) * i16::MAX as f32) as i16;
            out.extend_from_slice(&s.to_le_bytes());
            self.pos += self.step;
        }
        self.pos -= input.len() as f64;
        if let Some(&l) = input.last() {
            self.last = l;
        }
        out
    }
}

/// Mix interleaved frames of `channels` down to mono.
pub fn mono(samples: &[f32], channels: usize) -> Vec<f32> {
    if channels <= 1 {
        return samples.to_vec();
    }
    samples
        .chunks(channels)
        .map(|f| f.iter().sum::<f32>() / f.len() as f32)
        .collect()
}

/// A 16-bit PCM WAV file as 24 kHz mono PCM16 LE (the `--talk-wav` test input).
pub fn wav_pcm24k(path: &str) -> Result<Vec<u8>, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("{path}: {e}"))?;
    let find = |id: &[u8]| {
        let mut i = 12;
        while i + 8 <= bytes.len() {
            let len = u32::from_le_bytes(bytes[i + 4..i + 8].try_into().unwrap()) as usize;
            if &bytes[i..i + 4] == id {
                return Some((i + 8, len.min(bytes.len() - i - 8)));
            }
            i += 8 + len + (len & 1);
        }
        None
    };
    if bytes.len() < 12 || &bytes[..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return Err(format!("{path}: not a WAV file"));
    }
    let (fmt, _) = find(b"fmt ").ok_or("WAV without a fmt chunk")?;
    let channels = u16::from_le_bytes([bytes[fmt + 2], bytes[fmt + 3]]) as usize;
    let rate = u32::from_le_bytes(bytes[fmt + 4..fmt + 8].try_into().unwrap());
    let bits = u16::from_le_bytes([bytes[fmt + 14], bytes[fmt + 15]]);
    if bits != 16 {
        return Err(format!("{path}: {bits}-bit WAV; only 16-bit PCM is read"));
    }
    let (data, len) = find(b"data").ok_or("WAV without a data chunk")?;
    let floats: Vec<f32> = bytes[data..data + len]
        .chunks_exact(2)
        .map(|b| i16::from_le_bytes([b[0], b[1]]) as f32 / i16::MAX as f32)
        .collect();
    Ok(Resampler::new(rate).push(&mono(&floats, channels.max(1))))
}

/// The microphone (WASAPI through cpal): Windows only, like the app.
#[cfg(windows)]
mod mic {
    use std::sync::Arc;
    use std::sync::atomic::{AtomicU32, Ordering};

    use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};

    use super::{Resampler, mono};

    /// A running recording. Dropping it stops the microphone.
    pub struct Recording {
        _stream: cpal::Stream,
    }

    /// The input level (RMS, 0..1) as f32 bits, for the companion's meter.
    pub type Level = Arc<AtomicU32>;

    pub fn level(l: &Level) -> f32 {
        f32::from_bits(l.load(Ordering::Relaxed))
    }

    /// Start the default microphone; `sink` gets 24 kHz PCM16 LE chunks.
    pub fn record(sink: impl Fn(Vec<u8>) + Send + 'static, level: Level) -> Result<Recording, String> {
        let host = cpal::default_host();
        let device = host.default_input_device().ok_or(
            "no microphone: connect one, or allow microphone access in Windows Settings > Privacy > Microphone",
        )?;
        let supported = device.default_input_config().map_err(|e| format!("microphone: {e}"))?;
        let format = supported.sample_format();
        let config = supported.config();
        let channels = config.channels as usize;
        let mut resampler = Resampler::new(config.sample_rate);
        let mut handle = move |floats: Vec<f32>| {
            let m = mono(&floats, channels);
            if !m.is_empty() {
                let rms = (m.iter().map(|v| v * v).sum::<f32>() / m.len() as f32).sqrt();
                level.store(rms.min(1.0).to_bits(), Ordering::Relaxed);
            }
            let pcm = resampler.push(&m);
            if !pcm.is_empty() {
                sink(pcm);
            }
        };
        let err = |e| eprintln!("microphone error: {e}");
        let stream = match format {
            cpal::SampleFormat::F32 => device.build_input_stream::<f32, _, _>(
                config,
                move |data: &[f32], _: &cpal::InputCallbackInfo| handle(data.to_vec()),
                err,
                None,
            ),
            cpal::SampleFormat::I16 => device.build_input_stream::<i16, _, _>(
                config,
                move |data: &[i16], _: &cpal::InputCallbackInfo| {
                    handle(data.iter().map(|&s| s as f32 / i16::MAX as f32).collect())
                },
                err,
                None,
            ),
            cpal::SampleFormat::U16 => device.build_input_stream::<u16, _, _>(
                config,
                move |data: &[u16], _: &cpal::InputCallbackInfo| {
                    handle(data.iter().map(|&s| (s as f32 - 32768.0) / 32768.0).collect())
                },
                err,
                None,
            ),
            other => return Err(format!("microphone sample format {other:?} is not supported")),
        }
        .map_err(|e| format!("cannot open the microphone: {e}"))?;
        stream.play().map_err(|e| format!("cannot start the microphone: {e}"))?;
        Ok(Recording { _stream: stream })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn samples(pcm: &[u8]) -> Vec<i16> {
        pcm.chunks(2).map(|b| i16::from_le_bytes([b[0], b[1]])).collect()
    }

    #[test]
    fn resampling_48k_halves_the_sample_count() {
        let mut r = Resampler::new(48_000);
        let out = r.push(&vec![0.5; 4800]);
        assert_eq!(out.len() / 2, 2400);
        assert!(samples(&out).iter().skip(1).all(|&s| (s - 16383).abs() <= 1));
    }

    #[test]
    fn resampling_keeps_its_place_across_chunks() {
        let mut whole = Resampler::new(44_100);
        let mut split = Resampler::new(44_100);
        let input: Vec<f32> = (0..4410).map(|i| (i as f32 / 50.0).sin()).collect();
        let a = whole.push(&input);
        let mut b = split.push(&input[..1000]);
        b.extend(split.push(&input[1000..]));
        assert_eq!(a, b);
    }

    #[test]
    fn stereo_mixes_to_mono() {
        assert_eq!(mono(&[1.0, 0.0, 0.5, 0.5], 2), vec![0.5, 0.5]);
        assert_eq!(mono(&[0.25], 1), vec![0.25]);
    }
}
