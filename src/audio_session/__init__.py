"""
Audio Session Manager.

Capa central para coordinar quién usa el mixer global de pygame:
- reproductor inferior;
- editor de pista;
- futuras herramientas de audio.

La app sigue usando pygame.mixer.music, pero el foco/estado queda registrado
en un único sitio.
"""
from .audio_session_manager import AudioSessionManager, AudioOwner

__all__ = ["AudioSessionManager", "AudioOwner"]
