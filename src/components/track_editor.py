import os
import time
import uuid
import threading
import subprocess

import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog
import pygame
import librosa
import numpy as np

from ..config import PLAYER_TEMP_FOLDER, get_ffmpeg_executable
from ..utils import ensure_dir, format_time
from ..app_logger import run_subprocess_hidden, log_to_file, log_exception
from ..theme import COLORS, FONTS
from .section_card import SectionCard


class TrackEditor(SectionCard):
    """
    Editor de recorte de pista.

    v25:
    - Abrir/cargar el editor NO toca el reproductor inferior.
    - Solo cambia el audio activo cuando pulsas Play en editor o reproductor.
    - Control de foco de audio para evitar bugs al compartir pygame.mixer.music.
    - Controles circulares tipo reproductor: -5, Play/Pause, +10.
    - Barra con waveform estilo SoundCloud.
    """

    def __init__(
        self,
        parent,
        get_current_file,
        stop_main_player,
        restore_main_player,
        log_callback,
        on_export=None,
        get_default_export_folder=None,
    ):
        super().__init__(
            parent,
            title="Editar pista",
            icon="✂",
            subtitle="Recorta una parte de la canción actual y expórtala como archivo nuevo.",
            start_expanded=False,
            on_expand=self.on_expand_editor,
            on_collapse=self.on_collapse_editor
        )

        self.get_current_file = get_current_file
        self.stop_main_player = stop_main_player
        self.restore_main_player = restore_main_player
        self.log_callback = log_callback or (lambda text: None)
        self.on_export = on_export or (lambda path: None)
        self.get_default_export_folder = get_default_export_folder or (lambda: None)
        self.export_folder = None

        self.export_formats = [
            "FLAC sin pérdida",
            "WAV sin pérdida",
            "MP3 320 kbps",
            "M4A AAC 256 kbps",
            "OGG Vorbis alta",
        ]
        self.export_format_var = ctk.StringVar(value="FLAC sin pérdida")

        ensure_dir(PLAYER_TEMP_FOLDER)

        self.original_file = None
        self.preview_file = None
        self.duration = 0.0

        self.start_time = 0.0
        self.end_time = 0.0
        self.position = 0.0

        self.is_loaded = False
        self.is_playing = False
        self.is_paused = False

        # True solo cuando el audio que está cargado/sonando en pygame.mixer.music
        # pertenece al editor. Esto evita que abrir/cargar el editor pare el
        # reproductor inferior por accidente.
        self.has_audio_focus = False

        self.play_wall_time = 0.0
        self.play_start_offset = 0.0

        self.dragging = None
        self.hover_x = None
        self.hover_seconds = None

        self.waveform_values = []

        self.canvas_width = 900
        self.canvas_height = 150
        self.bar_left = 36
        self.bar_right = self.canvas_width - 36
        self.bar_y = 76
        self.wave_top = 28
        self.wave_bottom = 124

        self._build_editor_ui()

    def log(self, text: str):
        self.log_callback(text)

    # ------------------------------------------------------------
    # UI
    # ------------------------------------------------------------

    def _build_editor_ui(self):
        body = self.body

        self.editor_box = ctk.CTkFrame(
            body,
            fg_color=COLORS["input"],
            corner_radius=18,
            border_width=1,
            border_color=COLORS["border"]
        )
        self.editor_box.pack(fill="x")

        self.top_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.top_row.pack(fill="x", padx=14, pady=(12, 6))

        self.file_label = ctk.CTkLabel(
            self.top_row,
            text="Abre esta herramienta para cargar la canción actual del reproductor.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.file_label.pack(side="left", fill="x", expand=True)

        self.reload_button = ctk.CTkButton(
            self.top_row,
            text="Usar canción actual",
            command=self.load_current_track,
            width=150,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.reload_button.pack(side="right")

        self.canvas = tk.Canvas(
            self.editor_box,
            width=self.canvas_width,
            height=self.canvas_height,
            bg=COLORS["input"],
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.pack(anchor="center", padx=12, pady=(2, 4))

        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<Motion>", self.on_canvas_motion)
        self.canvas.bind("<Leave>", self.on_canvas_leave)

        self.info_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.info_row.pack(fill="x", padx=14, pady=(0, 6))

        self.selection_label = ctk.CTkLabel(
            self.info_row,
            text="Inicio: —   |   Fin: —   |   Duración recorte: —",
            font=FONTS["body"],
            text_color=COLORS["text"],
        )
        self.selection_label.pack(anchor="center")

        # Controles principales tipo reproductor
        self.transport_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.transport_row.pack(anchor="center", pady=(0, 8))

        self.back_button = ctk.CTkButton(
            self.transport_row,
            text="↶ 5",
            command=lambda: self.skip_seconds(-5),
            width=42,
            height=42,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=21,
            border_width=1,
            border_color=COLORS["border"],
            font=("Arial", 12, "bold"),
        )
        self.back_button.grid(row=0, column=0, padx=6)

        self.play_button = ctk.CTkButton(
            self.transport_row,
            text="▶",
            command=self.toggle_play_selection,
            width=50,
            height=50,
            state="disabled",
            fg_color=COLORS["text_strong"],
            hover_color="#DCE3EB",
            text_color=COLORS["bg"],
            corner_radius=25,
            font=("Arial", 16, "bold"),
        )
        self.play_button.grid(row=0, column=1, padx=6)

        self.forward_button = ctk.CTkButton(
            self.transport_row,
            text="10 ↷",
            command=lambda: self.skip_seconds(10),
            width=42,
            height=42,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=21,
            border_width=1,
            border_color=COLORS["border"],
            font=("Arial", 12, "bold"),
        )
        self.forward_button.grid(row=0, column=2, padx=6)

        # Acciones secundarias
        self.actions_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.actions_row.pack(fill="x", padx=14, pady=(0, 12))

        self.mark_start_button = ctk.CTkButton(
            self.actions_row,
            text="Inicio aquí",
            command=self.mark_start_here,
            width=115,
            height=34,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.mark_start_button.pack(side="left", padx=(0, 8))

        self.mark_end_button = ctk.CTkButton(
            self.actions_row,
            text="Fin aquí",
            command=self.mark_end_here,
            width=100,
            height=34,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.mark_end_button.pack(side="left", padx=4)

        self.status_label = ctk.CTkLabel(
            self.actions_row,
            text="Mueve IN/OUT para elegir el recorte. Click en la forma de onda para mover el cabezal.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.status_label.pack(side="left", padx=16, fill="x", expand=True)

        self.export_button = ctk.CTkButton(
            self.actions_row,
            text="💾 Exportar recorte",
            command=self.export_selection,
            width=160,
            height=36,
            state="disabled",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.export_button.pack(side="right")

        self.export_folder_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.export_folder_row.pack(fill="x", padx=14, pady=(0, 12))

        self.export_folder_label = ctk.CTkLabel(
            self.export_folder_row,
            text="Destino del recorte: carpeta de trabajo actual",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.export_folder_label.pack(side="left", fill="x", expand=True)

        self.choose_export_folder_button = ctk.CTkButton(
            self.export_folder_row,
            text="Elegir destino",
            command=self.choose_export_folder,
            width=130,
            height=32,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.choose_export_folder_button.pack(side="right", padx=(8, 0))

        self.reset_export_folder_button = ctk.CTkButton(
            self.export_folder_row,
            text="Usar carpeta trabajo",
            command=self.reset_export_folder,
            width=150,
            height=32,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.reset_export_folder_button.pack(side="right")

        self.export_format_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.export_format_row.pack(fill="x", padx=14, pady=(0, 12))

        self.export_format_label = ctk.CTkLabel(
            self.export_format_row,
            text="Formato de exportación:",
            font=FONTS["body"],
            text_color=COLORS["text"],
        )
        self.export_format_label.pack(side="left", padx=(0, 10))

        self.export_format_menu = ctk.CTkOptionMenu(
            self.export_format_row,
            values=self.export_formats,
            variable=self.export_format_var,
            width=190,
            height=34,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=FONTS["body"],
        )
        self.export_format_menu.pack(side="left")

        self.export_format_hint = ctk.CTkLabel(
            self.export_format_row,
            text="Recomendado: FLAC para mínima pérdida. MP3/M4A comprimen y pierden algo de calidad.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.export_format_hint.pack(side="left", padx=(14, 0), fill="x", expand=True)

        self.update_export_folder_label()
        self.draw_editor_bar()

    # ------------------------------------------------------------
    # Open / close
    # ------------------------------------------------------------

    def on_expand_editor(self):
        # Ya NO paramos el reproductor al abrir.
        self.load_current_track(stop_main=False)

    def on_collapse_editor(self):
        # Solo paramos el audio del editor si estaba sonando.
        self.stop_editor_audio()

    def load_current_track(self, stop_main=False):
        file_path = self.get_current_file()

        if not file_path or not os.path.exists(file_path):
            self.status_label.configure(
                text="No hay canción cargada en el reproductor. Carga o descarga una canción primero."
            )
            self.file_label.configure(text="Sin canción actual para editar.")
            self.disable_controls()
            return

        self.load_file(file_path, stop_main=stop_main)

    def load_file(self, file_path: str, stop_main=False):
        if stop_main:
            self.stop_main_player()

        # Si el editor era quien tenía el audio cargado/sonando, lo paramos.
        # Si el audio pertenece al reproductor inferior, NO tocamos pygame.
        if self.has_audio_focus:
            self.stop_editor_audio(reset_position=False)

        self.original_file = file_path
        self.file_label.configure(text=os.path.basename(file_path))
        self.status_label.configure(text="Preparando pista y waveform...")

        try:
            token = uuid.uuid4().hex
            preview_wav = os.path.join(PLAYER_TEMP_FOLDER, f"editor_preview_{token}.wav")

            command = [
                get_ffmpeg_executable(),
                "-hide_banner",
                "-nostdin",
                "-y",
                "-i",
                file_path,
                "-vn",
                "-ac",
                "2",
                "-ar",
                "44100",
                preview_wav
            ]

            log_to_file(f"[EDITOR] preparing preview file={file_path}")
            result = run_subprocess_hidden(command)

            if result.returncode != 0 or not os.path.exists(preview_wav):
                self.status_label.configure(text="No se pudo preparar la canción para edición.")
                self.disable_controls()
                return

            self.preview_file = preview_wav
            self.duration = self.get_duration(preview_wav)
            self.waveform_values = self.build_waveform(preview_wav)

            self.start_time = 0.0
            self.end_time = self.duration
            self.position = self.start_time
            self.play_start_offset = self.start_time

            self.is_loaded = True
            self.is_playing = False
            self.is_paused = False

            self.enable_controls()
            self.update_selection_label()
            self.draw_editor_bar()

            self.status_label.configure(
                text="Pista cargada. Ajusta IN/OUT, mueve el cabezal y reproduce el recorte."
            )
            self.log(f"Editor cargado con: {os.path.basename(file_path)}")

        except Exception as e:
            self.status_label.configure(text=f"Error cargando editor: {e}")
            self.disable_controls()

    def build_waveform(self, audio_path: str):
        try:
            y, sr = librosa.load(audio_path, sr=8000, mono=True)
            if y.size == 0:
                return []

            bars = 260
            chunks = np.array_split(np.abs(y), bars)
            values = []

            for chunk in chunks:
                if chunk.size == 0:
                    values.append(0.0)
                else:
                    values.append(float(np.sqrt(np.mean(chunk ** 2))))

            max_value = max(values) if values else 0.0

            if max_value <= 0:
                return [0.0 for _ in values]

            return [v / max_value for v in values]

        except Exception:
            return []

    def enable_controls(self):
        self.play_button.configure(state="normal", text="▶", width=50, height=50)
        self.back_button.configure(state="normal")
        self.forward_button.configure(state="normal")
        self.mark_start_button.configure(state="normal")
        self.mark_end_button.configure(state="normal")
        self.export_button.configure(state="normal")

    def disable_controls(self):
        if self.has_audio_focus:
            self.stop_editor_audio(reset_position=False, release_focus=True)

        self.is_loaded = False
        self.play_button.configure(state="disabled", text="▶", width=50, height=50)
        self.back_button.configure(state="disabled")
        self.forward_button.configure(state="disabled")
        self.mark_start_button.configure(state="disabled")
        self.mark_end_button.configure(state="disabled")
        self.export_button.configure(state="disabled")
        self.selection_label.configure(text="Inicio: —   |   Fin: —   |   Duración recorte: —")
        self.draw_editor_bar()

    # ------------------------------------------------------------
    # Canvas / waveform
    # ------------------------------------------------------------

    def time_to_x(self, seconds: float) -> float:
        if self.duration <= 0:
            return self.bar_left

        seconds = max(0, min(self.duration, seconds))
        ratio = seconds / self.duration

        return self.bar_left + ratio * (self.bar_right - self.bar_left)

    def x_to_time(self, x: int) -> float:
        if self.duration <= 0:
            return 0.0

        x = max(self.bar_left, min(self.bar_right, x))
        ratio = (x - self.bar_left) / (self.bar_right - self.bar_left)

        return ratio * self.duration

    def draw_editor_bar(self):
        self.canvas.delete("all")

        if not self.is_loaded or self.duration <= 0:
            self.canvas.create_line(
                self.bar_left,
                self.bar_y,
                self.bar_right,
                self.bar_y,
                fill=COLORS["bar_bg"],
                width=8,
                capstyle=tk.ROUND
            )
            self.canvas.create_text(
                self.canvas_width / 2,
                self.canvas_height / 2,
                text="Abre la herramienta para cargar la canción actual",
                fill=COLORS["muted"],
                font=("Arial", 10)
            )
            return

        start_x = self.time_to_x(self.start_time)
        end_x = self.time_to_x(self.end_time)
        pos_x = self.time_to_x(self.position)

        # Waveform base
        self.draw_waveform_segment(self.bar_left, self.bar_right, selected=False)

        # Zonas fuera del recorte, ligeramente apagadas
        self.canvas.create_rectangle(
            self.bar_left,
            self.wave_top,
            start_x,
            self.wave_bottom,
            fill="#07111F",
            outline=""
        )
        self.canvas.create_rectangle(
            end_x,
            self.wave_top,
            self.bar_right,
            self.wave_bottom,
            fill="#07111F",
            outline=""
        )

        # Waveform seleccionada en color accent
        self.draw_waveform_segment(start_x, end_x, selected=True)

        # Línea de base sutil
        self.canvas.create_line(
            self.bar_left,
            self.bar_y,
            self.bar_right,
            self.bar_y,
            fill=COLORS["bar_bg"],
            width=2,
            capstyle=tk.ROUND
        )

        # Tiradores IN/OUT
        self.draw_handle(start_x, "IN")
        self.draw_handle(end_x, "OUT")

        # Cabezal reproducción
        self.canvas.create_line(
            pos_x,
            self.wave_top - 8,
            pos_x,
            self.wave_bottom + 8,
            fill=COLORS["text_strong"],
            width=2
        )
        self.canvas.create_oval(
            pos_x - 6,
            self.bar_y - 6,
            pos_x + 6,
            self.bar_y + 6,
            fill=COLORS["text_strong"],
            outline=""
        )

        # tiempos extremos
        self.canvas.create_text(
            self.bar_left,
            self.canvas_height - 12,
            text=format_time(0),
            anchor="w",
            fill=COLORS["muted"],
            font=("Arial", 9)
        )
        self.canvas.create_text(
            self.bar_right,
            self.canvas_height - 12,
            text=format_time(self.duration),
            anchor="e",
            fill=COLORS["muted"],
            font=("Arial", 9)
        )

        if self.hover_x is not None and self.hover_seconds is not None:
            self.draw_tooltip(self.hover_x, self.hover_seconds)

    def draw_waveform_segment(self, x1: float, x2: float, selected=False):
        if not self.waveform_values:
            self.canvas.create_line(
                x1,
                self.bar_y,
                x2,
                self.bar_y,
                fill=COLORS["accent"] if selected else COLORS["bar_bg"],
                width=6,
                capstyle=tk.ROUND
            )
            return

        x1 = max(self.bar_left, min(self.bar_right, x1))
        x2 = max(self.bar_left, min(self.bar_right, x2))

        if x2 <= x1:
            return

        total_width = self.bar_right - self.bar_left
        bars = len(self.waveform_values)
        bar_gap = 2
        bar_w = max(1, total_width / bars - bar_gap)

        color = COLORS["accent"] if selected else COLORS["bar_bg"]

        mid = self.bar_y
        max_h = (self.wave_bottom - self.wave_top) / 2

        for i, value in enumerate(self.waveform_values):
            bx = self.bar_left + i * (total_width / bars)

            if bx < x1 or bx > x2:
                continue

            h = max(2, value * max_h)
            self.canvas.create_rectangle(
                bx,
                mid - h,
                bx + bar_w,
                mid + h,
                fill=color,
                outline=""
            )

    def draw_handle(self, x: float, label: str):
        self.canvas.create_rectangle(
            x - 3,
            self.wave_top - 8,
            x + 3,
            self.wave_bottom + 8,
            fill=COLORS["text_strong"],
            outline=""
        )
        self.canvas.create_oval(
            x - 10,
            self.wave_top - 18,
            x + 10,
            self.wave_top + 2,
            fill=COLORS["text_strong"],
            outline=""
        )
        self.canvas.create_text(
            x,
            self.wave_top - 8,
            text=label,
            fill=COLORS["bg"],
            font=("Arial", 7, "bold")
        )

    def draw_tooltip(self, x: int, seconds: float):
        x = max(34, min(self.canvas_width - 34, x))
        y = 10
        text = format_time(seconds)

        self.canvas.create_rectangle(
            x - 26,
            y - 10,
            x + 26,
            y + 12,
            fill="#0F172A",
            outline=COLORS["border"]
        )
        self.canvas.create_text(
            x,
            y + 1,
            text=text,
            fill=COLORS["text_strong"],
            font=("Arial", 9, "bold")
        )

    def closest_handle(self, x: int):
        start_x = self.time_to_x(self.start_time)
        end_x = self.time_to_x(self.end_time)

        if abs(x - start_x) <= 18:
            return "start"

        if abs(x - end_x) <= 18:
            return "end"

        return "position"

    def on_canvas_click(self, event):
        if not self.is_loaded:
            return

        self.dragging = self.closest_handle(event.x)
        self.update_drag(event.x, seek_if_position=True)

    def on_canvas_drag(self, event):
        if not self.is_loaded:
            return

        # Durante la reproducción dejamos mover IN/OUT y también el cabezal.
        # Si se arrastra el cabezal, solo actualizamos visualmente y buscamos al soltar,
        # evitando micro-cortes continuos.
        self.update_drag(event.x, seek_if_position=False)

    def on_canvas_release(self, event):
        if self.is_loaded and self.dragging == "position":
            selected_time = self.x_to_time(event.x)
            self.position = max(self.start_time, min(selected_time, self.end_time))

            if self.is_playing:
                self.play_from_position(self.position)
            else:
                self.draw_editor_bar()

        self.dragging = None

    def on_canvas_motion(self, event):
        if not self.is_loaded:
            return

        self.hover_x = event.x
        self.hover_seconds = self.x_to_time(event.x)
        self.draw_editor_bar()

    def on_canvas_leave(self, event):
        self.hover_x = None
        self.hover_seconds = None
        self.draw_editor_bar()

    def update_drag(self, x: int, seek_if_position=False):
        selected_time = self.x_to_time(x)
        minimum_gap = 0.25

        if self.dragging == "start":
            self.start_time = max(0.0, min(selected_time, self.end_time - minimum_gap))
            if self.position < self.start_time:
                self.position = self.start_time

        elif self.dragging == "end":
            self.end_time = min(self.duration, max(selected_time, self.start_time + minimum_gap))
            if self.position > self.end_time:
                self.position = self.end_time

        else:
            self.position = max(self.start_time, min(selected_time, self.end_time))

            if seek_if_position and self.is_playing:
                self.play_from_position(self.position)

        self.hover_x = x
        self.hover_seconds = selected_time

        self.update_selection_label()
        self.draw_editor_bar()

    # ------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------

    def toggle_play_selection(self):
        if not self.is_loaded:
            return

        if self.is_playing:
            self.pause_editor_audio()
            return

        if self.is_paused:
            self.play_from_position(self.position)
            return

        self.play_from_position(self.position if self.position else self.start_time)

    def play_from_position(self, seconds: float):
        if not self.is_loaded or not self.preview_file:
            return

        seconds = max(self.start_time, min(seconds, self.end_time))

        try:
            # Aquí sí pausamos el reproductor inferior, porque el editor va a sonar.
            self.stop_main_player()

            pygame.mixer.music.stop()
            pygame.mixer.music.load(self.preview_file)
            pygame.mixer.music.play(start=seconds)

            self.has_audio_focus = True

            self.position = seconds
            self.play_start_offset = seconds
            self.play_wall_time = time.time()

            self.is_playing = True
            self.is_paused = False

            self.play_button.configure(text="II", width=50, height=50)
            self.update_editor_loop()

        except Exception as e:
            self.status_label.configure(text=f"No se pudo reproducir selección: {e}")

    def pause_editor_audio(self):
        try:
            self.update_current_position()

            # Solo pausamos pygame si el audio activo es del editor.
            if self.has_audio_focus:
                pygame.mixer.music.pause()

            self.is_playing = False
            self.is_paused = True

            self.play_button.configure(text="▶", width=50, height=50)
            self.draw_editor_bar()

        except Exception:
            pass

    def stop_editor_audio(self, reset_position=False, release_focus=True):
        try:
            # Solo paramos pygame si el audio activo pertenece al editor.
            # Si pertenece al reproductor inferior, no lo tocamos.
            if self.has_audio_focus:
                pygame.mixer.music.stop()
        except Exception:
            pass

        self.is_playing = False
        self.is_paused = False

        if release_focus:
            self.has_audio_focus = False

        if reset_position:
            self.position = self.start_time

        try:
            self.play_button.configure(text="▶", width=50, height=50)
        except Exception:
            pass

        self.draw_editor_bar()

    def external_stop(self):
        """
        Lo llama el reproductor inferior cuando el usuario le da Play allí.

        Si el editor tenía el foco de audio, lo soltamos y actualizamos SIEMPRE
        su botón a Play. Así evitamos que visualmente quede como reproduciendo
        aunque el audio activo ya sea el del reproductor inferior.
        """
        if self.has_audio_focus or self.is_playing or self.is_paused:
            self.stop_editor_audio(reset_position=False, release_focus=True)
            self.status_label.configure(text="Editor parado porque se inició el reproductor inferior.")
        else:
            # Por seguridad visual, aunque no tuviera foco, que nunca quede con botón II.
            self.is_playing = False
            self.is_paused = False
            try:
                self.play_button.configure(text="▶", width=50, height=50)
            except Exception:
                pass

    def update_current_position(self):
        if self.is_playing:
            elapsed = time.time() - self.play_wall_time
            self.position = min(self.end_time, self.play_start_offset + elapsed)

    def update_editor_loop(self):
        if not self.is_loaded or not self.is_playing:
            return

        self.update_current_position()
        self.draw_editor_bar()

        if self.position >= self.end_time:
            self.is_playing = False
            self.is_paused = False
            self.position = self.start_time

            if self.has_audio_focus:
                pygame.mixer.music.stop()

            self.has_audio_focus = False

            self.play_button.configure(text="▶", width=50, height=50)
            self.draw_editor_bar()
            return

        self.after(100, self.update_editor_loop)

    def skip_seconds(self, seconds: float):
        if not self.is_loaded:
            return

        self.update_current_position()

        new_position = max(self.start_time, min(self.position + seconds, self.end_time))
        self.position = new_position

        if self.is_playing:
            self.play_from_position(new_position)
        else:
            self.draw_editor_bar()

    def mark_start_here(self):
        if not self.is_loaded:
            return

        self.update_current_position()
        self.start_time = max(0.0, min(self.position, self.end_time - 0.25))
        self.update_selection_label()
        self.draw_editor_bar()

    def mark_end_here(self):
        if not self.is_loaded:
            return

        self.update_current_position()
        self.end_time = min(self.duration, max(self.position, self.start_time + 0.25))
        self.update_selection_label()
        self.draw_editor_bar()

    # ------------------------------------------------------------
    # Export folder
    # ------------------------------------------------------------

    def get_effective_export_folder(self):
        folder = self.export_folder

        if not folder:
            folder = self.get_default_export_folder()

        if not folder or not os.path.exists(folder):
            if self.original_file:
                folder = os.path.dirname(self.original_file)

        if not folder:
            folder = os.getcwd()

        return folder

    def choose_export_folder(self):
        folder = filedialog.askdirectory(
            title="Elige dónde guardar el recorte",
            initialdir=self.get_effective_export_folder()
        )

        if folder:
            self.export_folder = folder
            self.update_export_folder_label()
            self.status_label.configure(text=f"Destino del recorte cambiado a: {folder}")

    def reset_export_folder(self):
        self.export_folder = None
        self.update_export_folder_label()
        self.status_label.configure(text="El recorte se guardará en la carpeta de trabajo actual.")

    def update_export_folder_label(self):
        folder = self.get_effective_export_folder()

        if self.export_folder:
            prefix = "Destino del recorte:"
        else:
            prefix = "Destino del recorte (por defecto):"

        try:
            text = f"{prefix} {folder}"
            max_len = 105

            if len(text) > max_len:
                text = text[:45] + " ... " + text[-55:]

            self.export_folder_label.configure(text=text)
        except Exception:
            pass

    # ------------------------------------------------------------
    # Export
    # ------------------------------------------------------------

    def export_selection(self):
        if not self.is_loaded or not self.original_file:
            return

        if self.end_time - self.start_time < 0.5:
            self.status_label.configure(text="El recorte es demasiado corto.")
            return

        self.stop_editor_audio(reset_position=False)
        self.export_button.configure(state="disabled", text="Exportando...")
        self.status_label.configure(
            text=f"Exportando recorte en {self.export_format_var.get()} con FFmpeg..."
        )

        thread = threading.Thread(target=self._export_thread, daemon=True)
        thread.start()

    def _export_thread(self):
        try:
            input_path = self.original_file
            folder = self.get_effective_export_folder()
            base_name = os.path.splitext(os.path.basename(input_path))[0]

            safe_start = format_time(self.start_time).replace(":", "-")
            safe_end = format_time(self.end_time).replace(":", "-")

            selected_format = self.export_format_var.get()
            extension, ffmpeg_audio_args = self.get_export_settings(selected_format)

            output_path = os.path.join(
                folder,
                f"{base_name}_recorte_{safe_start}_{safe_end}.{extension}"
            )

            output_path = self.get_unique_path(output_path)

            command = [
                get_ffmpeg_executable(),
                "-hide_banner",
                "-nostdin",
                "-y",
                "-ss",
                f"{self.start_time:.3f}",
                "-to",
                f"{self.end_time:.3f}",
                "-i",
                input_path,
                "-vn",
                *ffmpeg_audio_args,
                output_path
            ]

            log_to_file(f"[EDITOR] exporting cut output={output_path}")
            result = run_subprocess_hidden(command)

            if result.returncode != 0 or not os.path.exists(output_path):
                self.after(0, lambda: self.export_failed("No se pudo exportar el recorte."))
                return

            self.after(0, lambda: self.export_finished(output_path))

        except Exception as e:
            log_exception("[EDITOR] Error exportando recorte", e)
            self.after(0, lambda: self.export_failed(str(e)))

    def export_finished(self, output_path: str):
        self.export_button.configure(state="normal", text="💾 Exportar recorte")
        self.status_label.configure(text=f"Recorte exportado: {os.path.basename(output_path)}")
        self.log(f"Recorte exportado: {output_path}")
        self.on_export(output_path)

    def export_failed(self, message: str):
        self.export_button.configure(state="normal", text="💾 Exportar recorte")
        self.status_label.configure(text=f"Error exportando: {message}")
        self.log(f"Error exportando recorte: {message}")

    @staticmethod
    def get_export_settings(selected_format: str):
        """
        Devuelve extensión y argumentos de FFmpeg.

        Notas:
        - FLAC/WAV no son mágicamente más calidad que la fuente, pero evitan volver
          a perder calidad por compresión con pérdida.
        - MP3/M4A/OGG son formatos con pérdida, útiles para tamaño/compatibilidad.
        """
        if selected_format == "WAV sin pérdida":
            return "wav", ["-c:a", "pcm_s16le"]

        if selected_format == "MP3 320 kbps":
            return "mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]

        if selected_format == "M4A AAC 256 kbps":
            return "m4a", ["-c:a", "aac", "-b:a", "256k"]

        if selected_format == "OGG Vorbis alta":
            return "ogg", ["-c:a", "libvorbis", "-q:a", "7"]

        # Por defecto: FLAC. Sin pérdida y más compacto que WAV.
        return "flac", ["-c:a", "flac", "-compression_level", "8"]

    @staticmethod
    def get_unique_path(path: str) -> str:
        if not os.path.exists(path):
            return path

        folder = os.path.dirname(path)
        stem, ext = os.path.splitext(os.path.basename(path))

        counter = 2

        while True:
            candidate = os.path.join(folder, f"{stem}_{counter}{ext}")

            if not os.path.exists(candidate):
                return candidate

            counter += 1

    def update_selection_label(self):
        selected_duration = max(0, self.end_time - self.start_time)

        self.selection_label.configure(
            text=(
                f"Inicio: {format_time(self.start_time)}   |   "
                f"Fin: {format_time(self.end_time)}   |   "
                f"Duración recorte: {format_time(selected_duration)}"
            )
        )

    @staticmethod
    def get_duration(audio_path: str) -> float:
        try:
            return float(librosa.get_duration(path=audio_path))
        except Exception:
            return 0.0
