from __future__ import annotations

import json
from pathlib import Path
from threading import RLock

_DEFAULT_LANGUAGE = "es"
_SUPPORTED_LANGUAGES = {"es", "en"}
_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
_lock = RLock()
_current_language = _DEFAULT_LANGUAGE
_cache: dict[str, dict[str, str]] = {}


def _safe_language(language_code: str | None) -> str:
    code = (language_code or _DEFAULT_LANGUAGE).strip().lower()
    return code if code in _SUPPORTED_LANGUAGES else _DEFAULT_LANGUAGE


def load_language(language_code: str) -> dict[str, str]:
    """Load a locale JSON file. Invalid/missing files return an empty catalog."""
    code = _safe_language(language_code)
    with _lock:
        if code in _cache:
            return _cache[code]
        path = _LOCALES_DIR / f"{code}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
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
