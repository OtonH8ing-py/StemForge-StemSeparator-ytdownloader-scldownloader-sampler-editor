from __future__ import annotations

import os
import time

import pygame


class EditorAudioFocus:
    """
    Pequeño servicio para centralizar el uso de pygame.mixer.music desde el editor.

    De momento sigue compartiendo mixer con el reproductor, pero la lógica queda
    separada para que en el futuro podamos cambiar a canales propios u otro motor
    sin ensuciar TrackEditor.
    """

    def __init__(self):
        self.has_focus = False
        self.loaded_preview_file = None
        self.play_start_offset = 0.0
        self.play_wall_time = 0.0

    def stop(self, release_focus: bool = True):
        if self.has_focus:
            pygame.mixer.music.stop()

        if release_focus:
            self.has_focus = False
            self.loaded_preview_file = None

    def ensure_loaded(self, preview_file: str, stop_main_player, audio_session=None):
        # Si el reproductor ha cargado otra cosa en pygame, puede quedar una marca
        # stale de foco. Solo reutilizamos si el preview del editor sigue siendo el mismo.
        session_has_editor = False
        try:
            session_has_editor = bool(
                audio_session and audio_session.is_loaded("editor", preview_file)
            )
        except Exception:
            session_has_editor = False

        if self.has_focus and self.loaded_preview_file == preview_file and session_has_editor:
            return

        stop_main_player()
        pygame.mixer.music.stop()

        if preview_file and os.path.exists(preview_file):
            pygame.mixer.music.load(preview_file)
            self.loaded_preview_file = preview_file
        else:
            self.loaded_preview_file = None

        self.has_focus = True
        try:
            if audio_session:
                audio_session.claim("editor", preview_file, reason="editor_loaded")
        except Exception:
            pass

    def play(self, seconds: float):
        pygame.mixer.music.play(start=seconds)
        self.play_start_offset = seconds
        self.play_wall_time = time.time()

    def current_position(self, end_time: float) -> float:
        elapsed = time.time() - self.play_wall_time
        return min(end_time, self.play_start_offset + elapsed)
