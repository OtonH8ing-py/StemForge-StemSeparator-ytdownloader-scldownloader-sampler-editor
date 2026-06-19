import json
import os
from pathlib import Path

from .config import APP_NAME, DEFAULT_OUTPUT_FOLDER


def get_settings_dir() -> str:
    appdata = os.getenv("APPDATA")

    if appdata:
        path = Path(appdata) / APP_NAME
    else:
        path = Path.home() / f".{APP_NAME}"

    path.mkdir(parents=True, exist_ok=True)
    return str(path)


SETTINGS_FILE = os.path.join(get_settings_dir(), "settings.json")


def load_settings() -> dict:
    if not os.path.exists(SETTINGS_FILE):
        return {}

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict):
            return data

        return {}

    except Exception:
        return {}


def save_settings(settings: dict):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def get_last_output_folder() -> str:
    settings = load_settings()
    folder = settings.get("last_output_folder")

    if folder and isinstance(folder, str) and os.path.exists(folder):
        return folder

    return DEFAULT_OUTPUT_FOLDER


def set_last_output_folder(folder: str):
    settings = load_settings()
    settings["last_output_folder"] = folder
    save_settings(settings)
