from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CachePaths:
    root: Path
    previews: Path
    analysis_audio: Path
    waveforms: Path
    stems: Path
    temp: Path


def build_cache_paths(root: str | Path) -> CachePaths:
    root_path = Path(root)
    return CachePaths(
        root=root_path,
        previews=root_path / "previews",
        analysis_audio=root_path / "analysis_audio",
        waveforms=root_path / "waveforms",
        stems=root_path / "stems",
        temp=root_path / "tmp",
    )
