from __future__ import annotations

from pathlib import Path
import re


def safe_folder_name(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", name).strip()
    clean = re.sub(r"\s+", " ", clean)
    return clean[:120] or "audio"


def build_stem_output_dir(output_root: str | Path, audio_path: str | Path) -> Path:
    audio = Path(audio_path)
    root = Path(output_root)
    return root / "Stems" / safe_folder_name(audio.stem)


def build_stem_engine_output_dir(output_root: str | Path, audio_path: str | Path, engine_name: str) -> Path:
    return build_stem_output_dir(output_root, audio_path) / safe_folder_name(engine_name)
