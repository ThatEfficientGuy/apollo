//! Reads the text on the screen with Windows' own reader (Windows.Media.Ocr,
//! on this PC, nothing is sent anywhere), and watches for a moment what moves.
//! The picture is the one of `clear`: this program's own windows are not in it.

use std::cell::RefCell;
use std::time::Duration;

use freefall_client_core::backend::Sight;
use freefall_client_core::protocol::{AxText, AxWindow};
use windows::Globalization::Language;
use windows::Graphics::Imaging::{BitmapPixelFormat, SoftwareBitmap};
use windows::Media::Ocr::OcrEngine;
use windows::Storage::Streams::DataWriter;
use windows::System::UserProfile::GlobalizationPreferences;
use windows::Win32::Graphics::Gdi::{
    BI_RGB, BITMAPINFO, BITMAPINFOHEADER, BitBlt, CAPTUREBLT, CreateCompatibleBitmap, CreateCompatibleDC,
    DIB_RGB_COLORS, DeleteDC, DeleteObject, GetDC, GetDIBits, ReleaseDC, SRCCOPY, SelectObject,
};
use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::Win32::UI::WindowsAndMessaging::GetForegroundWindow;
use windows::core::HSTRING;

use super::{clear, probe};
use crate::frame::Bgra;
use crate::sight::{self, Word};
use crate::uia;

fn why(e: windows::core::Error) -> String {
    format!("sight: {}", e.message())
}

fn engine() -> Result<OcrEngine, String> {
    let can: Vec<Language> = OcrEngine::AvailableRecognizerLanguages()
        .map_err(why)?
        .into_iter()
        .collect();
    let tags: Vec<String> = can
        .iter()
        .filter_map(|l| l.LanguageTag().ok().map(|t| t.to_string()))
        .collect();
    let mine: Vec<String> = GlobalizationPreferences::Languages()
        .map(|v| v.into_iter().map(|t| t.to_string()).collect())
        .unwrap_or_default();
    sight::reading_order(&mine, &tags)
        .iter()
        .find_map(|t| {
            Language::CreateLanguage(&HSTRING::from(t.as_str()))
                .and_then(|l| OcrEngine::TryCreateFromLanguage(&l))
                .ok()
        })
        .ok_or_else(|| "sight: Windows has no text reader for your languages".into())
}

thread_local! {
    static ENGINE: RefCell<Option<OcrEngine>> = const { RefCell::new(None) };
}

/// Whether this Windows has a text reader for one of the user's languages.
pub fn ready() -> bool {
    engine().is_ok()
}

fn words(img: &Bgra) -> Result<Vec<Vec<Word>>, String> {
    let engine = ENGINE.with(|e| -> Result<OcrEngine, String> {
        let mut e = e.borrow_mut();
        if e.is_none() {
            *e = Some(engine()?);
        }
        Ok(e.as_ref().unwrap().clone())
    })?;
    let writer = DataWriter::new().map_err(why)?;
    writer.WriteBytes(&img.data).map_err(why)?;
    let bitmap = SoftwareBitmap::CreateCopyFromBuffer(
        &writer.DetachBuffer().map_err(why)?,
        BitmapPixelFormat::Bgra8,
        img.width as i32,
        img.height as i32,
    )
    .map_err(why)?;
    let read = engine.RecognizeAsync(&bitmap).and_then(|r| r.join()).map_err(why)?;
    let mut out = Vec::new();
    for line in read.Lines().map_err(why)? {
        let mut words = Vec::new();
        for w in line.Words().map_err(why)? {
            let r = w.BoundingRect().map_err(why)?;
            words.push((
                w.Text().map_err(why)?.to_string(),
                [r.X, r.Y, r.Width, r.Height].map(f64::from),
            ));
        }
        out.push(words);
    }
    Ok(out)
}

/// The text of a picture, in its own pixels. Read twice, at two sizes: each
/// misses words the other one finds ("Catégories" in a menu of Steam's).
pub fn text(img: &Bgra) -> Result<Vec<Word>, String> {
    let most = OcrEngine::MaxImageDimension().unwrap_or(2600).min(4000);
    let doubled = img.width.max(img.height) * 2 <= most;
    let read = |img: &Bgra, scale: f64| -> Result<Vec<Word>, String> {
        let mut out: Vec<Word> = words(img)?.into_iter().flat_map(sight::pieces).collect();
        for (_, r) in &mut out {
            *r = r.map(|v| v / scale);
        }
        Ok(out)
    };
    if !doubled {
        return read(img, 1.0);
    }
    let (large, plain) = std::thread::scope(|s| {
        let plain = s.spawn(|| {
            // SAFETY: this thread's own apartment, for the calls below.
            unsafe {
                let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
            }
            read(img, 1.0)
        });
        (read(&sight::double(img), 2.0), plain.join())
    });
    Ok(sight::both(large?, plain.ok().and_then(Result::ok).unwrap_or_default()))
}

/// The screen inside `[left, top, right, bottom]`, without our own windows.
fn picture(rect: [i32; 4]) -> Option<Bgra> {
    clear::picture(rect).or_else(|| copied(rect))
}

/// The ordinary way, where Windows has no magnifier: our windows are kept
/// out of every capture then.
pub(super) fn copied([left, top, right, bottom]: [i32; 4]) -> Option<Bgra> {
    let (w, h) = (right - left, bottom - top);
    if w <= 0 || h <= 0 {
        return None;
    }
    // SAFETY: every handle is made and freed here; the buffer has w*h*4 bytes.
    unsafe {
        let screen = GetDC(None);
        let dc = CreateCompatibleDC(Some(screen));
        let bmp = CreateCompatibleBitmap(screen, w, h);
        let old = SelectObject(dc, bmp.into());
        let ok = BitBlt(dc, 0, 0, w, h, Some(screen), left, top, SRCCOPY | CAPTUREBLT).is_ok();
        SelectObject(dc, old);
        let mut info = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: w,
                biHeight: -h,
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB.0,
                ..Default::default()
            },
            ..Default::default()
        };
        let mut data = vec![0u8; w as usize * h as usize * 4];
        let rows = GetDIBits(
            dc,
            bmp,
            0,
            h as u32,
            Some(data.as_mut_ptr().cast()),
            &mut info,
            DIB_RGB_COLORS,
        );
        let _ = DeleteObject(bmp.into());
        let _ = DeleteDC(dc);
        ReleaseDC(None, screen);
        (ok && rows == h).then_some(Bgra {
            width: w as u32,
            height: h as u32,
            data,
        })
    }
}

/// The windows on this screen, the one requests are about first.
fn windows_on(region: [f64; 4], frame: [u32; 2]) -> Vec<AxWindow> {
    let front = probe::front();
    let mut all = probe::windows();
    all.sort_by_key(|(h, _)| *h != front.0 as isize);
    let me = std::process::id();
    all.into_iter()
        .filter(|(_, w)| w.on_screen && w.owner.pid != me && w.rect[2] >= 40.0 && w.rect[3] >= 24.0)
        .take(12)
        .map(|(h, w)| {
            let [x, y, width, height] = uia::frame_rect(w.rect, region, frame);
            AxWindow {
                title: probe::title(h),
                app: probe::image_path(w.owner.pid)
                    .and_then(|p| {
                        std::path::Path::new(&p)
                            .file_stem()
                            .map(|s| s.to_string_lossy().into_owned())
                    })
                    .unwrap_or_default(),
                front: h == front.0 as isize,
                x,
                y,
                w: width,
                h: height,
            }
        })
        .collect()
}

const LOOKS: u32 = 4;
const BETWEEN: Duration = Duration::from_millis(110);

pub fn look(region: [f64; 4], frame: [u32; 2], read: bool, watch: bool) -> Option<Sight> {
    let [x, y, w, h] = region;
    let screen = [x as i32, y as i32, (x + w) as i32, (y + h) as i32];
    let mut out = Sight {
        windows: windows_on(region, frame),
        ..Default::default()
    };
    let first = picture(screen)?;
    if read {
        out.text = text(&first)
            .ok()?
            .into_iter()
            .take(sight::MOST_TEXT)
            .map(|(text, r)| {
                let [x, y, w, h] = uia::frame_rect([r[0] + region[0], r[1] + region[1], r[2], r[3]], region, frame);
                AxText {
                    text,
                    x,
                    y,
                    w: w.max(1),
                    h: h.max(1),
                }
            })
            .collect();
    }
    if watch {
        // Only the window in front: a clock elsewhere is nobody's video.
        // SAFETY: a plain query.
        let there = probe::windows()
            .into_iter()
            .find(|(h, _)| *h == probe::front().0 as isize || *h == unsafe { GetForegroundWindow() }.0 as isize)
            .map(|(_, w)| w.rect);
        let [wx, wy, ww, wh] = there.unwrap_or(region);
        let area = [
            (wx as i32).max(screen[0]),
            (wy as i32).max(screen[1]),
            ((wx + ww) as i32).min(screen[2]),
            ((wy + wh) as i32).min(screen[3]),
        ];
        let mut shots = Vec::new();
        for i in 0..LOOKS {
            if i > 0 {
                std::thread::sleep(BETWEEN);
            }
            shots.push(picture(area)?);
        }
        out.moving = sight::moving(&shots)
            .into_iter()
            .map(|[x, y, w, h]| {
                uia::frame_rect(
                    [
                        (x + area[0] as i64) as f64,
                        (y + area[1] as i64) as f64,
                        w as f64,
                        h as f64,
                    ],
                    region,
                    frame,
                )
            })
            .collect();
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `SIGHT=picture.bmp`: reads a picture (24 or 32 bit BMP) and prints it.
    #[test]
    #[ignore]
    fn read_a_picture() {
        super::super::init().unwrap();
        let path = std::env::var("SIGHT").expect("SIGHT=picture.bmp");
        let b = std::fs::read(path).unwrap();
        let int = |i: usize| i32::from_le_bytes(b[i..i + 4].try_into().unwrap());
        let (at, w, h, bits) = (int(10) as usize, int(18) as usize, int(22), b[28] as usize);
        let (rows, up) = (h.unsigned_abs() as usize, h > 0);
        let stride = (w * bits / 8 + 3) & !3;
        let mut data = Vec::with_capacity(w * rows * 4);
        for y in 0..rows {
            let row = at + stride * if up { rows - 1 - y } else { y };
            for x in 0..w {
                let p = row + x * bits / 8;
                data.extend_from_slice(&[b[p], b[p + 1], b[p + 2], 255]);
            }
        }
        let img = Bgra {
            width: w as u32,
            height: rows as u32,
            data,
        };
        for _ in 0..2 {
            let t = std::time::Instant::now();
            let found = text(&img).unwrap();
            println!("{} pieces in {:?}", found.len(), t.elapsed());
        }
        for (t, r) in text(&img).unwrap() {
            println!("{:4.0},{:4.0} {:4.0}x{:3.0}  {t}", r[0], r[1], r[2], r[3]);
        }
    }

    #[test]
    #[ignore]
    fn look_at_this_screen() {
        super::super::init().unwrap();
        let t = std::time::Instant::now();
        let s = look([0.0, 0.0, 1920.0, 1080.0], [1920, 1080], true, true).expect("a look");
        println!(
            "{} texts, {} windows, moving {:?}, {:?}",
            s.text.len(),
            s.windows.len(),
            s.moving,
            t.elapsed()
        );
        for w in s.windows {
            println!(
                "{} {:?} front={} {},{} {}x{}",
                w.app,
                w.title.chars().take(12).collect::<String>(),
                w.front,
                w.x,
                w.y,
                w.w,
                w.h
            );
        }
    }
}
