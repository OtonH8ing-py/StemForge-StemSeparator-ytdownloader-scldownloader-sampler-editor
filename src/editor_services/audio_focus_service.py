from __future__ import annotations

import os
import threading
import time
import wave

import pygame


# Si el playhead llega antes que el sonido real, este valor lo retrasa.
# pygame.mixer introduce algo de latencia de salida; mantenerlo centralizado
# evita que TrackEditor y el servicio compitan por el reloj de reproduccion.
EDITOR_PLAYHEAD_OUTPUT_LATENCY_SECONDS = 0.06
EDITOR_CHANNEL_ID = 6
EDITOR_CHUNK_MS = 220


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
        self.playhead_output_latency_seconds = EDITOR_PLAYHEAD_OUTPUT_LATENCY_SECONDS
        self.channel = None
        self.wave_file = None
        self.rate = 44100
        self.channels = 2
        self.sampwidth = 2
        self.chunk_frames = int(self.rate * EDITOR_CHUNK_MS / 1000)
        self.playing = False
        self.finished = False
        self.volume = 0.80
        self._sound_refs: list[pygame.mixer.Sound] = []
        self._lock = threading.RLock()
        self._feeder_stop = threading.Event()
        self._feeder_thread: threading.Thread | None = None

    def _ensure_mixer(self):
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)

        init = pygame.mixer.get_init()
        if init:
            self.rate = int(init[0] or 44100)
            self.channels = int(init[2] or 2)
        else:
            self.rate = 44100
            self.channels = 2

        self.sampwidth = 2
        self.chunk_frames = max(1024, int(self.rate * EDITOR_CHUNK_MS / 1000))
        try:
            pygame.mixer.set_num_channels(max(16, pygame.mixer.get_num_channels()))
        except Exception:
            pass
        self.channel = pygame.mixer.Channel(EDITOR_CHANNEL_ID)
        self.set_volume(self.volume)

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume or 0.0)))
        try:
            if self.channel:
                self.channel.set_volume(self.volume)
            else:
                pygame.mixer.Channel(EDITOR_CHANNEL_ID).set_volume(self.volume)
        except Exception:
            pass

    def _close_wave(self):
        try:
            if self.wave_file:
                self.wave_file.close()
        except Exception:
            pass
        self.wave_file = None

    def _open_wave_at(self, seconds: float):
        self._close_wave()
        if not self.loaded_preview_file or not os.path.exists(self.loaded_preview_file):
            return

        wf = wave.open(self.loaded_preview_file, "rb")
        if wf.getsampwidth() != self.sampwidth:
            wf.close()
            raise RuntimeError("El WAV del editor no coincide con el formato del mixer.")
        if wf.getnchannels() != self.channels:
            wf.close()
            raise RuntimeError("Los canales del WAV del editor no coinciden con el mixer.")
        if wf.getframerate() != self.rate:
            wf.close()
            raise RuntimeError("La frecuencia del WAV del editor no coincide con el mixer.")

        frame = max(0, int(float(seconds or 0.0) * self.rate))
        wf.setpos(min(frame, max(0, wf.getnframes() - 1)))
        self.wave_file = wf

    def _keep_sound_ref(self, sound: pygame.mixer.Sound):
        self._sound_refs.append(sound)
        if len(self._sound_refs) > 6:
            self._sound_refs = self._sound_refs[-6:]

    def _build_chunk(self):
        if not self.wave_file:
            return None

        data = self.wave_file.readframes(self.chunk_frames)
        if not data:
            self.finished = True
            return None

        return pygame.mixer.Sound(buffer=data)

    def stop(self, release_focus: bool = True):
        self._stop_feeder()
        with self._lock:
            self.playing = False
            self.finished = False
            self.play_wall_time = 0.0
            self._sound_refs = []
            self._close_wave()
        try:
            if self.channel:
                self.channel.stop()
        except Exception:
            pass
        try:
            pygame.mixer.Channel(EDITOR_CHANNEL_ID).stop()
        except Exception:
            pass
        try:
            pygame.mixer.stop()
        except Exception:
            pass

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

        self._ensure_mixer()

        if self.has_focus and self.loaded_preview_file == preview_file and session_has_editor:
            return

        stop_main_player()
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

        if preview_file and os.path.exists(preview_file):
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
        self._stop_feeder()
        self._ensure_mixer()
        if self.channel:
            self.channel.stop()
        with self._lock:
            self._sound_refs = []
            self.play_start_offset = max(0.0, float(seconds or 0.0))
            self.play_wall_time = 0.0
            self.finished = False
            self.playing = True
            self._open_wave_at(self.play_start_offset)

            first = self._build_chunk()
            if not first or not self.channel:
                self.playing = False
                return

            self.channel.play(first)
            self.play_wall_time = time.perf_counter()
            self._keep_sound_ref(first)
            self.queue_next_chunk()
        self._start_feeder()

    def pause(self):
        self.stop(release_focus=False)

    def queue_next_chunk(self):
        with self._lock:
            if not self.playing or self.finished or not self.channel:
                return
            try:
                if self.channel.get_queue() is not None:
                    return
                next_chunk = self._build_chunk()
                if next_chunk:
                    self.channel.queue(next_chunk)
                    self._keep_sound_ref(next_chunk)
                else:
                    self.finished = True
            except Exception:
                self.finished = True

    def _start_feeder(self):
        self._feeder_stop.clear()
        self._feeder_thread = threading.Thread(
            target=self._feeder_loop,
            name="EditorAudioFeeder",
            daemon=True,
        )
        self._feeder_thread.start()

    def _stop_feeder(self):
        self._feeder_stop.set()
        thread = self._feeder_thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=0.12)
        self._feeder_thread = None

    def _feeder_loop(self):
        while not self._feeder_stop.is_set():
            if not self.playing or self.finished:
                break
            self.queue_next_chunk()
            time.sleep(0.025)

    def is_busy(self) -> bool:
        try:
            return bool(self.channel and self.channel.get_busy())
        except Exception:
            return False

    def current_position(self, end_time: float) -> float:
        self.queue_next_chunk()

        if not self.playing or self.play_wall_time <= 0:
            return min(end_time, self.play_start_offset)

        elapsed = time.perf_counter() - self.play_wall_time
        audible_elapsed = max(0.0, elapsed - self.playhead_output_latency_seconds)
        return min(end_time, self.play_start_offset + audible_elapsed)
