from __future__ import annotations

from .translator import t


DOWNLOAD_FORMAT_KEYS = {
    "Mejor audio original": "format.best_audio",
}

EXPORT_FORMAT_KEYS = {
    "FLAC sin pérdida": "format.flac_lossless",
    "WAV sin pérdida": "format.wav_lossless",
    "MP3 320 kbps": "format.mp3_320",
    "M4A AAC 256 kbps": "format.m4a_aac_256",
    "OGG Vorbis alta": "format.ogg_vorbis_high",
}


def display_download_format(value: str) -> str:
    return t(DOWNLOAD_FORMAT_KEYS.get(value, value))


def internal_download_format(display: str) -> str:
    for value in DOWNLOAD_FORMAT_KEYS:
        if display == display_download_format(value):
            return value
    return display


def display_export_format(value: str) -> str:
    return t(EXPORT_FORMAT_KEYS.get(value, value))


def internal_export_format(display: str) -> str:
    for value in EXPORT_FORMAT_KEYS:
        if display == display_export_format(value):
            return value
    return display
