from __future__ import annotations

from typing import Protocol
from .stem_models import StemMode


class StemJobRequestProtocol(Protocol):
    audio_path: str
    output_root: str
    model_id: str
    mode: StemMode
    options: dict | None
