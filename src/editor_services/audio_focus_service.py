from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
import wave

import numpy as np
import pygame

from ..app_logger import log_exception, log_to_file
from ..config import get_ffmpeg_executable
from .audio_transform_service import AudioTransformSettings, build_audio_filter, ffmpeg_has_realtime_editor_filters

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - optional realtime backend
    sd = None

try:
    import zmq
except Exception:  # pragma: no cover - optional realtime command backend
    zmq = None


# Si el playhead llega antes que el sonido real, este valor lo retrasa.
# pygame.mixer introduce algo de latencia de salida; mantenerlo centralizado
# evita que TrackEditor y el servicio compitan por el reloj de reproduccion.
EDITOR_PLAYHEAD_OUTPUT_LATENCY_SECONDS = 0.06
EDITOR_CHANNEL_ID = 6
EDITOR_CHUNK_MS = 220
STREAM_SAMPLE_RATE = 44100
STREAM_CHANNELS = 2
STREAM_CHUNK_FRAMES = 2048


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
        self.transform_settings = AudioTransformSettings()
        self.streaming_active = False
        self.stream_finished = False
        self.stream_process: subprocess.Popen | None = None
        self.stream_command: list[str] | None = None
        self.stream_thread: threading.Thread | None = None
        self.stream_stop = threading.Event()
        self.stream_started_at = 0.0
        self.stream_start_offset = 0.0
        self.stream_generation = 0
        self.stream_zmq_port: int | None = None
        self.stream_zmq_context = None
        self.stream_zmq_socket = None
        self._stream_lock = threading.RLock()
        self._prewarm_started = False
        self._realtime_backend_ready: bool | None = None

    def prewarm_async(self):
        """Prepara el backend realtime sin bloquear el primer Play del editor."""
        if self._prewarm_started:
            return
        self._prewarm_started = True
        threading.Thread(
            target=self._prewarm_worker,
            name="EditorRealtimePrewarm",
            daemon=True,
        ).start()

    def _prewarm_worker(self):
        try:
            if sd is None or zmq is None:
                self._realtime_backend_ready = False
                return

            started = time.perf_counter()
            ready = ffmpeg_has_realtime_editor_filters(get_ffmpeg_executable())
            if ready:
                try:
                    sd.query_devices()
                except Exception:
                    pass
            self._realtime_backend_ready = bool(ready)
            log_to_file(
                "[EDITOR] realtime backend prewarm "
                f"ready={self._realtime_backend_ready} "
                f"elapsed={time.perf_counter() - started:.3f}s"
            )
        except Exception as e:
            self._realtime_backend_ready = False
            log_exception("[EDITOR] Error precalentando backend realtime", e)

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

    def set_transform(self, settings: AudioTransformSettings | None):
        """
        Actualiza BPM/key del preview.

        Cuando el editor ya esta reproduciendo con el backend avanzado,
        intentamos enviar comandos al filtro rubberband vivo mediante ZMQ.
        Solo reiniciamos si ese canal no esta disponible.
        """
        settings = settings or AudioTransformSettings()
        was_playing = bool(self.playing)
        restart_at = self.current_position(float("inf")) if was_playing else self.play_start_offset
        old_active = self.transform_settings.is_active()
        new_active = settings.is_active()

        if was_playing and self.streaming_active and self._send_stream_transform(settings, restart_at):
            return

        self.transform_settings = settings

        if not was_playing:
            return

        if old_active or new_active:
            try:
                self.play(restart_at)
            except Exception as e:
                log_exception("[EDITOR] Error reiniciando preview con BPM/key", e)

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
        self._stop_stream()
        self._stop_feeder()
        with self._lock:
            self.playing = False
            self.finished = False
            self.streaming_active = False
            self.stream_finished = False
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

        if not self._should_stream():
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
        self._stop_stream()
        if self._should_stream():
            self._play_stream(seconds)
            return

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

    def _should_stream(self) -> bool:
        # Motor principal del editor 1.2: FFmpeg/Rubberband por streaming.
        # Requiere sounddevice + pyzmq + filtros FFmpeg rubberband y azmq.
        # Si el FFmpeg incluido no trae esos filtros, se evita romper el audio
        # y el editor cae al motor clásico.
        if sd is None or zmq is None:
            return False
        if self._realtime_backend_ready is None:
            self.prewarm_async()
            return False
        return bool(self._realtime_backend_ready)

    def _play_stream(self, seconds: float):
        if sd is None:
            self.transform_settings = AudioTransformSettings()
            self.play(seconds)
            return

        if not self.loaded_preview_file or not os.path.exists(self.loaded_preview_file):
            self.playing = False
            return

        with self._stream_lock:
            self.stream_stop.clear()
            self.stream_generation += 1
            generation = self.stream_generation
            self.stream_zmq_port = self._reserve_local_port()
            self.stream_finished = False
            self.streaming_active = True
            self.finished = False
            self.playing = True
            self.play_start_offset = max(0.0, float(seconds or 0.0))
            self.stream_start_offset = self.play_start_offset
            self.play_wall_time = time.perf_counter()
            self.stream_started_at = self.play_wall_time

            self.stream_command = self._build_stream_command(self.play_start_offset)
            log_to_file(
                "[EDITOR] realtime preview start "
                f"offset={self.play_start_offset:.3f} "
                f"tempo={self.transform_settings.tempo_ratio:.6f} "
                f"pitch={self.transform_settings.pitch_ratio:.6f}"
            )

            self.stream_thread = threading.Thread(
                target=self._stream_loop,
                args=(generation,),
                name="EditorRealtimePreview",
                daemon=True,
            )
            self.stream_thread.start()

    def _build_stream_command(self, seconds: float) -> list[str]:
        audio_filter = self._build_realtime_filter()
        command = [
            get_ffmpeg_executable(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-ss",
            f"{max(0.0, seconds):.3f}",
            "-i",
            self.loaded_preview_file,
            "-vn",
        ]
        if audio_filter:
            command.extend(["-af", audio_filter])
        command.extend([
            "-f",
            "f32le",
            "-ac",
            str(STREAM_CHANNELS),
            "-ar",
            str(STREAM_SAMPLE_RATE),
            "pipe:1",
        ])
        return command

    def _build_realtime_filter(self) -> str:
        if self.stream_zmq_port:
            bind_address = f"tcp\\://127.0.0.1\\:{self.stream_zmq_port}"
            return (
                f"azmq=bind_address='{bind_address}',"
                f"rubberband@sf_rb=tempo={self.transform_settings.tempo_ratio:.8f}:"
                f"pitch={self.transform_settings.pitch_ratio:.8f}"
            )
        return build_audio_filter(self.transform_settings, get_ffmpeg_executable()) or "anull"

    @staticmethod
    def _reserve_local_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _ensure_zmq_socket(self):
        if zmq is None or not self.stream_zmq_port:
            return None
        if self.stream_zmq_socket is not None:
            return self.stream_zmq_socket
        self.stream_zmq_context = zmq.Context.instance()
        socket_req = self.stream_zmq_context.socket(zmq.REQ)
        socket_req.RCVTIMEO = 900
        socket_req.SNDTIMEO = 900
        socket_req.LINGER = 0
        socket_req.connect(f"tcp://127.0.0.1:{self.stream_zmq_port}")
        self.stream_zmq_socket = socket_req
        return socket_req

    def _send_stream_command(self, command: str, arg: float) -> bool:
        socket_req = self._ensure_zmq_socket()
        if socket_req is None:
            return False
        message = f"rubberband@sf_rb {command} {arg:.8f}"
        try:
            socket_req.send_string(message)
            reply = socket_req.recv_string()
            ok = reply.startswith("0 ")
            if not ok:
                log_to_file(f"[EDITOR] realtime command rejected: {message} -> {reply}")
            return ok
        except Exception as e:
            log_exception(f"[EDITOR] Error enviando comando realtime: {message}", e)
            self._close_zmq_socket()
            return False

    def _send_stream_transform(self, settings: AudioTransformSettings, current_source_position: float) -> bool:
        with self._stream_lock:
            old_settings = self.transform_settings
            self.stream_start_offset = max(0.0, float(current_source_position or 0.0))
            self.play_start_offset = self.stream_start_offset
            self.play_wall_time = time.perf_counter()
            self.transform_settings = settings

            ok = True
            if abs(old_settings.tempo_ratio - settings.tempo_ratio) > 0.0001:
                ok = self._send_stream_command("tempo", settings.tempo_ratio) and ok
            if abs(old_settings.pitch_ratio - settings.pitch_ratio) > 0.0001:
                ok = self._send_stream_command("pitch", settings.pitch_ratio) and ok

            if ok:
                log_to_file(
                    "[EDITOR] realtime preview updated "
                    f"position={self.stream_start_offset:.3f} "
                    f"tempo={settings.tempo_ratio:.6f} "
                    f"pitch={settings.pitch_ratio:.6f}"
                )
            return ok

    def _stream_loop(self, generation: int):
        stream = None
        process = None
        try:
            command = self.stream_command
            if not command:
                self.stream_finished = True
                return

            startupinfo = None
            if os.name == "nt":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            self.stream_process = process
            if not process.stdout:
                self.stream_finished = True
                return

            stream = sd.OutputStream(
                samplerate=STREAM_SAMPLE_RATE,
                channels=STREAM_CHANNELS,
                dtype="float32",
                blocksize=STREAM_CHUNK_FRAMES,
                latency="low",
            )
            stream.start()
            self.play_wall_time = time.perf_counter()
            self.stream_started_at = self.play_wall_time
            bytes_per_chunk = STREAM_CHUNK_FRAMES * STREAM_CHANNELS * 4

            while not self.stream_stop.is_set():
                data = process.stdout.read(bytes_per_chunk)
                if not data:
                    break
                frames = np.frombuffer(data, dtype=np.float32)
                if frames.size <= 0:
                    continue
                remainder = frames.size % STREAM_CHANNELS
                if remainder:
                    frames = frames[:-remainder]
                if frames.size <= 0:
                    continue
                frames = frames.reshape(-1, STREAM_CHANNELS)
                volume = float(self.volume)
                if volume < 0.999:
                    frames = frames * volume
                stream.write(frames)
        except Exception as e:
            log_exception("[EDITOR] Error en preview realtime", e)
        finally:
            try:
                if stream:
                    stream.stop()
                    stream.close()
            except Exception:
                pass
            if generation == self.stream_generation:
                self.stream_finished = True
                self.streaming_active = False
                self.playing = False
            try:
                process = process or self.stream_process
                if process and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=0.2)
                    except Exception:
                        process.kill()
                if process and process.stderr:
                    try:
                        error_text = process.stderr.read().decode("utf-8", errors="replace").strip()
                    except Exception:
                        error_text = ""
                    if error_text:
                        log_to_file(f"[EDITOR] realtime ffmpeg stderr: {error_text[-1200:]}")
            except Exception:
                pass

    def _stop_stream(self):
        self.stream_stop.set()
        self.stream_generation += 1
        self._close_zmq_socket()
        process = self.stream_process
        if process and process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass
            try:
                process.wait(timeout=0.2)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        thread = self.stream_thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=0.25)
        self.stream_process = None
        self.stream_command = None
        self.stream_thread = None
        self.streaming_active = False
        self.stream_zmq_port = None

    def _close_zmq_socket(self):
        socket_req = self.stream_zmq_socket
        self.stream_zmq_socket = None
        if socket_req is not None:
            try:
                socket_req.close(linger=0)
            except Exception:
                pass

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
        if self.streaming_active:
            return not self.stream_finished
        try:
            return bool(self.channel and self.channel.get_busy())
        except Exception:
            return False

    def current_position(self, end_time: float) -> float:
        if self.streaming_active and self.play_wall_time > 0:
            elapsed = time.perf_counter() - self.play_wall_time
            audible_elapsed = max(0.0, elapsed - self.playhead_output_latency_seconds)
            source_elapsed = audible_elapsed * max(0.01, self.transform_settings.tempo_ratio)
            return min(end_time, self.stream_start_offset + source_elapsed)

        self.queue_next_chunk()

        if not self.playing or self.play_wall_time <= 0:
            return min(end_time, self.play_start_offset)

        elapsed = time.perf_counter() - self.play_wall_time
        audible_elapsed = max(0.0, elapsed - self.playhead_output_latency_seconds)
        return min(end_time, self.play_start_offset + audible_elapsed)
