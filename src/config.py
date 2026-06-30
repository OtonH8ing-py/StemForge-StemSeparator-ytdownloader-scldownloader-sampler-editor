import os
import sys
from pathlib import Path

APP_NAME = "FastSamplerDownloaderEditor"
APP_SHORT_NAME = "FSDLE"
APP_VERSION = "0.6.14.0-rc1"
APP_AUTHOR = "OtonH8ing-py"
APP_COPYRIGHT = "Copyright 2026 OtonH8ing-py. MIT License."
APP_CONTACT = "adrianoton99@outlook.es"

DEFAULT_OUTPUT_FOLDER = os.path.join(
    os.path.expanduser("~"),
    "Downloads",
    "Descargas_Local"
)

PLATFORMS = ["YouTube", "SoundCloud"]

YOUTUBE_FORMATS = [
    "Mejor audio original",
    "MP3 320",
    "M4A",
    "WAV",
    "FLAC",
    "MP4",
]

SOUNDCLOUD_FORMATS = [
    "Mejor audio original",
    "MP3 320",
    "M4A",
    "WAV",
    "FLAC",
]

VALID_MEDIA_EXTENSIONS = (
    ".mp3",
    ".m4a",
    ".wav",
    ".flac",
    ".opus",
    ".ogg",
    ".webm",
    ".mp4",
)

SEEK_BAR_WIDTH = 820
SEEK_BAR_HEIGHT = 38

PLAYER_TEMP_FOLDER = os.path.join(
    Path(os.getenv("TEMP", Path.home())),
    "FSDLEPlayer"
)


def get_app_base_path() -> str:
    """
    Devuelve la carpeta base de recursos de la app.

    - Desarrollo:
      FastSamplerDownloaderEditor/
        app.py
        src/
        bin/

    - PyInstaller --onedir moderno:
      dist/FastSamplerDownloaderEditor/
        FastSamplerDownloaderEditor.exe
        _internal/
          bin/
          assets/
    """
    if getattr(sys, "frozen", False):
        # En PyInstaller onedir, los datos suelen vivir en _internal.
        # sys._MEIPASS apunta justo a esa carpeta.
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))

    return str(Path(__file__).resolve().parent.parent)


def get_app_runtime_path() -> str:
    """
    Carpeta externa de ejecución.

    En PyInstaller onedir es la carpeta donde está el .exe. La usamos para
    recursos grandes/copias portables que no conviene meter en _internal,
    como .venv_demucs y .venv_mdx.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)

    return str(Path(__file__).resolve().parent.parent)


APP_BASE_PATH = get_app_base_path()
APP_RUNTIME_PATH = get_app_runtime_path()
BUNDLED_BIN_DIR = os.path.join(APP_BASE_PATH, "bin")

BUNDLED_FFMPEG_EXE = os.path.join(BUNDLED_BIN_DIR, "ffmpeg.exe")
BUNDLED_FFPROBE_EXE = os.path.join(BUNDLED_BIN_DIR, "ffprobe.exe")

MODELS_DIR = os.path.join(APP_BASE_PATH, "models")
MDX_MODELS_DIR = os.path.join(MODELS_DIR, "mdx")


def get_mdx_models_dir() -> str:
    return MDX_MODELS_DIR


def get_ffmpeg_location() -> str | None:
    """
    yt-dlp acepta una carpeta en ffmpeg_location.
    Si existe bin/ffmpeg.exe dentro del proyecto/app, usamos esa carpeta.
    Si no existe, devolvemos None para que use FFmpeg desde PATH.
    """
    if os.path.exists(BUNDLED_FFMPEG_EXE):
        return BUNDLED_BIN_DIR

    return None


def get_ffmpeg_executable() -> str:
    """
    Para subprocess necesitamos el ejecutable concreto.
    Si existe bin/ffmpeg.exe, usamos ese.
    Si no, usamos 'ffmpeg' desde PATH.
    """
    if os.path.exists(BUNDLED_FFMPEG_EXE):
        return BUNDLED_FFMPEG_EXE

    return "ffmpeg"


# Logs de rendimiento. Mantener desactivado en builds publicas.
ENABLE_PERF_LOGS = False
