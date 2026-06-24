from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AudioEngineCapabilities:
    """
    Describe qué puede hacer un motor de audio.

    De momento es documentación/contrato interno para preparar stems sin acoplar
    la app a pygame para siempre.
    """

    name: str
    single_track: bool = True
    multi_track: bool = False
    seek: bool = True
    volume: bool = True
    stem_preview: bool = False
    realtime_mix: bool = False


PYGAME_MUSIC_CAPABILITIES = AudioEngineCapabilities(
    name="pygame.mixer.music",
    single_track=True,
    multi_track=False,
    seek=True,
    volume=True,
    stem_preview=False,
    realtime_mix=False,
)
