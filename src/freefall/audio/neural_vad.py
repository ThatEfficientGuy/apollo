"""Silero VAD v5.1.2, MIT. Each Listen session owns its recurrent state."""

from collections import deque
from hashlib import sha256
from pathlib import Path
from statistics import median

from .vad import VADEvent, rms_dbfs

DIGEST = "2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f"


class NeuralVAD:
    def __init__(self, rate=24000):
        import numpy as np
        import onnxruntime as ort

        self.np = np
        data = Path(__file__).with_name("silero_vad.onnx").read_bytes()
        if sha256(data).hexdigest() != DIGEST:
            raise ValueError("Invalid Silero VAD model")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(data, opts, providers=["CPUExecutionProvider"])
        self.rate = rate
        if rate not in (16000, 24000):
            raise ValueError("Listen requires 16 or 24 kHz")
        self.size = rate * 32 // 1000
        self.state = np.zeros((2, 1, 128), np.float32)
        self.context = np.zeros(64, np.float32)
        self.pending = bytearray()
        self.pre = deque(maxlen=12)
        self.floor = deque(maxlen=100)
        self.noise_db = -60.0
        self.active = False
        self.buf = bytearray()
        self.voiced = self.gap = self.frames = 0
        self.feedback = ""

    def probability(self, chunk):
        np = self.np
        wave = np.frombuffer(chunk, dtype="<i2").astype(np.float32) / 32768
        if self.rate == 24000:
            # 3:2 sample conversion with a short low-pass filter.
            samples = wave.reshape(-1, 3)
            wave = ((2 * samples[:, [0, 2]] + samples[:, 1:2]) / 3).ravel()
        audio = np.concatenate((self.context, wave))
        self.context = wave[-64:]
        out, self.state = self.session.run(
            None, {"input": audio[None, :], "state": self.state, "sr": np.array(16000, dtype=np.int64)}
        )
        return float(out.item())

    @property
    def utterance(self):
        return bytes(self.buf)

    def feed(self, pcm, *, emit_speech=True):
        self.pending.extend(pcm)
        events = []
        n = self.size * 2
        while len(self.pending) >= n:
            chunk = bytes(self.pending[:n])
            del self.pending[:n]
            self.frames += 1
            p = self.probability(chunk)
            now = self.frames * 0.032
            if not self.active:
                self.pre.append(chunk)
                if p < 0.15:
                    self.floor.append(rms_dbfs(chunk))
                    self.noise_db = median(self.floor)
                    if len(self.floor) == 24:
                        self.feedback = f"Room level {self.noise_db:.0f} dBFS · " + (
                            "High background noise" if self.noise_db > -35 else "Ready"
                        )
                threshold = 0.62 if self.noise_db > -35 else 0.50
                self.voiced = self.voiced + 1 if p >= threshold else 0
                if self.voiced >= 3:
                    self.active = True
                    self.buf = bytearray(b"".join(self.pre))
                    self.pre.clear()
                    events.append(VADEvent("start", t=now))
                continue
            self.buf.extend(chunk)
            self.gap = self.gap + 1 if p < 0.33 else 0
            if self.gap >= 17 or len(self.buf) >= self.rate * 40:
                events.extend(self.flush())
            elif emit_speech:
                events.append(VADEvent("speech", bytes(self.buf), now))
        return events

    def flush(self):
        if not self.active:
            return []
        pcm = bytes(self.buf)
        self.active = False
        self.voiced = self.gap = 0
        self.buf.clear()
        self.feedback = "Mic signal clear"
        if self.np.max(self.np.abs(self.np.frombuffer(pcm, dtype="<i2").astype(self.np.int32))) >= 32760:
            self.feedback = "Mic clipping · reduce input volume"
        elif rms_dbfs(pcm) < max(-45, self.noise_db + 6):
            self.feedback = "Low mic signal · move closer"
        return [VADEvent("end", pcm, self.frames * 0.032)]
