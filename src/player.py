"""
Reproductor integrado de StemForge.

Gestiona la biblioteca local del workspace, genera previews reproducibles cuando
hace falta y controla el transporte fijo inferior. Comparte `pygame.mixer.music`
con el editor, así que avisa a MainWindow antes de tomar foco de audio.
"""

import os
import time
import uuid
import threading

import customtkinter as ctk
import tkinter as tk
import pygame

from .config import PLAYER_TEMP_FOLDER, VALID_MEDIA_EXTENSIONS
from .i18n import t
from .utils import ensure_dir, format_time
from .app_logger import log_to_file, log_exception
from .perf_logger import now_perf, perf_log
from .app_cache import ensure_preview_wav, get_audio_duration_fast, trim_preview_cache
from .theme import COLORS, FONTS, SIZES
from .components.icon_loader import IconStore
from .components.icon_button import IconButton
from .components.fast_transport_button import FastTransportButton


PLAY_ICON = "▶"
PAUSE_ICON = "⏸"
PLAYER_BUTTON_WIDTH = 46
PLAYER_BUTTON_HEIGHT = 46
PLAYER_ICON_SIZE = (26, 26)
PLAYER_NAV_ICON_SIZE = (22, 22)


class IntegratedPlayer(ctk.CTkFrame):
    """
    Reproductor fijo inferior.

    Responsabilidades:
    - mantener la lista reproducible del workspace;
    - cargar automáticamente una pista si existe;
    - coordinar play/pause/seek con la barra inferior;
    - ceder/tomar foco de audio frente a editor y mixer de stems.
    """

    def __init__(self, parent, log_callback=None, on_track_changed=None, on_play_start=None, audio_session=None):
        super().__init__(
            parent,
            fg_color=COLORS["card"],
            corner_radius=SIZES["radius"],
            border_width=1,
            border_color=COLORS["border"],
        )

        self.log_callback = log_callback or (lambda text: None)
        self.on_track_changed = on_track_changed or (lambda path: None)
        self.on_play_start = on_play_start or (lambda: None)
        self.audio_session = audio_session

        ensure_dir(PLAYER_TEMP_FOLDER)
        pygame.mixer.init()
        pygame.mixer.music.set_volume(0.80)

        self.library_folder = None
        self.library_files = []

        self.original_file = None
        self.preview_file = None
        self.previous_preview_files = []
        self.duration = 0.0

        self.is_loaded = False
        self.is_playing = False
        self.is_paused = False
        self.has_audio_focus = False

        self.position = 0.0
        self.start_time = 0.0
        self.start_offset = 0.0

        self.load_token = None
        self.prepare_after_id = None
        self.player_loop_after_id = None
        self.transport_action_after_id = None
        self.list_open = False

        self.volume_var = ctk.DoubleVar(value=80)
        self.icons = IconStore()
        self._play_icon_ref = self._get_icon("play", size=PLAYER_ICON_SIZE, variant="black")
        self._pause_icon_ref = self._get_icon("pause", size=PLAYER_ICON_SIZE, variant="black")
        self.play_pause_visual_token = 0
        self.current_play_pause_visual = None
        self.current_play_pause_state = None

        self.marquee_text = "Descarga una canción o elige una del espacio de trabajo."
        self.marquee_x = 0
        self.marquee_direction = -1
        self.marquee_pause_ticks = 0
        self.marquee_after_id = None

        # Estado del cursor sobre la barra de reproducción.
        # Esto evita que el tooltip desaparezca cuando la barra se redibuja
        # mientras la canción está sonando y el cursor está quieto encima.
        self.seek_hover_active = False
        self.seek_hover_x = None
        self.seek_hover_seconds = None

        self._build_ui()

    def log(self, text: str):
        self.log_callback(text)

    def _get_icon(self, name: str, size=(20, 20), variant: str = "white"):
        try:
            return self.icons.get(name, size=size, variant=variant)
        except Exception:
            return None

    def _button_image_kwargs(self, icon_name: str, fallback_text: str, size=(20, 20), variant: str = "white"):
        icon = self._get_icon(icon_name, size=size, variant=variant)
        if icon:
            return {"image": icon, "text": ""}
        return {"image": None, "text": fallback_text}

    def set_play_pause_visual(self, playing: bool, state: str | None = None, defer: bool = False):
        """
        v36.8.3:
        Usa FastTransportButton vectorial con repintado inmediato del canvas.
        """
        if not hasattr(self, "play_pause_button"):
            return

        desired = "pause" if playing else "play"
        desired_state = state if state is not None else self.current_play_pause_state

        if (
            self.current_play_pause_visual == desired
            and self.current_play_pause_state == desired_state
        ):
            return

        self.current_play_pause_visual = desired
        self.current_play_pause_state = desired_state

        if hasattr(self.play_pause_button, "set_playing"):
            if desired_state is not None:
                self.play_pause_button.configure(state=desired_state)
            self.play_pause_button.set_playing(playing, repaint_now=True)
        else:
            fallback = PAUSE_ICON if playing else PLAY_ICON
            kwargs = {"text": fallback}
            if desired_state is not None:
                kwargs["state"] = desired_state
            self.play_pause_button.configure(**kwargs)

    def _build_ui(self):
        self.track_list_container = ctk.CTkFrame(
            self,
            fg_color=COLORS["player_bg"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
        )

        self.library_title = ctk.CTkLabel(
            self.track_list_container,
            text=t("player.library_title"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.library_title.pack(anchor="w", padx=14, pady=(10, 4))

        self.track_list = ctk.CTkScrollableFrame(
            self.track_list_container,
            fg_color="transparent",
            height=210
        )
        self.track_list.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self.bar = ctk.CTkFrame(self, fg_color="transparent")
        self.bar.pack(fill="x", padx=18, pady=14)
        # columnas laterales equilibradas para centrar mejor el bloque central
        self.bar.grid_columnconfigure(0, weight=1, minsize=430)
        self.bar.grid_columnconfigure(1, weight=0)
        self.bar.grid_columnconfigure(2, weight=1, minsize=430)

        self.info_frame = ctk.CTkFrame(self.bar, fg_color="transparent")
        self.info_frame.grid(row=0, column=0, sticky="w", padx=(0, 12))

        self.badge = ctk.CTkLabel(
            self.info_frame,
            text="",
            image=self._get_icon("music", size=(18, 18), variant="cyan"),
            width=40,
            height=40,
            fg_color=COLORS["accent_soft"],
            corner_radius=12,
            font=("Arial", 18),
            text_color=COLORS["accent"],
        )
        self.badge.pack(side="left", padx=(0, 10))

        self.label_stack = ctk.CTkFrame(self.info_frame, fg_color="transparent")
        self.label_stack.pack(side="left")

        self.player_title_label = ctk.CTkLabel(
            self.label_stack,
            text=t("player.title"),
            font=FONTS["section"],
            text_color=COLORS["text_strong"],
        )
        self.player_title_label.pack(anchor="w")

        self.title_canvas_width = 410
        self.title_canvas_height = 20
        self.title_canvas = tk.Canvas(
            self.label_stack,
            width=self.title_canvas_width,
            height=self.title_canvas_height,
            bg=COLORS["card"],
            highlightthickness=0
        )
        self.title_canvas.pack(anchor="w", pady=(2, 0))
        self.set_track_title(self.marquee_text)

        self.center_frame = ctk.CTkFrame(self.bar, fg_color="transparent")
        self.center_frame.grid(row=0, column=1, sticky="n")

        self.controls_frame = ctk.CTkFrame(self.center_frame, fg_color="transparent")
        self.controls_frame.pack(anchor="center", pady=(3, 3))

        self.prev_button = IconButton(
            self.controls_frame,
            command=self.previous_track,
            width=46,
            height=46,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=("Arial", 12),
            corner_radius=23,
            border_width=1,
            border_color=COLORS["border"],
            **self._button_image_kwargs("previous", "⏮", PLAYER_NAV_ICON_SIZE, variant="cyan"),
        )
        self.prev_button.grid(row=0, column=0, padx=5)

        self.play_pause_button = FastTransportButton(
            self.controls_frame,
            command=self.toggle_play_pause,
            width=46,
            height=46,
            state="disabled",
            mode="play",
            fg_color=COLORS["text_strong"],
            hover_color="#DCE3EB",
            icon_color=COLORS["bg"],
            corner_radius=23,
        )
        self.play_pause_button.grid(row=0, column=1, padx=5)

        self.next_button = IconButton(
            self.controls_frame,
            command=self.next_track,
            width=46,
            height=46,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=("Arial", 12),
            corner_radius=23,
            border_width=1,
            border_color=COLORS["border"],
            **self._button_image_kwargs("next", "⏭", PLAYER_NAV_ICON_SIZE, variant="cyan"),
        )
        self.next_button.grid(row=0, column=2, padx=5)

        self.progress_frame = ctk.CTkFrame(self.center_frame, fg_color="transparent")
        self.progress_frame.pack(anchor="center", pady=(0, 1))

        self.current_time_label = ctk.CTkLabel(
            self.progress_frame,
            text="0:00",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=40,
        )
        self.current_time_label.pack(side="left", padx=(0, 8))

        self.seek_canvas_width = 620
        self.seek_canvas_height = 34
        self.seek_canvas = tk.Canvas(
            self.progress_frame,
            width=self.seek_canvas_width,
            height=self.seek_canvas_height,
            bg=COLORS["card"],
            highlightthickness=0,
            cursor="hand2"
        )
        self.seek_canvas.pack(side="left")
        self.seek_canvas.bind("<Button-1>", self.on_seek_click)
        self.seek_canvas.bind("<B1-Motion>", self.on_seek_drag)
        self.seek_canvas.bind("<ButtonRelease-1>", self.on_seek_release)
        self.seek_canvas.bind("<Motion>", self.on_seek_hover)
        self.seek_canvas.bind("<Leave>", self.on_seek_leave)

        self.total_time_label = ctk.CTkLabel(
            self.progress_frame,
            text="0:00",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=40,
        )
        self.total_time_label.pack(side="left", padx=(8, 0))

        self.right_tools = ctk.CTkFrame(self.bar, fg_color="transparent")
        self.right_tools.grid(row=0, column=2, sticky="e", padx=(12, 0))

        self.volume_wrap = ctk.CTkFrame(self.right_tools, fg_color="transparent")
        self.volume_wrap.pack(side="left", padx=(0, 12))

        volume_icon_image = self._get_icon("volume", size=(16, 16), variant="cyan")
        self.volume_icon = ctk.CTkLabel(
            self.volume_wrap,
            text="" if volume_icon_image else "◔",
            image=volume_icon_image,
            font=("Arial", 10),
            text_color=COLORS["muted"],
            width=18
        )
        self.volume_icon.pack(side="left", padx=(0, 4), pady=8)

        self.volume_slider = ctk.CTkSlider(
            self.volume_wrap,
            from_=0,
            to=100,
            variable=self.volume_var,
            width=100,
            command=self.on_volume_change,
            progress_color=COLORS["text_strong"],
            button_color=COLORS["text_strong"],
            button_hover_color="#DCE3EB",
            fg_color=COLORS["bar_bg"]
        )
        self.volume_slider.pack(side="left", padx=(0, 6), pady=8)

        self.volume_label = ctk.CTkLabel(
            self.volume_wrap,
            text="80%",
            font=("Arial", 10),
            text_color=COLORS["muted"],
            width=34,
        )
        self.volume_label.pack(side="left")

        playlist_icon = self._get_icon("playlist", size=(16, 16), variant="cyan")
        self.list_button = ctk.CTkButton(
            self.right_tools,
            text=f"{t('player.playlist')} ▼",
            image=playlist_icon,
            compound="left" if playlist_icon else None,
            width=104,
            height=34,
            command=self.toggle_track_list,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.list_button.pack(side="left")

        self.draw_seek_bar(0)

    def set_track_title(self, text: str):
        self.marquee_text = text or "Sin título"
        self.marquee_x = 0
        self.marquee_direction = -1
        self.marquee_pause_ticks = 22
        if self.marquee_after_id:
            try:
                self.after_cancel(self.marquee_after_id)
            except Exception:
                pass
            self.marquee_after_id = None
        self.draw_title()
        text_width = self.measure_title_width(self.marquee_text)
        if text_width > self.title_canvas_width - 8:
            self.marquee_after_id = self.after(850, self.animate_title)

    def measure_title_width(self, text: str) -> int:
        self.title_canvas.delete("measure")
        item = self.title_canvas.create_text(0, 0, text=text, anchor="nw", font=("Arial", 10), tags="measure")
        bbox = self.title_canvas.bbox(item)
        self.title_canvas.delete("measure")
        return 0 if not bbox else (bbox[2] - bbox[0])

    def draw_title(self):
        self.title_canvas.delete("all")
        self.title_canvas.create_rectangle(0, 0, self.title_canvas_width, self.title_canvas_height, fill=COLORS["card"], outline="")
        self.title_canvas.create_text(self.marquee_x, self.title_canvas_height // 2, text=self.marquee_text, anchor="w", fill=COLORS["muted"], font=("Arial", 10))

    def animate_title(self):
        text_width = self.measure_title_width(self.marquee_text)
        overflow = max(0, text_width - self.title_canvas_width + 14)
        if overflow <= 0:
            self.marquee_x = 0
            self.draw_title()
            return
        if self.marquee_pause_ticks > 0:
            self.marquee_pause_ticks -= 1
        else:
            self.marquee_x += self.marquee_direction
            if self.marquee_x <= -overflow:
                self.marquee_x = -overflow
                self.marquee_direction = 1
                self.marquee_pause_ticks = 18
            elif self.marquee_x >= 0:
                self.marquee_x = 0
                self.marquee_direction = -1
                self.marquee_pause_ticks = 28
        self.draw_title()
        self.marquee_after_id = self.after(35, self.animate_title)

    def toggle_track_list(self):
        if not self.library_files:
            return
        if self.list_open:
            self.track_list_container.pack_forget()
            self.list_button.configure(text=f"{t('player.playlist')} ▼")
            self.list_open = False
        else:
            self.track_list_container.pack(fill="x", padx=18, pady=(14, 0), before=self.bar)
            self.list_button.configure(text=f"{t('player.playlist')} ▲")
            self.list_open = True

    def on_volume_change(self, value):
        try:
            pygame.mixer.music.set_volume(float(value) / 100.0)
            self.volume_label.configure(text=f"{int(float(value))}%")
        except Exception:
            pass

    def set_library_folder(self, folder: str, auto_load_latest: bool = False):
        self.library_folder = folder
        self.refresh_library()
        if auto_load_latest and self.library_files:
            latest = self.library_files[-1]
            if not self.original_file or os.path.abspath(self.original_file) != os.path.abspath(latest):
                self.prepare(latest, autoplay=False)
            elif self.original_file and not self.is_loaded:
                self.prepare(self.original_file, autoplay=False)

    def add_file_to_library_fast(self, file_path: str):
        """
        Añade una canción nueva a la biblioteca sin reconstruir toda la lista.

        Esto evita bloqueos perceptibles tras descargar cuando la carpeta ya
        contiene muchas canciones.
        """
        if not file_path or not os.path.exists(file_path):
            return

        folder = os.path.dirname(file_path)
        if not self.library_folder:
            self.library_folder = folder

        if os.path.abspath(folder) != os.path.abspath(self.library_folder):
            self.library_folder = folder
            self.refresh_library(selected_file=file_path)
            return

        abs_path = os.path.abspath(file_path)
        known = {os.path.abspath(p) for p in self.library_files}

        if abs_path not in known:
            self.library_files.append(file_path)
            self.library_files.sort(key=lambda p: os.path.getmtime(p))

            name = os.path.basename(file_path)
            btn = ctk.CTkButton(
                self.track_list,
                text=name,
                anchor="w",
                command=lambda p=file_path: self.select_track_from_list(p),
                height=34,
                fg_color="transparent",
                hover_color=COLORS["card_hover"],
                text_color=COLORS["text"],
                corner_radius=10,
                border_width=0
            )
            btn.pack(fill="x", padx=6, pady=2)
            self.track_buttons[abs_path] = btn

        self.original_file = file_path

        nav_state = "normal" if len(self.library_files) > 1 else "disabled"
        self.prev_button.configure(state=nav_state)
        self.next_button.configure(state=nav_state)
        self.list_button.configure(state="normal")
        self.update_current_track_highlight()
        self.set_track_title(os.path.basename(file_path))

    def refresh_library(self, selected_file: str | None = None):
        if not self.library_folder or not os.path.exists(self.library_folder):
            self.library_files = []
            self.update_library_ui()
            return
        files = []
        for filename in os.listdir(self.library_folder):
            path = os.path.join(self.library_folder, filename)
            if not os.path.isfile(path):
                continue
            if not filename.lower().endswith(VALID_MEDIA_EXTENSIONS):
                continue
            files.append(path)
        files.sort(key=lambda p: os.path.getmtime(p))
        self.library_files = files
        if selected_file:
            self.original_file = selected_file
        self.update_library_ui()

    def update_library_ui(self):
        """
        Reconstruye la lista solo cuando cambia la biblioteca/carpeta.
        v33.3: al cambiar de canción NO se destruye/recrea toda la lista,
        porque eso provocaba el parpadeo visual.
        """
        for child in self.track_list.winfo_children():
            child.destroy()

        self.track_buttons = {}

        if not self.library_files:
            self.set_track_title("Descarga una canción o elige una del espacio de trabajo.")
            self.list_button.configure(state="disabled")
            self.prev_button.configure(state="disabled")
            self.next_button.configure(state="disabled")
            self.set_play_pause_visual(False, state="disabled")
            if self.list_open:
                self.track_list_container.pack_forget()
                self.list_open = False
            return

        nav_state = "normal" if len(self.library_files) > 1 else "disabled"
        self.prev_button.configure(state=nav_state)
        self.next_button.configure(state=nav_state)
        self.list_button.configure(state="normal")
        self.set_play_pause_visual(self.is_playing, state="normal" if self.is_loaded else "disabled")

        current_name = os.path.basename(self.original_file) if self.original_file else os.path.basename(self.library_files[-1])
        self.set_track_title(current_name)

        for path in self.library_files:
            name = os.path.basename(path)
            btn = ctk.CTkButton(
                self.track_list,
                text=name,
                anchor="w",
                command=lambda p=path: self.select_track_from_list(p),
                height=34,
                fg_color="transparent",
                hover_color=COLORS["card_hover"],
                text_color=COLORS["text"],
                corner_radius=10,
                border_width=0
            )
            btn.pack(fill="x", padx=6, pady=2)
            self.track_buttons[os.path.abspath(path)] = btn

        self.update_current_track_highlight()

    def update_current_track_highlight(self):
        """
        Actualiza solo el resaltado de la canción actual sin recrear widgets.
        Esto evita el parpadeo de la lista/reproductor al cambiar pista.
        """
        if not self.library_files:
            return

        current_abs = os.path.abspath(self.original_file) if self.original_file else None

        for path in self.library_files:
            path_abs = os.path.abspath(path)
            btn = self.track_buttons.get(path_abs)
            if not btn:
                continue

            name = os.path.basename(path)
            is_current = current_abs and path_abs == current_abs
            btn.configure(
                text=f"▶ {name}" if is_current else name,
                fg_color=COLORS["accent_soft"] if is_current else "transparent",
                text_color=COLORS["text_strong"] if is_current else COLORS["text"],
            )

    def select_track_from_list(self, path: str):
        perf_log("player.select_track_called")
        autoplay = self.is_playing
        if self.original_file and os.path.abspath(path) == os.path.abspath(self.original_file):
            return
        self.log(f"Cargando canción seleccionada: {os.path.basename(path)}")
        self.prepare(path, autoplay=autoplay)

    def get_current_index(self):
        if not self.original_file:
            return None
        for i, path in enumerate(self.library_files):
            if os.path.abspath(path) == os.path.abspath(self.original_file):
                return i
        return None

    def previous_track(self):
        perf_log("player.previous_track_called")
        if not self.library_files:
            return
        self.update_current_position()
        if self.position > 20:
            if self.is_playing:
                self.play_from_position(0.0)
            else:
                self.position = 0.0
                self.start_offset = 0.0
                self.current_time_label.configure(text="0:00")
                self.draw_seek_bar(0)
            return
        current_index = self.get_current_index()
        if current_index is None:
            return
        new_index = (current_index - 1) % len(self.library_files)
        autoplay = self.is_playing
        self.prepare(self.library_files[new_index], autoplay=autoplay)

    def next_track(self, autoplay=None):
        perf_log("player.next_track_called")
        if not self.library_files:
            return
        current_index = self.get_current_index()
        if current_index is None:
            return
        new_index = (current_index + 1) % len(self.library_files)
        if autoplay is None:
            autoplay = self.is_playing
        self.prepare(self.library_files[new_index], autoplay=autoplay)

    def stop_and_reset_for_new_load(self, title: str | None = None):
        try:
            pygame.mixer.music.stop()
            try:
                pygame.mixer.music.unload()
            except Exception:
                pass
        except Exception:
            pass
        self.is_playing = False
        self.is_paused = False
        self.has_audio_focus = False
        try:
            if self.audio_session:
                self.audio_session.release("player", reason="player_new_load")
        except Exception:
            pass
        self.is_loaded = False
        self.position = 0.0
        self.start_time = 0.0
        self.start_offset = 0.0
        self.duration = 0.0
        self.after(0, lambda: self._show_loading_ui(title))

    def _show_loading_ui(self, title: str | None = None):
        if title:
            self.set_track_title(f"Cargando: {title}")
        else:
            self.set_track_title("Preparando nueva canción para el reproductor...")
        self.set_play_pause_visual(False, state="disabled")
        self.current_time_label.configure(text="0:00")
        self.total_time_label.configure(text="0:00")
        self.draw_seek_bar(0)

    def prepare(self, file_path: str, autoplay: bool = False, on_ready=None):
        prepare_click_start = now_perf()
        """
        v33.2:
        - Debounce para evitar cargar 5 canciones si el usuario pulsa siguiente rápido.
        - Worker en segundo plano para conversión/cache.
        - Cache de preview WAV por archivo para no convertir siempre.
        - La UI no se bloquea con FFmpeg ni con cálculo de duración.
        """
        token = uuid.uuid4().hex
        self.load_token = token
        self.pending_action = "prepare_autoplay" if autoplay else "prepare"
        self.pending_action_start = prepare_click_start

        perf_log(
            "player.prepare_called",
            file=os.path.basename(file_path),
            autoplay=autoplay,
            loaded=self.is_loaded,
            playing=self.is_playing,
        )

        # Si el editor estaba sonando y el usuario cambia/selecciona pista desde
        # el reproductor, primero hacemos handoff. No solo en Play: prepare()
        # también carga audio en pygame.
        try:
            self.on_play_start()
        except Exception:
            pass

        # Marcamos la pista visualmente al instante, pero sin refrescar toda la carpeta.
        self.original_file = file_path
        self.update_current_track_highlight()
        self.stop_and_reset_for_new_load(os.path.basename(file_path))
        self.log(f"Preparando reproductor: {os.path.basename(file_path)}")

        if self.prepare_after_id:
            try:
                self.after_cancel(self.prepare_after_id)
            except Exception:
                pass
            self.prepare_after_id = None

        def start_worker():
            thread = threading.Thread(
                target=self._prepare_worker,
                args=(file_path, autoplay, token, on_ready),
                daemon=True
            )
            thread.start()

        # Un pequeño debounce hace que siguiente/siguiente/siguiente no arranque
        # varias conversiones intermedias.
        self.prepare_after_id = self.after(120, start_worker)

    def _prepare_worker(self, file_path: str, autoplay: bool, token: str, on_ready=None):
        try:
            load_start = time.perf_counter()
            log_to_file(f"[PLAYER] prepare requested file={file_path} autoplay={autoplay}")

            preview_start = now_perf()
            preview_wav, generated = ensure_preview_wav(file_path)
            perf_log(
                "player.preview_ready",
                start=preview_start,
                file=os.path.basename(file_path),
                generated=generated,
            )
            if generated:
                trim_preview_cache()
            if self.load_token != token:
                log_to_file("[PLAYER] worker ignored: token changed after preview")
                return

            duration_start = time.perf_counter()
            duration = get_audio_duration_fast(preview_wav)
            log_to_file(
                f"[PLAYER] duration calculated in {time.perf_counter() - duration_start:.2f}s "
                f"duration={duration} generated={generated}"
            )

            self.after(
                0,
                lambda: self._apply_prepared_track(
                    file_path=file_path,
                    preview_wav=preview_wav,
                    duration=duration,
                    autoplay=autoplay,
                    token=token,
                    load_start=load_start,
                    on_ready=on_ready,
                )
            )

        except Exception as e:
            log_exception("[PLAYER] Error preparando reproductor", e)
            message = str(e)
            self.after(0, lambda: self.log(f"Error preparando reproductor: {message}"))

    def _apply_prepared_track(
        self,
        file_path: str,
        preview_wav: str,
        duration: float,
        autoplay: bool,
        token: str,
        load_start: float,
        on_ready=None,
    ):
        if self.load_token != token:
            log_to_file("[PLAYER] apply ignored: token changed")
            return

        try:
            try:
                pygame.mixer.music.stop()
                try:
                    pygame.mixer.music.unload()
                except Exception:
                    pass
            except Exception:
                pass

            self.original_file = file_path
            self.preview_file = preview_wav
            self.duration = duration
            self.has_audio_focus = True

            mixer_start = time.perf_counter()
            pygame.mixer.music.load(preview_wav)
            log_to_file(f"[PLAYER] pygame load in {time.perf_counter() - mixer_start:.2f}s")
            try:
                if self.audio_session:
                    self.audio_session.claim("player", preview_wav, reason="player_loaded")
            except Exception:
                pass

            pygame.mixer.music.set_volume(float(self.volume_var.get()) / 100.0)

            self.is_loaded = True
            self.is_playing = False
            self.is_paused = False
            self.position = 0.0
            self.start_time = 0.0
            self.start_offset = 0.0

            self.update_loaded_ui()
            self.on_track_changed(file_path)

            if autoplay:
                self.after(60, lambda: self.play_from_position(0.0))

            elapsed = time.perf_counter() - load_start
            self.log(f"Reproductor preparado correctamente con: {os.path.basename(file_path)} ({elapsed:.2f}s)")
            log_to_file(f"[PLAYER] prepare finished elapsed={elapsed:.2f}s file={file_path}")
            if callable(on_ready):
                on_ready(file_path)

        except Exception as e:
            log_exception("[PLAYER] Error aplicando pista preparada", e)
            self.log(f"Error preparando reproductor: {e}")

    def cleanup_old_previews(self):
        # v33.2: los previews ahora van cacheados en AppData.
        # No los borramos al cambiar de canción porque precisamente la cache
        # evita reconvertir y acelera el reproductor.
        self.previous_preview_files = []

    def update_loaded_ui(self):
        filename = os.path.basename(self.original_file)
        self.set_track_title(filename)
        self.set_play_pause_visual(False, state="normal")
        self.current_time_label.configure(text="0:00")
        self.total_time_label.configure(text=format_time(self.duration))
        self.draw_seek_bar(0)
        self.update_current_track_highlight()

    def toggle_play_pause(self):
        """
        v36.8.2:
        Respuesta visual optimista.

        El botón cambia de icono antes de ejecutar pygame/load/handoff. Después
        se agenda la acción real con after(1), permitiendo que Tk pinte el botón
        como en el mixer de stems.
        """
        if not self.is_loaded:
            return

        try:
            if self.transport_action_after_id:
                try:
                    self.after_cancel(self.transport_action_after_id)
                except Exception:
                    pass
                self.transport_action_after_id = None

            if self.is_playing:
                self.update_current_position()
                self.is_playing = False
                self.is_paused = True

                try:
                    if self.player_loop_after_id:
                        self.after_cancel(self.player_loop_after_id)
                except Exception:
                    pass
                self.player_loop_after_id = None

                self.set_play_pause_visual(False)
                self.transport_action_after_id = self.after(1, self._pause_audio_after_visual)
                return

            if self.is_paused:
                try:
                    self.on_play_start()
                except Exception:
                    pass
                self.is_paused = False
                self.is_playing = True
                self.start_time = time.time()
                self.start_offset = self.position
                self.set_play_pause_visual(True)
                self.transport_action_after_id = self.after(1, self._resume_audio_after_visual)
                return

            seconds = self.position
            self.is_playing = True
            self.is_paused = False
            self.start_offset = seconds
            self.start_time = time.time()
            self.set_play_pause_visual(True)
            self.transport_action_after_id = self.after(1, lambda s=seconds: self._play_audio_after_visual(s))

        except Exception as e:
            self.log(f"Error en Play/Pause: {e}")

    def _pause_audio_after_visual(self):
        self.transport_action_after_id = None
        pause_start = now_perf()
        try:
            pygame.mixer.music.pause()
            perf_log("player.pause_done", start=pause_start, position=self.position)
        except Exception as e:
            self.log(f"Error pausando audio: {e}")

    def _resume_audio_after_visual(self):
        self.transport_action_after_id = None
        try:
            pygame.mixer.music.unpause()
            self.start_player_loop()
        except Exception as e:
            self.is_playing = False
            self.is_paused = True
            self.set_play_pause_visual(False)
            self.log(f"Error reanudando audio: {e}")

    def _play_audio_after_visual(self, seconds: float):
        self.transport_action_after_id = None
        try:
            self.play_from_position(seconds)
        except Exception as e:
            self.is_playing = False
            self.is_paused = False
            self.set_play_pause_visual(False)
            self.log(f"Error reproduciendo audio: {e}")

    def play_from_position(self, seconds: float):
        play_click_start = now_perf()
        if not self.is_loaded:
            perf_log("player.play_ignored_not_loaded")
            return

        seconds = max(0, min(seconds, self.duration))

        try:
            # Si el editor estaba sonando, se para y se actualiza su botón.
            self.on_play_start()

            # Si el mixer ya tiene cargado el preview del reproductor, no recargamos.
            session_has_player = False
            try:
                session_has_player = bool(
                    self.audio_session
                    and self.audio_session.is_loaded("player", self.preview_file)
                )
            except Exception:
                session_has_player = False

            if not self.has_audio_focus or not session_has_player:
                pygame.mixer.music.stop()
                if self.preview_file and os.path.exists(self.preview_file):
                    pygame.mixer.music.load(self.preview_file)
                self.has_audio_focus = True
                try:
                    if self.audio_session:
                        self.audio_session.claim("player", self.preview_file, reason="player_play_load")
                except Exception:
                    pass

            perf_log("player.play_from_position", seconds=seconds)

            audio_start = now_perf()
            pygame.mixer.music.play(start=seconds)
            pygame.mixer.music.set_volume(float(self.volume_var.get()) / 100.0)
            try:
                if self.audio_session:
                    self.audio_session.claim("player", self.preview_file, reason="player_play")
            except Exception:
                pass
            perf_log(
                "player.play_call",
                start=audio_start,
                seconds=seconds,
                focus=self.has_audio_focus,
            )

            self.position = seconds
            self.start_offset = seconds
            self.start_time = time.time()

            self.is_playing = True
            self.is_paused = False
            visual_start = now_perf()
            self.set_play_pause_visual(True)
            perf_log("player.visual_icon_applied", start=visual_start, playing=True)

            perf_log(
                "player.click_to_play_done",
                start=play_click_start,
                seconds=seconds,
                focus=self.has_audio_focus,
            )

            self.start_player_loop()

        except Exception as e:
            self.is_playing = False
            self.is_paused = False
            self.set_play_pause_visual(False)
            perf_log("player.play_error", error=str(e))
            self.log(f"No se pudo saltar a esa posición: {e}")

    def start_player_loop(self):
        try:
            if self.player_loop_after_id:
                self.after_cancel(self.player_loop_after_id)
        except Exception:
            pass
        self.player_loop_after_id = None
        self.play_pause_visual_token = 0
        self.update_player_loop()

    def pause_audio(self):
        pause_start = now_perf()
        if not self.is_loaded:
            perf_log("player.pause_ignored_not_loaded")
            return
        try:
            self.update_current_position()
            pygame.mixer.music.pause()
            self.is_playing = False
            self.is_paused = True
            try:
                if self.player_loop_after_id:
                    self.after_cancel(self.player_loop_after_id)
            except Exception:
                pass
            self.player_loop_after_id = None
            visual_start = now_perf()
            self.set_play_pause_visual(False)
            perf_log("player.visual_icon_applied", start=visual_start, playing=False)
            perf_log("player.pause_done", start=pause_start, position=self.position)
        except Exception as e:
            self.log(f"Error pausando audio: {e}")

    def update_current_position(self):
        if self.is_playing:
            elapsed = time.time() - self.start_time
            self.position = max(0, min(self.start_offset + elapsed, self.duration))

    def update_player_loop(self):
        self.player_loop_after_id = None
        if not self.is_loaded or not self.is_playing:
            return
        self.update_current_position()
        progress = self.position / self.duration if self.duration > 0 else 0
        self.draw_seek_bar_with_hover(progress)
        self.current_time_label.configure(text=format_time(self.position))
        self.total_time_label.configure(text=format_time(self.duration))
        if self.position >= self.duration:
            if self.library_files:
                self.is_playing = False
                self.is_paused = False
                self.position = 0.0
                self.after(50, lambda: self.next_track(autoplay=True))
                return
            self.is_playing = False
            self.is_paused = False
            self.position = 0.0
            self.set_play_pause_visual(False)
            self.draw_seek_bar(0)
            self.current_time_label.configure(text="0:00")
            return
        self.player_loop_after_id = self.after(250, self.update_player_loop)

    def draw_seek_bar_with_hover(self, progress: float):
        """
        Redibuja la barra manteniendo visible la etiqueta de tiempo
        si el cursor sigue encima, aunque el ratón esté quieto.
        """
        if self.seek_hover_active and self.seek_hover_x is not None:
            hover_seconds = (
                self.seek_hover_seconds
                if self.seek_hover_seconds is not None
                else self.position_from_x(self.seek_hover_x)
            )

            self.draw_seek_bar(
                progress,
                hover_seconds=hover_seconds,
                hover_x=self.seek_hover_x
            )
        else:
            self.draw_seek_bar(progress)

    def position_from_x(self, x: int) -> float:
        width = int(self.seek_canvas.winfo_width())

        if width <= 1:
            width = self.seek_canvas_width

        x = max(0, min(width, x))

        if self.duration <= 0:
            return 0

        return (x / width) * self.duration

    def draw_seek_bar(self, progress: float, hover_seconds: float | None = None, hover_x: int | None = None):
        self.seek_canvas.delete("all")
        width = int(self.seek_canvas.winfo_width())
        if width <= 1:
            width = self.seek_canvas_width
        progress = max(0, min(1, progress))
        center_y = 20
        self.seek_canvas.create_line(8, center_y, width - 8, center_y, fill=COLORS["bar_bg"], width=3, capstyle=tk.ROUND)
        fill_w = 8 + (width - 16) * progress
        if progress > 0:
            self.seek_canvas.create_line(8, center_y, fill_w, center_y, fill=COLORS["text_strong"], width=3, capstyle=tk.ROUND)
        knob_x = fill_w
        self.seek_canvas.create_oval(knob_x - 4, center_y - 4, knob_x + 4, center_y + 4, fill=COLORS["text_strong"], outline="")
        if hover_seconds is not None and hover_x is not None:
            self.draw_canvas_tooltip(hover_x, hover_seconds)

    def draw_canvas_tooltip(self, x: int, seconds: float):
        width = int(self.seek_canvas.winfo_width()) or self.seek_canvas_width
        text = format_time(seconds)

        x = max(28, min(width - 28, x))

        # Tooltip por encima del punto, estilo Spotify.
        # Lo colocamos dentro del canvas para que no se recorte.
        y = 0

        self.seek_canvas.create_rectangle(
            x - 22,
            y,
            x + 22,
            y + 16,
            fill="#0F172A",
            outline=COLORS["border"]
        )
        self.seek_canvas.create_text(
            x,
            y + 8,
            text=text,
            fill=COLORS["text_strong"],
            font=("Arial", 8, "bold")
        )

    def position_from_event(self, event) -> float:
        width = int(self.seek_canvas.winfo_width())
        if width <= 1:
            width = self.seek_canvas_width
        x = max(0, min(width, event.x))
        if self.duration <= 0:
            return 0
        return (x / width) * self.duration

    def on_seek_click(self, event):
        if not self.is_loaded:
            return

        selected = self.position_from_event(event)

        self.seek_hover_active = True
        self.seek_hover_x = event.x
        self.seek_hover_seconds = selected

        progress = selected / self.duration if self.duration > 0 else 0
        self.draw_seek_bar(progress, hover_seconds=selected, hover_x=event.x)
        self.current_time_label.configure(text=format_time(selected))

    def on_seek_drag(self, event):
        if not self.is_loaded:
            return

        selected = self.position_from_event(event)

        self.seek_hover_active = True
        self.seek_hover_x = event.x
        self.seek_hover_seconds = selected

        progress = selected / self.duration if self.duration > 0 else 0
        self.draw_seek_bar(progress, hover_seconds=selected, hover_x=event.x)
        self.current_time_label.configure(text=format_time(selected))

    def on_seek_release(self, event):
        if not self.is_loaded:
            return

        selected = self.position_from_event(event)

        self.seek_hover_active = True
        self.seek_hover_x = event.x
        self.seek_hover_seconds = selected

        self.position = selected
        self.start_offset = selected

        if self.is_playing:
            self.play_from_position(selected)
        else:
            progress = selected / self.duration if self.duration > 0 else 0
            self.draw_seek_bar(progress, hover_seconds=selected, hover_x=event.x)
            self.current_time_label.configure(text=format_time(selected))

    def on_seek_hover(self, event):
        if not self.is_loaded:
            self.seek_hover_active = False
            self.seek_hover_x = None
            self.seek_hover_seconds = None
            self.draw_seek_bar(0)
            return

        selected = self.position_from_event(event)

        self.seek_hover_active = True
        self.seek_hover_x = event.x
        self.seek_hover_seconds = selected

        progress = self.position / self.duration if self.duration > 0 else 0
        self.draw_seek_bar(progress, hover_seconds=selected, hover_x=event.x)

    def on_seek_leave(self, event):
        self.seek_hover_active = False
        self.seek_hover_x = None
        self.seek_hover_seconds = None

        progress = self.position / self.duration if self.duration > 0 else 0
        self.draw_seek_bar(progress)

    @staticmethod
    def get_audio_duration(audio_path: str) -> float:
        return get_audio_duration_fast(audio_path)
