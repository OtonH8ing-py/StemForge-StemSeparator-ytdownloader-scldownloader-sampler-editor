from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os

from ..app_logger import run_subprocess_hidden


MIN_BPM = 20.0
MAX_BPM = 320.0
MIN_TEMPO_RATIO = 0.25
MAX_TEMPO_RATIO = 4.0
MIN_SEMITONES = -24.0
MAX_SEMITONES = 24.0


@dataclass(frozen=True)
class AudioTransformSettings:
    source_bpm: float | None = None
    target_bpm: float | None = None
    semitones: float = 0.0

    @property
    def tempo_ratio(self) -> float:
        if self.source_bpm and self.target_bpm:
            return self.target_bpm / self.source_bpm
        return 1.0

    @property
    def pitch_ratio(self) -> float:
        if abs(self.semitones) < 0.001:
            return 1.0
        return 2 ** (self.semitones / 12.0)

    def is_active(self) -> bool:
        return abs(self.tempo_ratio - 1.0) > 0.001 or abs(self.pitch_ratio - 1.0) > 0.001

    def filename_suffix(self) -> str:
        parts: list[str] = []
        if self.source_bpm and self.target_bpm and abs(self.tempo_ratio - 1.0) > 0.001:
            parts.append(f"bpm_{self.target_bpm:g}")
        if abs(self.semitones) >= 0.001:
            sign = "plus" if self.semitones > 0 else "minus"
            parts.append(f"key_{sign}_{abs(self.semitones):g}st")
        return "_" + "_".join(parts) if parts else ""


def parse_optional_float(value: str) -> float | None:
    text = str(value or "").strip().replace(",", ".")
    if not text:
        return None
    return float(text)


def build_transform_settings(source_bpm_text: str, target_bpm_text: str, semitones_text: str) -> AudioTransformSettings:
    source_bpm = parse_optional_float(source_bpm_text)
    target_bpm = parse_optional_float(target_bpm_text)
    semitones = parse_optional_float(semitones_text) or 0.0

    if (source_bpm is None) != (target_bpm is None):
        raise ValueError("Both source BPM and target BPM are required to change tempo.")

    if source_bpm is not None:
        if not MIN_BPM <= source_bpm <= MAX_BPM:
            raise ValueError(f"Source BPM must be between {MIN_BPM:g} and {MAX_BPM:g}.")
        if not MIN_BPM <= target_bpm <= MAX_BPM:
            raise ValueError(f"Target BPM must be between {MIN_BPM:g} and {MAX_BPM:g}.")

        ratio = target_bpm / source_bpm
        if not MIN_TEMPO_RATIO <= ratio <= MAX_TEMPO_RATIO:
            raise ValueError("Tempo change is too extreme.")

    if not MIN_SEMITONES <= semitones <= MAX_SEMITONES:
        raise ValueError(f"Key shift must be between {MIN_SEMITONES:g} and {MAX_SEMITONES:g} semitones.")

    return AudioTransformSettings(source_bpm=source_bpm, target_bpm=target_bpm, semitones=semitones)


@lru_cache(maxsize=4)
def ffmpeg_has_rubberband(ffmpeg_executable: str) -> bool:
    try:
        result = run_subprocess_hidden([ffmpeg_executable, "-hide_banner", "-filters"])
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        return " rubberband " in output or "rubberband" in output
    except Exception:
        return False


def _atempo_chain(factor: float) -> list[str]:
    factor = max(0.01, float(factor))
    parts: list[str] = []
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    parts.append(f"atempo={factor:.6f}")
    return parts



@lru_cache(maxsize=16)
def ffmpeg_has_filter(ffmpeg_executable: str, filter_name: str) -> bool:
    try:
        result = run_subprocess_hidden([ffmpeg_executable, "-hide_banner", "-filters"])
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        return filter_name.lower() in output.lower()
    except Exception:
        return False


@lru_cache(maxsize=4)
def ffmpeg_has_realtime_editor_filters(ffmpeg_executable: str) -> bool:
    # Live BPM/key preview needs FFmpeg rubberband plus azmq for runtime commands.
    return ffmpeg_has_filter(ffmpeg_executable, "rubberband") and ffmpeg_has_filter(ffmpeg_executable, "azmq")


def build_audio_filter(settings: AudioTransformSettings, ffmpeg_executable: str) -> str | None:
    if not settings.is_active():
        return None

    tempo = settings.tempo_ratio
    pitch = settings.pitch_ratio

    if ffmpeg_has_rubberband(ffmpeg_executable):
        return f"rubberband=tempo={tempo:.8f}:pitch={pitch:.8f}"

    filters: list[str] = []

    if abs(pitch - 1.0) > 0.001:
        # Native FFmpeg fallback: shift pitch by changing sample rate, then
        # compensate duration with atempo. This is lighter than adding a new
        # dependency and keeps release builds self-contained.
        filters.append(f"asetrate=44100*{pitch:.8f}")
        filters.append("aresample=44100")
        tempo /= pitch

    if abs(tempo - 1.0) > 0.001:
        filters.extend(_atempo_chain(tempo))

    return ",".join(filters) if filters else None


def add_suffix_to_path(path: str, suffix: str) -> str:
    if not suffix:
        return path
    folder = os.path.dirname(path)
    stem, ext = os.path.splitext(os.path.basename(path))
    return os.path.join(folder, f"{stem}{suffix}{ext}")
