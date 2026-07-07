from __future__ import annotations

import json
import sys
from pathlib import Path
from threading import RLock

_DEFAULT_LANGUAGE = "es"
_SUPPORTED_LANGUAGES = {"es", "en"}
_lock = RLock()
_current_language = _DEFAULT_LANGUAGE
_cache: dict[str, dict[str, str]] = {}


def _safe_language(language_code: str | None) -> str:
    code = (language_code or _DEFAULT_LANGUAGE).strip().lower()
    return code if code in _SUPPORTED_LANGUAGES else _DEFAULT_LANGUAGE


def _candidate_locale_dirs() -> list[Path]:
    """
    Devuelve rutas posibles para los JSON de idioma.

    En desarrollo:
      src/i18n/locales/

    En PyInstaller onedir:
      _internal/src/i18n/locales/
      _internal/i18n/locales/

    En builds raros/compatibilidad:
      carpeta del exe/src/i18n/locales/
    """
    here = Path(__file__).resolve().parent
    candidates = [here / "locales"]

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        base = Path(meipass)
        candidates.extend([
            base / "src" / "i18n" / "locales",
            base / "i18n" / "locales",
            base / "locales",
        ])

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend([
            exe_dir / "_internal" / "src" / "i18n" / "locales",
            exe_dir / "_internal" / "i18n" / "locales",
            exe_dir / "src" / "i18n" / "locales",
            exe_dir / "i18n" / "locales",
        ])

    # Quita duplicados manteniendo orden.
    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _locale_path(language_code: str) -> Path | None:
    filename = f"{language_code}.json"
    for directory in _candidate_locale_dirs():
        path = directory / filename
        if path.exists():
            return path
    return None


def load_language(language_code: str) -> dict[str, str]:
    """Load a locale JSON file. Invalid/missing files return an empty catalog."""
    code = _safe_language(language_code)
    with _lock:
        if code in _cache:
            return _cache[code]

        path = _locale_path(code)
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path else {}
        except Exception:
            data = {}

        if not isinstance(data, dict):
            data = {}

        catalog = {str(key): str(value) for key, value in data.items()}
        _cache[code] = catalog
        return catalog


def set_language(language_code: str) -> str:
    """Set active language and return the normalized language code."""
    global _current_language
    with _lock:
        _current_language = _safe_language(language_code)
        load_language(_current_language)
        load_language(_DEFAULT_LANGUAGE)
        return _current_language


def get_language() -> str:
    return _current_language


def t(message_key: str, **kwargs) -> str:
    """Translate a key with Spanish fallback and safe placeholder formatting."""
    with _lock:
        active = load_language(_current_language)
        fallback = load_language(_DEFAULT_LANGUAGE)
        template = active.get(message_key) or fallback.get(message_key) or message_key
    try:
        return template.format(**kwargs)
    except Exception:
        return template


set_language(_DEFAULT_LANGUAGE)
