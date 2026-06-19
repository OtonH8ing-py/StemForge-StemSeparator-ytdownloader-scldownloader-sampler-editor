import os
import subprocess
from pathlib import Path

from .config import VALID_MEDIA_EXTENSIONS
from .app_logger import get_subprocess_creationflags, log_to_file


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def format_time(seconds: float) -> str:
    seconds = int(max(0, seconds))
    minutes = seconds // 60
    seconds = seconds % 60
    return f"{minutes:02d}:{seconds:02d}"


def open_folder(path: str) -> None:
    ensure_dir(path)
    log_to_file(f"Abriendo carpeta: {path}")
    subprocess.Popen(["explorer", path], creationflags=get_subprocess_creationflags())


def get_media_files(folder: str) -> dict[str, float]:
    files = {}

    if not os.path.exists(folder):
        return files

    for filename in os.listdir(folder):
        path = os.path.join(folder, filename)

        if os.path.isfile(path) and filename.lower().endswith(VALID_MEDIA_EXTENSIONS):
            files[path] = os.path.getmtime(path)

    return files


def detect_new_file(before_files: dict[str, float], after_files: dict[str, float]) -> str | None:
    new_paths = [path for path in after_files if path not in before_files]

    if new_paths:
        return max(new_paths, key=lambda path: after_files[path])

    if after_files:
        return max(after_files, key=lambda path: after_files[path])

    return None


def platform_output_folder(base_folder: str, platform: str) -> str:
    platform_folder = platform.replace(" ", "_")
    output_path = os.path.join(base_folder, platform_folder)
    ensure_dir(output_path)
    return output_path
