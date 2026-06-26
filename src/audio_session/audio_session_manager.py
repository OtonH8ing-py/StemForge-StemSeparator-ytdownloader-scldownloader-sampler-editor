from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..app_logger import log_to_file
from ..perf_logger import perf_log


AudioOwner = Literal["none", "player", "editor", "tool", "stems"]


@dataclass(slots=True)
class AudioSessionSnapshot:
    owner: AudioOwner
    loaded_file: str | None
    last_owner: AudioOwner


class AudioSessionManager:
    """
    Registro central del foco de audio de la aplicación.

    Importante:
    - No reproduce audio directamente.
    - No depende de Tkinter.
    - No conoce detalles de Player/TrackEditor.
    - Sirve para evitar estados fantasma cuando varias partes usan pygame.mixer.music.

    v35.13.1:
    - Logs menos ruidosos: solo escribe cuando cambia owner/archivo o cuando el
      motivo es importante.
    - Mantiene una opción verbose para depuración futura.
    """

    IMPORTANT_REASONS = {
        "player_loaded",
        "player_play_load",
        "editor_loaded",
        "editor_stop",
        "editor_end",
        "player_new_load",
        "manual",
        "error",
    }

    def __init__(self, verbose: bool = False):
        self.owner: AudioOwner = "none"
        self.loaded_file: str | None = None
        self.last_owner: AudioOwner = "none"
        self.verbose = verbose

    def snapshot(self) -> AudioSessionSnapshot:
        return AudioSessionSnapshot(
            owner=self.owner,
            loaded_file=self.loaded_file,
            last_owner=self.last_owner,
        )

    def _should_log(self, previous: AudioOwner, owner: AudioOwner, loaded_file: str | None, reason: str) -> bool:
        if self.verbose:
            return True
        if previous != owner:
            return True
        if self.loaded_file != loaded_file:
            return True
        if reason in self.IMPORTANT_REASONS:
            return True
        return False

    def claim(self, owner: AudioOwner, loaded_file: str | None = None, reason: str = ""):
        previous = self.owner
        previous_file = self.loaded_file
        should_log = self.verbose or previous != owner or previous_file != loaded_file or reason in self.IMPORTANT_REASONS

        self.owner = owner
        self.loaded_file = loaded_file
        self.last_owner = owner

        if should_log:
            log_to_file(
                f"[AUDIO_SESSION] claim owner={owner} previous={previous} "
                f"file={loaded_file} reason={reason}"
            )
            perf_log("audio_session.claim", owner=owner, previous=previous, reason=reason)

    def release(self, owner: AudioOwner | None = None, reason: str = ""):
        if owner is not None and self.owner != owner:
            return

        previous = self.owner
        previous_file = self.loaded_file

        self.owner = "none"
        self.loaded_file = None

        should_log = self.verbose or previous != "none" or reason in self.IMPORTANT_REASONS
        if should_log:
            log_to_file(
                f"[AUDIO_SESSION] release owner={previous} requested_by={owner} "
                f"file={previous_file} reason={reason}"
            )
            perf_log("audio_session.release", owner=previous, reason=reason)

    def is_owner(self, owner: AudioOwner) -> bool:
        return self.owner == owner

    def is_loaded(self, owner: AudioOwner, loaded_file: str | None) -> bool:
        return self.owner == owner and self.loaded_file == loaded_file

    def clear_stale(self, reason: str = ""):
        previous = self.owner
        previous_file = self.loaded_file

        self.owner = "none"
        self.loaded_file = None

        log_to_file(
            f"[AUDIO_SESSION] clear_stale previous={previous} "
            f"file={previous_file} reason={reason}"
        )
        perf_log("audio_session.clear_stale", previous=previous, reason=reason)
