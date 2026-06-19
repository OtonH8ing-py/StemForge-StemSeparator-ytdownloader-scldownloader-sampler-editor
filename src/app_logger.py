import os
import sys
import time
import traceback
import platform
import subprocess
from pathlib import Path

from .config import (
    APP_NAME,
    APP_VERSION,
    BUNDLED_BIN_DIR,
    BUNDLED_FFMPEG_EXE,
    BUNDLED_FFPROBE_EXE,
    get_ffmpeg_executable,
)


def get_appdata_dir() -> str:
    """
    Carpeta persistente para logs/cache/config de usuario.
    En Windows usa AppData/Local/FastSamplerDownloaderEditor si puede.
    """
    local_appdata = os.getenv("LOCALAPPDATA")
    if local_appdata:
        base = Path(local_appdata)
    else:
        base = Path.home() / "AppData" / "Local"

    path = base / "FastSamplerDownloaderEditor"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_logs_dir() -> str:
    path = Path(get_appdata_dir()) / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_log_file() -> str:
    return str(Path(get_logs_dir()) / "app.log")


def log_to_file(message: str) -> None:
    try:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(get_log_file(), "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {message}\n")
    except Exception:
        # El sistema de logs nunca debe romper la app.
        pass


def log_exception(context: str, exc: BaseException) -> None:
    log_to_file(f"[ERROR] {context}: {exc}")
    try:
        log_to_file(traceback.format_exc())
    except Exception:
        pass


def install_global_exception_hook() -> None:
    """
    Guarda errores no controlados en app.log.
    """
    original_hook = sys.excepthook

    def hook(exc_type, exc_value, exc_traceback):
        try:
            log_to_file("[FATAL] Excepción no controlada:")
            formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
            log_to_file(formatted)
        finally:
            original_hook(exc_type, exc_value, exc_traceback)

    sys.excepthook = hook


def log_startup_environment() -> None:
    """
    Log técnico de arranque para diagnosticar fallos en PCs ajenos.
    """
    log_to_file("=" * 90)
    log_to_file(f"{APP_NAME} {APP_VERSION} iniciado")
    log_to_file(f"Python: {sys.version.replace(chr(10), ' ')}")
    log_to_file(f"Ejecutable: {sys.executable}")
    log_to_file(f"Frozen/PyInstaller: {getattr(sys, 'frozen', False)}")
    log_to_file(f"_MEIPASS: {getattr(sys, '_MEIPASS', None)}")
    log_to_file(f"Sistema: {platform.platform()}")
    log_to_file(f"Carpeta trabajo proceso: {os.getcwd()}")
    log_to_file(f"BUNDLED_BIN_DIR: {BUNDLED_BIN_DIR}")
    log_to_file(f"FFmpeg esperado: {BUNDLED_FFMPEG_EXE} | existe={os.path.exists(BUNDLED_FFMPEG_EXE)}")
    log_to_file(f"FFprobe esperado: {BUNDLED_FFPROBE_EXE} | existe={os.path.exists(BUNDLED_FFPROBE_EXE)}")
    log_to_file(f"FFmpeg usado por subprocess: {get_ffmpeg_executable()}")


def get_subprocess_creationflags() -> int:
    """
    Evita ventanas CMD parpadeando al ejecutar FFmpeg/ffprobe en Windows.
    """
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def run_subprocess_hidden(command: list[str], timeout: float | None = None) -> subprocess.CompletedProcess:
    """
    Ejecuta procesos externos sin ventana CMD en Windows y capturando error para log.
    """
    start = time.perf_counter()
    log_to_file("[SUBPROCESS] START " + " ".join(f'"{x}"' if " " in str(x) else str(x) for x in command))

    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=get_subprocess_creationflags(),
        )
        elapsed = time.perf_counter() - start
        log_to_file(f"[SUBPROCESS] END returncode={result.returncode} elapsed={elapsed:.2f}s")

        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            stdout = (result.stdout or "").strip()
            if stderr:
                log_to_file("[SUBPROCESS] STDERR " + stderr[-3000:])
            if stdout:
                log_to_file("[SUBPROCESS] STDOUT " + stdout[-1500:])

        return result

    except Exception as exc:
        elapsed = time.perf_counter() - start
        log_to_file(f"[SUBPROCESS] EXCEPTION elapsed={elapsed:.2f}s error={exc}")
        raise
