"""
Capa futura para motores de audio.

Actualmente la app usa pygame.mixer.music mediante Player/Editor.
Esta carpeta queda preparada para evolucionar sin tocar la arquitectura de UI:

- PygameMusicEngine: motor actual de una pista global.
- Futuro: motor multipista para stems/mezclador.
"""

from .engine_types import AudioEngineCapabilities

__all__ = ["AudioEngineCapabilities"]
