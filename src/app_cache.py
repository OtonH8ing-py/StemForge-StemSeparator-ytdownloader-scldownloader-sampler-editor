import hashlib
import json
import os
import wave
from pathlib import Path

from .app_logger import get_appdata_dir, log_to_file, run_subprocess_hidden
from .config import get_ffmpeg_executable


ANALYSIS_CACHE_VERSION = "v2"


def get_cache_dir() -> str:
    path = Path(get_appdata_dir()) / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_preview_cache_dir() -> str:
    path = Path(get_cache_dir()) / "previews"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_waveform_cache_dir() -> str:
    path = Path(get_cache_dir()) / "waveforms"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_analysis_audio_cache_dir() -> str:
    path = Path(get_cache_dir()) / "analysis_audio"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_cache_key(file_path: str) -> str:
    """
    Clave estable por ruta + tamaño + fecha de modificación.
    Si el archivo cambia, cambia la clave.
    """
    try:
        full = os.path.abspath(file_path)
        stat = os.stat(full)
        raw = f"{full}|{stat.st_size}|{stat.st_mtime_ns}"
    except Exception:
        raw = os.path.abspath(file_path)

    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()


def get_cached_preview_path(file_path: str) -> str:
    return os.path.join(get_preview_cache_dir(), f"{get_cache_key(file_path)}.wav")


def get_cached_analysis_audio_path(file_path: str) -> str:
    return os.path.join(get_analysis_audio_cache_dir(), f"{get_cache_key(file_path)}_analysis.wav")


def get_waveform_cache_path(file_path: str, bars: int = 260) -> str:
    return os.path.join(get_waveform_cache_dir(), f"{get_cache_key(file_path)}_{bars}.json")


def get_colored_waveform_cache_path(file_path: str, bars: int = 640, version: str = "v1") -> str:
    return os.path.join(get_waveform_cache_dir(), f"{get_cache_key(file_path)}_colored_{version}_{bars}.json")


def get_audio_duration_fast(audio_path: str) -> float:
    """
    Duración rápida para WAV PCM usando wave.
    Evita llamar a librosa para algo tan básico.
    """
    try:
        with wave.open(audio_path, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate <= 0:
                return 0.0
            return float(frames) / float(rate)
    except Exception:
        return 0.0


def ensure_preview_wav(file_path: str, sample_rate: int = 44100) -> tuple[str, bool]:
    """
    Convierte el archivo original a WAV cacheado solo si no existe ya.

    Devuelve:
    - ruta WAV cacheada
    - True si se generó ahora, False si ya existía
    """
    output_path = get_cached_preview_path(file_path)

    if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
        log_to_file(f"[CACHE] preview hit: {output_path}")
        return output_path, False

    tmp_path = output_path + ".tmp.wav"

    try:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    except Exception:
        pass

    command = [
        get_ffmpeg_executable(),
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        file_path,
        "-vn",
        "-ac",
        "2",
        "-ar",
        str(sample_rate),
        tmp_path,
    ]

    log_to_file(f"[CACHE] preview miss, generating: {file_path}")
    result = run_subprocess_hidden(command)

    if result.returncode != 0 or not os.path.exists(tmp_path):
        raise RuntimeError("FFmpeg no pudo preparar el audio para reproducción.")

    os.replace(tmp_path, output_path)
    return output_path, True


def ensure_analysis_wav(
    file_path: str,
    sample_rate: int = 22050,
    offset_seconds: int = 20,
    duration_seconds: int = 70,
) -> tuple[str, bool]:
    """
    Crea un WAV ligero solo para análisis musical.

    v33.11:
    - Si ya existe y tiene duración válida, se reutiliza.
    - Si el archivo es corto, analiza desde 0s.
    - Si sale un WAV vacío/corrupto, lo borra y regenera desde 0s.
    """
    output_path = get_cached_analysis_audio_path(file_path)

    def _valid_wav(path: str) -> bool:
        try:
            return os.path.exists(path) and os.path.getsize(path) > 4096 and get_audio_duration_fast(path) >= 3.0
        except Exception:
            return False

    if _valid_wav(output_path):
        log_to_file(f"[CACHE] analysis audio hit: {output_path}")
        return output_path, False

    try:
        if os.path.exists(output_path):
            os.remove(output_path)
    except Exception:
        pass

    # Si podemos estimar duración desde el preview existente, decidimos offset.
    # Para recortes cortos, offset 20s dejaba audio vacío.
    chosen_offset = offset_seconds
    try:
        preview_path = get_cached_preview_path(file_path)
        duration = get_audio_duration_fast(preview_path) if os.path.exists(preview_path) else 0.0
        if duration and duration < 60:
            chosen_offset = 0
        elif duration and duration < (offset_seconds + 20):
            chosen_offset = 0
    except Exception:
        chosen_offset = offset_seconds

    tmp_path = output_path + ".tmp.wav"

    def _run_generation(offset: int | None):
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass

        command = [
            get_ffmpeg_executable(),
            "-hide_banner",
            "-nostdin",
            "-y",
        ]

        if offset is not None and offset > 0:
            command += ["-ss", str(offset)]

        command += [
            "-t",
            str(duration_seconds),
            "-i",
            file_path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            tmp_path,
        ]

        label = f"offset={offset if offset is not None else 0}s"
        log_to_file(f"[CACHE] analysis audio miss, generating lightweight wav ({label}): {file_path}")
        return run_subprocess_hidden(command)

    result = _run_generation(chosen_offset)

    if result.returncode != 0 or not _valid_wav(tmp_path):
        log_to_file(f"[CACHE] analysis audio invalid, retrying from 0s: {file_path}")
        result = _run_generation(0)

    if result.returncode != 0 or not _valid_wav(tmp_path):
        raise RuntimeError("FFmpeg no pudo preparar un audio válido para análisis.")

    os.replace(tmp_path, output_path)
    return output_path, True

def load_waveform_cache(file_path: str, bars: int = 260):
    path = get_waveform_cache_path(file_path, bars)
    try:
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        values = data.get("values")
        if not isinstance(values, list):
            return None
        return [float(v) for v in values]
    except Exception:
        return None


def save_waveform_cache(file_path: str, values, bars: int = 260) -> None:
    path = get_waveform_cache_path(file_path, bars)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"values": list(values)}, f)
    except Exception:
        pass


def load_colored_waveform_cache(file_path: str, bars: int = 640, version: str = "v1"):
    path = get_colored_waveform_cache_path(file_path, bars, version)
    try:
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        values = data.get("values")
        if not isinstance(values, list):
            return None
        out = []
        for item in values:
            if not isinstance(item, dict):
                return None
            out.append({
                "low": float(item.get("low", 0.0)),
                "mid": float(item.get("mid", 0.0)),
                "high": float(item.get("high", 0.0)),
                "peak": float(item.get("peak", 0.0)),
            })
        return out
    except Exception:
        return None


def save_colored_waveform_cache(file_path: str, values, bars: int = 640, version: str = "v1") -> None:
    path = get_colored_waveform_cache_path(file_path, bars, version)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": version, "values": list(values)}, f)
    except Exception:
        pass


def get_analysis_cache_file() -> str:
    return os.path.join(get_cache_dir(), "analysis_cache.json")


def _load_analysis_cache() -> dict:
    try:
        path = get_analysis_cache_file()
        if not os.path.exists(path):
            return {}
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_analysis_cache(data: dict) -> None:
    try:
        with open(get_analysis_cache_file(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def get_cached_analysis(file_path: str):
    cache = _load_analysis_cache()
    item = cache.get(get_cache_key(file_path))
    if not isinstance(item, dict):
        return None
    if item.get("version") != ANALYSIS_CACHE_VERSION:
        return None
    try:
        return (
            item.get("bpm", "—"),
            item.get("key", "—"),
            item.get("camelot", "—"),
        )
    except Exception:
        return None


def set_cached_analysis(file_path: str, bpm, key_name, camelot) -> None:
    cache = _load_analysis_cache()
    cache[get_cache_key(file_path)] = {
        "version": ANALYSIS_CACHE_VERSION,
        "path": os.path.abspath(file_path),
        "bpm": bpm,
        "key": key_name,
        "camelot": camelot,
    }
    _save_analysis_cache(cache)


def delete_cached_analysis(file_path: str) -> None:
    if not file_path:
        return
    cache = _load_analysis_cache()
    key = get_cache_key(file_path)
    if key in cache:
        cache.pop(key, None)
        _save_analysis_cache(cache)


def get_cache_size_bytes() -> int:
    total = 0
    base = Path(get_cache_dir())
    try:
        for path in base.rglob("*"):
            try:
                if path.is_file():
                    total += path.stat().st_size
            except Exception:
                pass
    except Exception:
        pass
    return int(total)


def format_cache_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if value < 1024.0:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} PB"


def clear_cache() -> tuple[bool, str]:
    base = Path(get_cache_dir())
    try:
        for child in base.iterdir():
            try:
                if child.is_dir():
                    import shutil
                    shutil.rmtree(child, ignore_errors=True)
                elif child.is_file():
                    child.unlink(missing_ok=True)
            except Exception as exc:
                return False, str(exc)
        get_preview_cache_dir()
        get_waveform_cache_dir()
        get_analysis_audio_cache_dir()
        return True, "Caché limpiada correctamente."
    except Exception as exc:
        return False, str(exc)


def trim_preview_cache(max_bytes: int = 3 * 1024 * 1024 * 1024) -> None:
    folder = Path(get_preview_cache_dir())
    try:
        files = [p for p in folder.glob("*.wav") if p.is_file()]
        total = sum(p.stat().st_size for p in files)
        if total <= max_bytes:
            return
        files.sort(key=lambda p: p.stat().st_mtime)
        for path in files:
            if total <= max_bytes:
                break
            try:
                size = path.stat().st_size
                path.unlink(missing_ok=True)
                total -= size
                log_to_file(f"[CACHE] trimmed preview: {path}")
            except Exception:
                pass
    except Exception as exc:
        log_to_file(f"[CACHE] trim error: {exc}")


def get_cache_root_for_manager():
    """
    Compatibilidad para CacheManager.
    Devuelve la carpeta raíz real de caché usada por app_cache.py.
    """
    return get_cache_dir()
