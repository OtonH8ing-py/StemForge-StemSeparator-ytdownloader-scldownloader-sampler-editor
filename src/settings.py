import json
import os
from pathlib import Path

from .config import APP_NAME, DEFAULT_OUTPUT_FOLDER

DEFAULT_LANGUAGE = "es"
SUPPORTED_LANGUAGES = {"es", "en"}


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


def is_writable_folder(folder: str) -> bool:
    try:
        path = Path(folder)
        path.mkdir(parents=True, exist_ok=True)
        test_file = path / ".stemforge_write_test"
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("ok")
        test_file.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def save_settings(settings: dict):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def get_last_output_folder() -> str:
    settings = load_settings()
    folder = settings.get("last_output_folder")

    if folder and isinstance(folder, str) and is_writable_folder(folder):
        return folder

    return DEFAULT_OUTPUT_FOLDER


def set_last_output_folder(folder: str) -> bool:
    if not is_writable_folder(folder):
        return False
    settings = load_settings()
    settings["last_output_folder"] = folder
    save_settings(settings)
    return True


def should_show_welcome() -> bool:
    settings = load_settings()
    return bool(settings.get("show_welcome_on_startup", True))


def set_show_welcome(show: bool) -> None:
    settings = load_settings()
    settings["show_welcome_on_startup"] = bool(show)
    save_settings(settings)


def get_language() -> str:
    settings = load_settings()
    language = settings.get("language", DEFAULT_LANGUAGE)
    if isinstance(language, str) and language in SUPPORTED_LANGUAGES:
        return language
    return DEFAULT_LANGUAGE


def has_saved_language() -> bool:
    settings = load_settings()
    return settings.get("language") in SUPPORTED_LANGUAGES


def set_language(language: str) -> str:
    normalized = language if language in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
    settings = load_settings()
    settings["language"] = normalized
    save_settings(settings)
    return normalized
