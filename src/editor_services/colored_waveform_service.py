from __future__ import annotations

import math
from pathlib import Path
import time
import wave

try:
    import numpy as np
except Exception:
    np = None


COLORED_WAVEFORM_VERSION = "v1"


def _read_wav_mono(file_path: str, max_samples: int = 1_800_000):
    if np is None:
        return [], 1

    with wave.open(str(file_path), "rb") as wf:
        channels = max(1, wf.getnchannels())
        sampwidth = wf.getsampwidth()
        rate = max(1, wf.getframerate())
        frames = wf.getnframes()
        if frames <= 0:
            return np.array([], dtype=np.float32), rate

        step = max(1, int(math.ceil(frames / max_samples)))
        raw = wf.readframes(frames)

    if sampwidth == 1:
        samples = np.frombuffer(raw, dtype=np.uint8).astype(np.float32)
        samples = (samples - 128.0) / 128.0
    elif sampwidth == 2:
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sampwidth == 4:
        samples = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        return np.array([], dtype=np.float32), rate

    if channels > 1 and samples.size >= channels:
        samples = samples[: samples.size - (samples.size % channels)]
        samples = samples.reshape(-1, channels).mean(axis=1)

    if step > 1:
        samples = samples[::step]
        rate = max(1, int(rate / step))

    return samples.astype(np.float32, copy=False), rate


def _normalize(values: list[dict]) -> list[dict]:
    max_low = max((v["low"] for v in values), default=0.0) or 1.0
    max_mid = max((v["mid"] for v in values), default=0.0) or 1.0
    max_high = max((v["high"] for v in values), default=0.0) or 1.0
    max_peak = max((v["peak"] for v in values), default=0.0) or 1.0

    out = []
    for item in values:
        low = min(1.0, (item["low"] / max_low) ** 0.62)
        mid = min(1.0, (item["mid"] / max_mid) ** 0.62)
        high = min(1.0, (item["high"] / max_high) ** 0.62)
        peak = min(1.0, (item["peak"] / max_peak) ** 0.72)
        out.append({"low": low, "mid": mid, "high": high, "peak": max(peak, low * 0.55, mid * 0.45, high * 0.35)})
    return out


def build_colored_waveform_values(file_path: str, bars: int = 640, *, cooperative: bool = True) -> list[dict]:
    """
    Waveform visual por bandas: low/mid/high/peak normalizados 0..1.

    Pensada para ejecutarse en worker y cachearse. Para previews/stems WAV evita
    librosa y analiza por FFT con numpy.
    """
    path = Path(file_path)
    if not path.exists():
        return []

    try:
        if np is None:
            return []

        samples, rate = _read_wav_mono(str(path))
        if samples.size <= 0:
            return []

        bars = max(64, int(bars or 640))
        chunk_size = max(256, int(math.ceil(samples.size / bars)))
        freqs = np.fft.rfftfreq(chunk_size, d=1.0 / rate)
        low_mask = freqs <= 250
        mid_mask = (freqs > 250) & (freqs <= 4000)
        high_mask = freqs > 4000

        window = np.hanning(chunk_size).astype(np.float32)
        values: list[dict] = []

        for index in range(bars):
            if cooperative and index and index % 64 == 0:
                time.sleep(0.001)
            start = index * chunk_size
            chunk = samples[start : start + chunk_size]
            if chunk.size <= 0:
                values.append({"low": 0.0, "mid": 0.0, "high": 0.0, "peak": 0.0})
                continue
            if chunk.size < chunk_size:
                chunk = np.pad(chunk, (0, chunk_size - chunk.size))

            peak = float(np.max(np.abs(chunk)))
            spectrum = np.abs(np.fft.rfft(chunk * window))
            values.append({
                "low": float(np.mean(spectrum[low_mask])) if np.any(low_mask) else 0.0,
                "mid": float(np.mean(spectrum[mid_mask])) if np.any(mid_mask) else 0.0,
                "high": float(np.mean(spectrum[high_mask])) if np.any(high_mask) else 0.0,
                "peak": peak,
            })

        return _normalize(values)
    except Exception:
        return []
