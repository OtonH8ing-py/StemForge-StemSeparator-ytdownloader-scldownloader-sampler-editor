from __future__ import annotations

import os

from ..utils import format_time


EXPORT_FORMATS = [
    "FLAC sin pérdida",
    "WAV sin pérdida",
    "MP3 320 kbps",
    "M4A AAC 256 kbps",
    "OGG Vorbis alta",
]


def get_export_settings(selected_format: str) -> tuple[str, list[str]]:
    """
    Devuelve extensión y argumentos de FFmpeg.

    FLAC/WAV no mejoran la fuente original, pero evitan pérdida adicional.
    MP3/M4A/OGG son útiles por compatibilidad/tamaño.
    """
    if selected_format == "WAV sin pérdida":
        return "wav", ["-c:a", "pcm_s16le"]

    if selected_format == "MP3 320 kbps":
        return "mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]

    if selected_format == "M4A AAC 256 kbps":
        return "m4a", ["-c:a", "aac", "-b:a", "256k"]

    if selected_format == "OGG Vorbis alta":
        return "ogg", ["-c:a", "libvorbis", "-q:a", "7"]

    return "flac", ["-c:a", "flac", "-compression_level", "8"]


def get_unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path

    folder = os.path.dirname(path)
    stem, ext = os.path.splitext(os.path.basename(path))
    counter = 2

    while True:
        candidate = os.path.join(folder, f"{stem}_{counter}{ext}")
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def build_cut_output_path(
    input_path: str,
    folder: str,
    start_time: float,
    end_time: float,
    selected_format: str,
) -> tuple[str, list[str]]:
    extension, ffmpeg_audio_args = get_export_settings(selected_format)

    base_name = os.path.splitext(os.path.basename(input_path))[0]
    safe_start = format_time(start_time).replace(":", "-")
    safe_end = format_time(end_time).replace(":", "-")

    output_path = os.path.join(
        folder,
        f"{base_name}_recorte_{safe_start}_{safe_end}.{extension}"
    )

    return get_unique_path(output_path), ffmpeg_audio_args
