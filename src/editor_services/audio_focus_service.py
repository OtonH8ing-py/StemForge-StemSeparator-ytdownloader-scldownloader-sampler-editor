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
        self.play_start_offset = 0.0
        self.play_wall_time = 0.0

    def stop(self, release_focus: bool = True):
        if self.has_focus:
            pygame.mixer.music.stop()

        if release_focus:
            self.has_focus = False

    def ensure_loaded(self, preview_file: str, stop_main_player):
        if self.has_focus:
            return

        stop_main_player()
        pygame.mixer.music.stop()

        if preview_file and os.path.exists(preview_file):
            pygame.mixer.music.load(preview_file)

        self.has_focus = True

    def play(self, seconds: float):
        pygame.mixer.music.play(start=seconds)
        self.play_start_offset = seconds
        self.play_wall_time = time.time()

    def current_position(self, end_time: float) -> float:
        elapsed = time.time() - self.play_wall_time
        return min(end_time, self.play_start_offset + elapsed)
