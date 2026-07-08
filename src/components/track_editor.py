"""
Editor de pista de StemForge.

Permite cargar una pista, marcar IN/OUT, reproducir el recorte, navegar con
zoom sobre la waveform y exportar el fragmento. Comparte el subsistema de audio
con el reproductor principal, por eso coordina el foco mediante callbacks que
recibe desde MainWindow.
"""

import os
import time
import uuid
import threading

import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog

from ..config import PLAYER_TEMP_FOLDER, get_ffmpeg_executable
from ..i18n import t
from ..i18n.format_labels import display_export_format, internal_export_format
from ..utils import ensure_dir, format_time
from ..app_logger import log_to_file, log_exception, run_subprocess_hidden
from ..perf_logger import now_perf, perf_log
from ..editor_services.export_service import EXPORT_FORMATS, get_export_settings as service_get_export_settings, get_unique_path as service_get_unique_path, build_cut_output_path
from ..editor_services.audio_transform_service import build_transform_settings, build_audio_filter, add_suffix_to_path
from ..editor_services.audio_focus_service import EditorAudioFocus
from ..editor_services.music_key_service import camelot_from_shift, display_key_from_shift, parse_key_name
from ..editor_services.canvas_layers import EditorCanvasLayers
from ..editor_services.editor_load_service import EditorLoadService, EditorLoadResult
from ..editor_services.editor_load_service import EDITOR_COLORED_WAVEFORM_BARS
from ..editor_services.colored_waveform_service import COLORED_WAVEFORM_VERSION, build_colored_waveform_values
from ..app_cache import get_cached_analysis, save_colored_waveform_cache
from ..theme import COLORS, FONTS
from .section_card import SectionCard
from .icon_loader import IconStore
from .icon_button import IconButton
from .fast_transport_button import FastTransportButton


PLAY_ICON = "▶"
PAUSE_ICON = "⏸"
EDITOR_ICON_SIZE = (24, 24)
EDITOR_NAV_ICON_SIZE = (20, 20)


class TrackEditor(SectionCard):
    """
    Panel visual y lógica de recorte de audio.

    Reglas de diseño:
    - abrir o cargar el editor no debe parar el reproductor inferior;
    - solo toma foco de audio cuando el usuario pulsa Play en el editor;
    - la carga y render de waveform se delegan en servicios para no bloquear UI;
    - MainWindow coordina qué transporte responde a teclado y qué audio se para.
    """

    def __init__(
        self,
        parent,
        get_current_file,
        stop_main_player,
        restore_main_player,
        audio_session=None,
        log_callback=None,
        on_export=None,
        get_default_export_folder=None,
        get_library_files=None,
        on_track_loaded_for_analysis=None,
    ):
        super().__init__(
            parent,
            title=t("editor.title"),
            icon="icon:scissors",
            subtitle=t("editor.subtitle"),
            start_expanded=False,
            on_expand=self.on_expand_editor,
            on_collapse=self.on_collapse_editor
        )

        self.get_current_file = get_current_file
        self.stop_main_player = stop_main_player
        self.restore_main_player = restore_main_player
        self.audio_session = audio_session
        self.log_callback = log_callback or (lambda text: None)
        self.on_export = on_export or (lambda path: None)
        self.get_default_export_folder = get_default_export_folder or (lambda: None)
        self.get_library_files = get_library_files or (lambda: [])
        self.on_track_loaded_for_analysis = on_track_loaded_for_analysis or (lambda path: None)
        self.export_folder = None
        self.load_token = None
        self.waveform_worker_token = None
        self.is_loading = False
        self.loading_file = None
        self.editor_volume_var = ctk.DoubleVar(value=80)
        self.source_bpm_var = tk.StringVar(value="")
        self.target_bpm_var = tk.StringVar(value="")
        self.key_shift_var = tk.StringVar(value="0")
        self.original_bpm = None
        self.original_key_name = None
        self.original_camelot = None
        self.original_musical_key = None
        self._transform_update_after_id = None

        self.export_formats = list(EXPORT_FORMATS)
        self.export_format_var = ctk.StringVar(value=display_export_format("FLAC sin pérdida"))

        ensure_dir(PLAYER_TEMP_FOLDER)

        self.original_file = None
        self.preview_file = None
        self.duration = 0.0

        self.start_time = 0.0
        self.end_time = 0.0
        self.position = 0.0
        self.view_start = 0.0
        self.view_duration = 0.0
        self.follow_playback = True
        self.panning = False
        self.pan_start_x = 0
        self.pan_start_view = 0.0
        self.waveform_color_mode = "rgb"

        self.is_loaded = False
        self.is_playing = False
        self.is_paused = False

        # True solo cuando el audio que está cargado/sonando en pygame.mixer.music
        # pertenece al editor. Esto evita que abrir/cargar el editor pare el
        # reproductor inferior por accidente.
        self.audio_focus = EditorAudioFocus()
        self.audio_focus.set_volume(float(self.editor_volume_var.get()) / 100.0)
        self.load_service = EditorLoadService()
        self.has_audio_focus = False
        self.editor_loop_after_id = None
        self.editor_transport_action_after_id = None
        self.editor_play_visual_token = 0
        self.current_editor_play_visual = None
        self.current_editor_play_state = None
        self.last_editor_play_request_time = 0.0
        self.last_editor_play_request_seconds = None

        self.play_wall_time = 0.0
        self.play_start_offset = 0.0

        self.dragging = None
        self.hover_x = None
        self.hover_seconds = None
        self._last_hover_draw_x = None

        self.waveform_values = []
        self.colored_waveform_values = []

        self.canvas_width = 900
        self.canvas_height = 150
        self.bar_left = 36
        self.bar_right = self.canvas_width - 36
        self.bar_y = 76
        self.wave_top = 28
        self.wave_bottom = 124

        self.track_selector_var = tk.StringVar(value="Elegir pista del editor")
        self.selector_name_to_path = {}
        self.icons = IconStore()
        self._editor_play_icon_ref = self._get_icon("play", size=EDITOR_ICON_SIZE, variant="black")
        self._editor_pause_icon_ref = self._get_icon("pause", size=EDITOR_ICON_SIZE, variant="black")
        self._last_selector_signature = None
        self._selector_refresh_after_id = None
        self._viewport_redraw_after_id = None
        self._build_editor_ui()
        self.after(900, self.audio_focus.prewarm_async)
        self.target_bpm_var.trace_add("write", self.on_transform_vars_changed)
        self.key_shift_var.trace_add("write", self.on_transform_vars_changed)
        self.canvas_layers = EditorCanvasLayers(self)

    def log(self, text: str):
        self.log_callback(text)

    # ------------------------------------------------------------
    # UI
    # ------------------------------------------------------------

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

    def set_editor_play_visual(self, playing: bool, state: str | None = None, defer: bool = False):
        """
        v36.8.3:
        Usa FastTransportButton vectorial con repintado inmediato del canvas.
        """
        if not hasattr(self, "play_button"):
            return

        if not hasattr(self, "current_editor_play_visual"):
            self.current_editor_play_visual = None
            self.current_editor_play_state = None

        desired = "pause" if playing else "play"
        desired_state = state if state is not None else self.current_editor_play_state

        if (
            self.current_editor_play_visual == desired
            and self.current_editor_play_state == desired_state
        ):
            return

        self.current_editor_play_visual = desired
        self.current_editor_play_state = desired_state

        if hasattr(self.play_button, "set_playing"):
            if desired_state is not None:
                self.play_button.configure(state=desired_state)
            self.play_button.set_playing(playing, repaint_now=True)
            try:
                self.play_button.canvas.update_idletasks()
            except Exception:
                pass
        else:
            fallback = PAUSE_ICON if playing else PLAY_ICON
            kwargs = {"text": fallback}
            if desired_state is not None:
                kwargs["state"] = desired_state
            self.play_button.configure(**kwargs)
            try:
                self.play_button.update_idletasks()
            except Exception:
                pass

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
        self.top_row.grid_columnconfigure(0, weight=1)
        self.top_row.grid_columnconfigure(1, weight=2)
        self.top_row.grid_columnconfigure(2, weight=1)

        # Espacio izquierdo para equilibrar visualmente el botón derecho.
        self.top_left_spacer = ctk.CTkFrame(self.top_row, fg_color="transparent", width=150, height=34)
        self.top_left_spacer.grid(row=0, column=0, sticky="w")

        self.track_selector_menu = ctk.CTkOptionMenu(
            self.top_row,
            values=["Sin pista cargada"],
            variable=self.track_selector_var,
            command=self.on_track_selector_change,
            width=430,
            height=34,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=FONTS["body"],
        )
        self.track_selector_menu.grid(row=0, column=1, sticky="ew", padx=10)

        # Se mantiene para compatibilidad interna, pero el título visible es el desplegable central.
        self.file_label = ctk.CTkLabel(
            self.top_row,
            text="",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )

        self.reload_button = ctk.CTkButton(
            self.top_row,
            text=t("editor.use_current"),
            image=self._get_icon("use_current", size=(16, 16)),
            compound="left",
            command=self.load_current_track,
            width=150,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.reload_button.grid(row=0, column=2, sticky="e")

        self.refresh_track_selector()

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
        self.canvas.bind("<MouseWheel>", self.on_canvas_mousewheel)
        self.canvas.bind("<Button-2>", self.on_pan_start)
        self.canvas.bind("<B2-Motion>", self.on_pan_drag)
        self.canvas.bind("<ButtonRelease-2>", self.on_pan_release)
        self.canvas.bind("<Button-3>", self.on_pan_start)
        self.canvas.bind("<B3-Motion>", self.on_pan_drag)
        self.canvas.bind("<ButtonRelease-3>", self.on_pan_release)

        self.zoom_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.zoom_row.pack(fill="x", padx=14, pady=(0, 6))

        ctk.CTkLabel(
            self.zoom_row,
            text=t("editor.zoom"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(side="left", padx=(0, 8))

        self.zoom_out_button = ctk.CTkButton(
            self.zoom_row,
            text="-",
            command=self.zoom_out,
            width=36,
            height=28,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=10,
            font=FONTS["button"],
        )
        self.zoom_out_button.pack(side="left", padx=(0, 8))

        self.zoom_in_button = ctk.CTkButton(
            self.zoom_row,
            text="+",
            command=self.zoom_in,
            width=36,
            height=28,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=10,
            font=FONTS["button"],
        )
        self.zoom_in_button.pack(side="left", padx=(0, 8))

        self.zoom_fit_button = ctk.CTkButton(
            self.zoom_row,
            text=t("editor.fit"),
            command=self.zoom_fit,
            width=54,
            height=28,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=10,
            font=FONTS["button"],
        )
        self.zoom_fit_button.pack(side="left", padx=(0, 12))

        self.follow_var = tk.BooleanVar(value=True)
        self.follow_checkbox = ctk.CTkCheckBox(
            self.zoom_row,
            text=t("editor.follow"),
            variable=self.follow_var,
            command=self.on_follow_toggle,
            width=80,
            checkbox_width=18,
            checkbox_height=18,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            font=FONTS["small"],
        )
        self.follow_checkbox.pack(side="left")

        self.zoom_hint_label = ctk.CTkLabel(
            self.zoom_row,
            text=t("editor.zoom_hint"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.zoom_hint_label.pack(side="right")

        self.waveform_mode_var = tk.StringVar(value="RGB")
        self.waveform_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.waveform_row.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkLabel(
            self.waveform_row,
            text=t("editor.waveform"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(side="left", padx=(0, 6))
        self.waveform_mode_menu = ctk.CTkOptionMenu(
            self.waveform_row,
            values=["RGB", "Blue"],
            variable=self.waveform_mode_var,
            command=self.on_waveform_mode_change,
            width=74,
            height=28,
            fg_color=COLORS["card_2"],
            button_color=COLORS["card_2"],
            button_hover_color=COLORS["card_hover"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=FONTS["small"],
        )
        self.waveform_mode_menu.pack(side="left", padx=(0, 10))

        self.info_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.info_row.pack(fill="x", padx=14, pady=(0, 6))

        self.selection_label = ctk.CTkLabel(
            self.info_row,
            text=t("editor.selection_empty"),
            font=FONTS["body"],
            text_color=COLORS["text"],
        )
        self.selection_label.pack(anchor="center")

        # Controles principales tipo reproductor
        self.transport_row = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.transport_row.pack(anchor="center", pady=(0, 8))

        self.transport_controls = ctk.CTkFrame(self.transport_row, fg_color="transparent")
        self.transport_controls.pack(anchor="center")

        self.back_button = IconButton(
            self.transport_controls,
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
            **self._button_image_kwargs("back_5", "↶ 5", EDITOR_NAV_ICON_SIZE, variant="cyan"),
        )
        self.back_button.grid(row=0, column=0, padx=6)

        self.play_button = FastTransportButton(
            self.transport_controls,
            command=self.toggle_play_selection,
            width=50,
            height=50,
            state="disabled",
            mode="play",
            fg_color=COLORS["text_strong"],
            hover_color="#DCE3EB",
            icon_color=COLORS["bg"],
            corner_radius=25,
        )
        self.play_button.grid(row=0, column=1, padx=6)

        self.forward_button = IconButton(
            self.transport_controls,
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
            **self._button_image_kwargs("forward_10", "10 ↷", EDITOR_NAV_ICON_SIZE, variant="cyan"),
        )
        self.forward_button.grid(row=0, column=2, padx=6)

        self.editor_volume_wrap = ctk.CTkFrame(self.transport_row, fg_color="transparent")
        self.editor_volume_wrap.pack(anchor="center", pady=(8, 0))

        volume_icon = self.icons.get("volume", size=(16, 16), variant="cyan")
        self.editor_volume_icon = ctk.CTkLabel(
            self.editor_volume_wrap,
            text="" if volume_icon else "Vol",
            image=volume_icon,
            font=FONTS["small"],
            text_color=COLORS["accent"],
            width=18,
        )
        self._editor_volume_icon_ref = volume_icon
        self.editor_volume_icon.pack(side="left", padx=(0, 6))

        self.editor_volume_slider = ctk.CTkSlider(
            self.editor_volume_wrap,
            from_=0,
            to=100,
            width=112,
            variable=self.editor_volume_var,
            command=self.on_editor_volume_change,
            fg_color=COLORS["card_2"],
            progress_color=COLORS["accent"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            state="disabled",
        )
        self.editor_volume_slider.pack(side="left", padx=(0, 6))

        self.editor_volume_label = ctk.CTkLabel(
            self.editor_volume_wrap,
            text="80%",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=40,
            anchor="w",
        )
        self.editor_volume_label.pack(side="left")

        self.transform_bar = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.transform_bar.pack(anchor="center", pady=(0, 10))

        self.bpm_stepper = self._build_stepper_control(
            self.transform_bar,
            label=t("editor.live_bpm"),
            variable=self.target_bpm_var,
            minus_command=lambda: self.step_bpm(-1),
            plus_command=lambda: self.step_bpm(1),
            reset_command=self.reset_bpm_transform,
            width=82,
        )
        self.bpm_stepper.pack(side="left", padx=(0, 16))

        self.key_stepper = self._build_stepper_control(
            self.transform_bar,
            label=t("editor.live_key"),
            variable=self.key_shift_var,
            minus_command=lambda: self.step_key(-1),
            plus_command=lambda: self.step_key(1),
            reset_command=self.reset_key_transform,
            width=74,
            display_getter=self.get_key_display_text,
        )
        self.key_stepper.pack(side="left")

        self.transform_meta_label = ctk.CTkLabel(
            self.editor_box,
            text="",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="center",
            justify="center",
        )
        self.transform_meta_label.pack(anchor="center", pady=(0, 10))
        self.refresh_key_display()

        # Zona inferior compacta: controles laterales y textos centrados en una sola franja.
        self.editor_lower_grid = ctk.CTkFrame(self.editor_box, fg_color="transparent")
        self.editor_lower_grid.pack(fill="x", padx=14, pady=(8, 10))
        self.editor_lower_grid.grid_columnconfigure(0, weight=1, minsize=310)
        self.editor_lower_grid.grid_columnconfigure(1, weight=2, minsize=520)
        self.editor_lower_grid.grid_columnconfigure(2, weight=1, minsize=310)

        self.left_actions_stack = ctk.CTkFrame(self.editor_lower_grid, fg_color="transparent")
        self.left_actions_stack.grid(row=0, column=0, sticky="sw", padx=(0, 12))

        self.editor_info_stack = ctk.CTkFrame(self.editor_lower_grid, fg_color="transparent")
        self.editor_info_stack.grid(row=0, column=1, sticky="nsew")

        self.right_actions_stack = ctk.CTkFrame(self.editor_lower_grid, fg_color="transparent")
        self.right_actions_stack.grid(row=0, column=2, sticky="se", padx=(12, 0))

        self.status_label = ctk.CTkLabel(
            self.editor_info_stack,
            text=t("editor.move_hint"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="center",
            justify="center",
            wraplength=720,
        )
        self.status_label.pack(anchor="center", pady=(0, 10))

        self.export_folder_label = ctk.CTkLabel(
            self.editor_info_stack,
            text=t("editor.destination_current"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="center",
            justify="center",
            wraplength=760,
        )
        self.export_folder_label.pack(anchor="center", pady=(0, 10))

        self.export_format_hint = ctk.CTkLabel(
            self.editor_info_stack,
            text=t("editor.recommendation"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="center",
            justify="center",
            wraplength=720,
        )
        self.export_format_hint.pack(anchor="center")

        # Acciones secundarias
        self.actions_row = ctk.CTkFrame(self.left_actions_stack, fg_color="transparent")
        self.actions_row.pack(anchor="w", pady=(0, 10))

        self.mark_start_button = ctk.CTkButton(
            self.actions_row,
            text=t("editor.mark_start_here"),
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
            text=t("editor.mark_end_here"),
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

        self.export_button = ctk.CTkButton(
            self.right_actions_stack,
            text=t("editor.export_button"),
            image=self._get_icon("export", size=(16, 16), variant="black"),
            compound="left",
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
        self.export_button.pack(anchor="e", pady=(0, 10))

        self.export_folder_row = ctk.CTkFrame(self.right_actions_stack, fg_color="transparent")
        self.export_folder_row.pack(anchor="e")

        self.choose_export_folder_button = ctk.CTkButton(
            self.export_folder_row,
            text=t("editor.choose_destination"),
            image=self._get_icon("choose_folder", size=(16, 16), variant="cyan"),
            compound="left",
            command=self.choose_export_folder,
            width=130,
            height=32,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.choose_export_folder_button.pack(anchor="e")

        self.reset_export_folder_button = ctk.CTkButton(
            self.export_folder_row,
            text=t("editor.return_main_folder"),
            image=self._get_icon("folder_work", size=(16, 16), variant="cyan"),
            compound="left",
            command=self.reset_export_folder,
            width=185,
            height=32,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )

        self.export_format_row = ctk.CTkFrame(self.left_actions_stack, fg_color="transparent")
        self.export_format_row.pack(anchor="w")

        self.export_format_label = ctk.CTkLabel(
            self.export_format_row,
            text=t("editor.export_format"),
            font=FONTS["body"],
            text_color=COLORS["text"],
        )
        self.export_format_label.pack(side="left", padx=(0, 10))

        self.export_format_menu = ctk.CTkOptionMenu(
            self.export_format_row,
            values=[display_export_format(value) for value in self.export_formats],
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

        self.update_export_folder_label()
        self.draw_editor_bar()

    def _build_plain_transform_entry(self, parent, label: str, variable: tk.StringVar, width: int):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        ctk.CTkLabel(
            wrap,
            text=label,
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(anchor="center", pady=(0, 3))
        ctk.CTkEntry(
            wrap,
            textvariable=variable,
            width=width,
            height=30,
            fg_color=COLORS["input"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            justify="center",
            font=FONTS["body"],
        ).pack(anchor="center")
        return wrap

    def _build_stepper_control(
        self,
        parent,
        label: str,
        variable: tk.StringVar,
        minus_command,
        plus_command,
        reset_command,
        width: int,
        display_getter=None,
    ):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        title_label = ctk.CTkLabel(
            wrap,
            text=label,
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        title_label.pack(anchor="center", pady=(0, 3))

        row = ctk.CTkFrame(wrap, fg_color="transparent")
        row.pack(anchor="center")

        ctk.CTkButton(
            row,
            text="-",
            command=minus_command,
            width=30,
            height=30,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=10,
            font=FONTS["button"],
        ).pack(side="left", padx=(0, 4))

        if display_getter:
            value_widget = ctk.CTkLabel(
                row,
                text=display_getter(),
                width=width,
                height=30,
                fg_color=COLORS["input"],
                text_color=COLORS["text"],
                corner_radius=10,
                font=FONTS["button"],
                anchor="center",
            )
            value_widget.pack(side="left")
            wrap._value_label = value_widget
        else:
            entry = ctk.CTkEntry(
                row,
                textvariable=variable,
                width=width,
                height=30,
                fg_color=COLORS["input"],
                border_color=COLORS["border"],
                text_color=COLORS["text"],
                justify="center",
                font=FONTS["body"],
            )
            entry.pack(side="left")
            wrap._value_label = None

        ctk.CTkButton(
            row,
            text="+",
            command=plus_command,
            width=30,
            height=30,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=10,
            font=FONTS["button"],
        ).pack(side="left", padx=(4, 0))

        ctk.CTkButton(
            wrap,
            text=t("editor.transform_reset"),
            command=reset_command,
            width=70,
            height=24,
            fg_color="transparent",
            hover_color=COLORS["card_hover"],
            text_color=COLORS["muted"],
            corner_radius=8,
            font=FONTS["small"],
        ).pack(anchor="center", pady=(3, 0))

        return wrap

    def reset_audio_transform(self):
        self.reset_bpm_transform(update_status=False)
        self.reset_key_transform(update_status=False)
        self.apply_audio_transform_live()
        self.status_label.configure(text=t("editor.transform_reset_done"))

    def reset_bpm_transform(self, update_status: bool = True):
        bpm = self.source_bpm_var.get().strip()
        self.target_bpm_var.set(bpm)
        self.apply_audio_transform_live()
        if update_status:
            self.status_label.configure(text=t("editor.transform_bpm_reset_done"))

    def reset_key_transform(self, update_status: bool = True):
        self.key_shift_var.set("0")
        self.apply_audio_transform_live()
        self.refresh_key_display()
        if update_status:
            self.status_label.configure(text=t("editor.transform_key_reset_done"))

    def sync_transform_from_analysis(self, file_path: str):
        self.original_bpm = None
        self.original_key_name = None
        self.original_camelot = None
        self.original_musical_key = None
        self.source_bpm_var.set("")
        self.target_bpm_var.set("")
        self.key_shift_var.set("0")
        try:
            cached = get_cached_analysis(file_path)
            if not cached:
                self.refresh_key_display()
                return
            bpm, key_name, camelot = cached
            bpm_value = self._safe_float(str(bpm))
            if bpm_value:
                text = f"{bpm_value:g}"
                self.original_bpm = bpm_value
                self.source_bpm_var.set(text)
                self.target_bpm_var.set(text)
            self.original_key_name = key_name
            self.original_camelot = camelot
            self.original_musical_key = parse_key_name(key_name)
            self.apply_audio_transform_live()
            self.refresh_key_display()
        except Exception:
            self.refresh_key_display()

    def step_bpm(self, delta: int):
        current = self._safe_float(self.target_bpm_var.get())
        base = self._safe_float(self.source_bpm_var.get())
        if current is None:
            current = base or 120.0
        if base is None:
            self.source_bpm_var.set(f"{current:g}")
            self.original_bpm = current
        current = max(20.0, min(320.0, current + delta))
        self.target_bpm_var.set(f"{current:g}")
        self.apply_audio_transform_live()

    def step_key(self, delta: int):
        current = self._safe_float(self.key_shift_var.get()) or 0.0
        current = max(-24.0, min(24.0, current + delta))
        self.key_shift_var.set(f"{current:g}")
        self.apply_audio_transform_live()
        self.refresh_key_display()

    def on_transform_vars_changed(self, *_args):
        try:
            if self._transform_update_after_id:
                self.after_cancel(self._transform_update_after_id)
        except Exception:
            pass
        self._transform_update_after_id = self.after(220, self.apply_audio_transform_live)
        self.refresh_key_display()

    def apply_audio_transform_live(self):
        self._transform_update_after_id = None
        try:
            if not self.source_bpm_var.get().strip() and self.target_bpm_var.get().strip():
                self.source_bpm_var.set(self.target_bpm_var.get().strip())
            settings = build_transform_settings(
                self.source_bpm_var.get(),
                self.target_bpm_var.get(),
                self.key_shift_var.get(),
            )
            self.audio_focus.set_transform(settings)
        except Exception as e:
            self.status_label.configure(text=t("editor.transform_invalid", message=str(e)))

    def get_key_shift_value(self) -> float:
        return self._safe_float(self.key_shift_var.get()) or 0.0

    def get_key_display_text(self) -> str:
        return display_key_from_shift(self.original_musical_key, self.get_key_shift_value())

    def get_key_meta_text(self) -> str:
        shift = self.get_key_shift_value()
        camelot = camelot_from_shift(self.original_musical_key, shift)
        shift_text = f"{int(round(shift)):+d} st" if abs(shift) >= 0.5 else "0 st"
        if camelot and camelot != "--":
            return f"{camelot}  |  {shift_text}"
        return shift_text

    def refresh_key_display(self):
        try:
            value_label = getattr(self.key_stepper, "_value_label", None)
            if value_label:
                value_label.configure(text=self.get_key_display_text())
            if hasattr(self, "transform_meta_label"):
                self.transform_meta_label.configure(text=t("editor.key_meta", meta=self.get_key_meta_text()))
        except Exception:
            pass

    @staticmethod
    def _safe_float(value: str) -> float | None:
        try:
            text = str(value or "").strip().replace(",", ".")
            return float(text) if text else None
        except Exception:
            return None

    def on_editor_volume_change(self, value):
        volume = max(0.0, min(100.0, float(value or 0.0)))
        try:
            self.audio_focus.set_volume(volume / 100.0)
        except Exception:
            pass
        try:
            self.editor_volume_label.configure(text=f"{int(volume)}%")
        except Exception:
            pass

    def selector_display_name(self, path: str) -> str:
        name = os.path.basename(path)
        # Mantiene nombres legibles sin romper el ancho del desplegable.
        return name if len(name) <= 72 else name[:34] + "..." + name[-30:]

    def schedule_refresh_track_selector(self, delay_ms: int = 150):
        try:
            if self._selector_refresh_after_id:
                self.after_cancel(self._selector_refresh_after_id)
        except Exception:
            pass
        self._selector_refresh_after_id = self.after(delay_ms, self.refresh_track_selector)

    def refresh_track_selector(self):
        try:
            valid_ext = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".webm", ".mp4")
            files = []

            if self.export_folder and os.path.isdir(self.export_folder):
                for name in os.listdir(self.export_folder):
                    path = os.path.join(self.export_folder, name)
                    if os.path.isfile(path) and name.lower().endswith(valid_ext):
                        files.append(path)
                files.sort(key=lambda p: os.path.basename(p).lower())
            else:
                files = [p for p in self.get_library_files() if p and os.path.exists(p)]

            deduped_files = []
            seen_files = set()
            for path in files:
                full = os.path.abspath(path)
                if full in seen_files:
                    continue
                seen_files.add(full)
                deduped_files.append(path)
            files = deduped_files

            if not files:
                folder = None
                try:
                    if self.original_file and os.path.exists(self.original_file):
                        folder = os.path.dirname(self.original_file)
                except Exception:
                    folder = None

                if not folder:
                    try:
                        folder = self.get_default_export_folder()
                    except Exception:
                        folder = None

                if folder and os.path.isdir(folder):
                    valid_ext = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".webm", ".mp4")
                    files = [
                        os.path.join(folder, name)
                        for name in os.listdir(folder)
                        if name.lower().endswith(valid_ext)
                    ]
                    files.sort(key=lambda p: os.path.basename(p).lower())

            signature = tuple(
                (os.path.abspath(p), os.path.getmtime(p) if os.path.exists(p) else 0)
                for p in files
            )
            current_abs = os.path.abspath(self.original_file) if self.original_file else ""

            if self._last_selector_signature == (signature, current_abs):
                return

            names = []
            seen = set()
            self.selector_name_to_path = {}

            for path in files:
                base_display = self.selector_display_name(path)
                display = base_display
                counter = 2
                while display in seen:
                    display = f"{base_display} ({counter})"
                    counter += 1
                seen.add(display)
                names.append(display)
                self.selector_name_to_path[display] = path

            if not names:
                names = ["Sin pistas en la carpeta"]
                self.track_selector_var.set("Sin pistas en la carpeta")
            else:
                current_path = self.original_file
                current_display = self.selector_display_name(current_path) if current_path else None
                if current_display and current_display in self.selector_name_to_path:
                    self.track_selector_var.set(current_display)
                elif self.track_selector_var.get() not in names:
                    self.track_selector_var.set(names[0])

            self.track_selector_menu.configure(values=names)
            self._last_selector_signature = (signature, current_abs)
            log_to_file(f"[EDITOR] selector refreshed tracks={len(files)}")
        except Exception as e:
            self.log(f"No se pudo actualizar selector del editor: {e}")

    def on_track_selector_change(self, selected_name: str):
        if selected_name in ("Elegir pista del editor", "Sin pistas en la carpeta"):
            return
        path = getattr(self, "selector_name_to_path", {}).get(selected_name)
        if not path:
            return
        self.load_file(path, stop_main=False)

    # ------------------------------------------------------------
    # Open / close
    # ------------------------------------------------------------

    def on_expand_editor(self):
        # Ya NO paramos el reproductor al abrir.
        self.status_label.configure(text="Abriendo editor...")
        self.after(60, lambda: self.load_current_track(stop_main=False) if self.is_expanded else None)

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

    def open_file_from_stem(self, file_path: str, *, export_folder: str | None = None):
        if not file_path or not os.path.exists(file_path):
            self.status_label.configure(text="No se pudo abrir el stem en el editor: archivo no disponible.")
            return

        if export_folder and os.path.isdir(export_folder):
            self.set_export_folder(export_folder)
            self.refresh_track_selector()

        if not self.is_expanded:
            self.body.pack(fill="x", padx=18, pady=(0, 18))
            self.toggle_button.configure(text=t("common.hide"))
            self.is_expanded = True

        self.status_label.configure(text=f"Stem enviado al editor: {os.path.basename(file_path)}")
        self.load_file(file_path, stop_main=False)

    def load_file(self, file_path: str, stop_main=False, force_reload: bool = False):
        if stop_main:
            self.stop_main_player()

        self.schedule_refresh_track_selector()

        if force_reload:
            self.load_token = uuid.uuid4().hex
            self.waveform_worker_token = uuid.uuid4().hex
            self.is_loading = False
            self.loading_file = None
            self.is_loaded = False
            self.preview_file = None
            self.waveform_values = []
            self.colored_waveform_values = []
            try:
                self.canvas_layers.clear_image_cache()
            except Exception:
                pass
            self.draw_editor_bar()

        if self.is_loading:
            try:
                if self.loading_file and os.path.abspath(self.loading_file) == os.path.abspath(file_path):
                    self.status_label.configure(text="El editor ya está cargando esta pista...")
                    self.log(f"Editor ignorado: ya cargando {os.path.basename(file_path)}")
                    return
            except Exception:
                pass
            self.status_label.configure(text="El editor está terminando de cargar la pista anterior...")
            self.log("Editor ignorado: carga anterior todavía en curso.")
            return

        # Si el editor estaba SONANDO, lo paramos.
        # Si solo hay una marca stale de foco, NO tocamos pygame: podría estar sonando
        # el reproductor inferior. Esto evita que "Usar canción actual" mate el audio.
        if self.has_audio_focus and self.is_playing:
            self.stop_editor_audio(reset_position=False)
        elif self.has_audio_focus and not self.is_playing:
            self.has_audio_focus = False
            try:
                self.audio_focus.has_focus = False
                self.audio_focus.loaded_preview_file = None
            except Exception:
                pass

        # Si ya está cargado ese mismo archivo, no recalculamos todo.
        if (
            not force_reload
            and
            self.is_loaded
            and self.original_file
            and os.path.abspath(self.original_file) == os.path.abspath(file_path)
            and self.preview_file
            and os.path.exists(self.preview_file)
        ):
            self.status_label.configure(text=t("editor.already_current"))
            self.log(f"Editor reutilizado con: {os.path.basename(file_path)}")
            return

        self.original_file = file_path
        self.is_loading = True
        self.loading_file = file_path
        try:
            self.after(650, lambda p=file_path: self.on_track_loaded_for_analysis(p))
        except Exception:
            pass
        self.file_label.configure(text=os.path.basename(file_path))
        self.track_selector_var.set(self.selector_display_name(file_path))
        self.status_label.configure(text="Preparando editor en segundo plano...")
        self.waveform_values = []
        self.colored_waveform_values = []
        self.draw_editor_bar()

        # No llamamos a disable_controls() aquí.
        # Cargar una pista en el editor NO debe tocar pygame ni parar el reproductor.
        # Solo desactivamos botones de UI mientras carga.
        self.is_loaded = False
        self.set_editor_play_visual(False, state="disabled")
        self.back_button.configure(state="disabled")
        self.forward_button.configure(state="disabled")
        self.mark_start_button.configure(state="disabled")
        self.mark_end_button.configure(state="disabled")
        self.export_button.configure(state="disabled")
        self.zoom_in_button.configure(state="disabled")
        self.zoom_out_button.configure(state="disabled")
        self.zoom_fit_button.configure(state="disabled")
        self.editor_volume_slider.configure(state="disabled")
        self.selection_label.configure(text=t("editor.selection_empty"))

        token = uuid.uuid4().hex
        self.load_token = token

        thread = threading.Thread(
            target=self._load_file_worker,
            args=(file_path, token),
            daemon=True
        )
        thread.start()

    def _load_file_worker(self, file_path: str, token: str):
        try:
            result = self.load_service.load(file_path)

            if self.load_token != token:
                log_to_file("[EDITOR] worker ignored: token changed after load service")
                return

            self.after(0, lambda r=result, t=token: self._apply_loaded_file(r, t))

        except Exception as e:
            msg = str(e)
            log_exception("[EDITOR] Error cargando editor", e)
            self.after(0, lambda m=msg, t=token: self._editor_load_failed(m, t))

    def _apply_loaded_file(self, result: EditorLoadResult, token: str):
        if self.load_token != token:
            log_to_file("[EDITOR] apply ignored: token changed")
            return

        self.is_loading = False
        self.loading_file = None
        self.original_file = result.file_path
        self.preview_file = result.preview_wav
        self.duration = result.duration
        self.waveform_values = result.waveform_values or []
        pending_colored_waveform_values = result.colored_waveform_values or []
        self.colored_waveform_values = []
        self.start_time = 0.0
        self.end_time = self.duration
        self.position = self.start_time
        self.play_start_offset = self.start_time
        self.set_viewport(0.0, self.duration, redraw=False)

        self.is_loaded = True
        self.is_playing = False
        self.is_paused = False

        # Cargar en editor solo prepara datos/preview/waveform.
        # No roba el foco de audio al reproductor inferior.
        self.has_audio_focus = False
        try:
            self.audio_focus.has_focus = False
            self.audio_focus.loaded_preview_file = None
        except Exception:
            pass

        self.enable_controls()
        self.sync_transform_from_analysis(result.file_path)
        self.schedule_refresh_track_selector()
        self.update_selection_label()
        draw_start = time.perf_counter()
        self.draw_editor_bar()
        log_to_file(f"[EDITOR] initial draw elapsed={time.perf_counter() - draw_start:.3f}s colored={bool(self.colored_waveform_values)}")

        self.status_label.configure(
            text=t("editor.loaded")
        )
        self.log(f"Editor cargado con: {os.path.basename(result.file_path)} ({result.elapsed:.2f}s)")
        log_to_file(
            f"[EDITOR] loaded elapsed={result.elapsed:.2f}s "
            f"generated_preview={result.generated_preview} "
            f"waveform_generated={result.waveform_generated} "
            f"file={result.file_path}"
        )
        self._start_deferred_waveform_worker(
            result.file_path,
            result.preview_wav,
            token,
            cached_values=pending_colored_waveform_values,
        )

    def _start_deferred_waveform_worker(self, file_path: str, preview_wav: str, load_token: str, cached_values: list[dict] | None = None):
        token = uuid.uuid4().hex
        self.waveform_worker_token = token
        self.status_label.configure(text=t("editor.status_generating_waveform"))
        cached_values = cached_values or []
        if cached_values:
            self.after(250, lambda v=cached_values, lt=load_token, t=token: self._apply_deferred_waveform(v, lt, t))
            return
        threading.Thread(
            target=self._deferred_waveform_worker,
            args=(file_path, preview_wav, load_token, token),
            daemon=True,
        ).start()

    def _deferred_waveform_worker(self, file_path: str, preview_wav: str, load_token: str, token: str):
        try:
            values = build_colored_waveform_values(
                preview_wav,
                bars=EDITOR_COLORED_WAVEFORM_BARS,
                cooperative=True,
            )
            if values:
                save_colored_waveform_cache(
                    file_path,
                    values,
                    bars=EDITOR_COLORED_WAVEFORM_BARS,
                    version=COLORED_WAVEFORM_VERSION,
                )
            self.after(0, lambda v=values, lt=load_token, t=token: self._apply_deferred_waveform(v, lt, t))
        except Exception as e:
            log_exception("[EDITOR] Error generando waveform diferida", e)

    def _apply_deferred_waveform(self, values: list[dict], load_token: str, token: str):
        if self.load_token != load_token or self.waveform_worker_token != token:
            return
        if not values:
            self.status_label.configure(text=t("editor.status_waveform_unavailable"))
            return
        self.colored_waveform_values = values
        try:
            self.canvas_layers.clear_image_cache()
        except Exception:
            pass
        draw_start = time.perf_counter()
        self.draw_editor_bar()
        log_to_file(f"[EDITOR] deferred colored draw elapsed={time.perf_counter() - draw_start:.3f}s values={len(values)}")
        self.status_label.configure(text=t("editor.loaded"))

    def _editor_load_failed(self, message: str, token: str):
        if self.load_token != token:
            return
        self.is_loading = False
        self.loading_file = None
        self.status_label.configure(text=f"Error cargando editor: {message}")
        self.disable_controls()

    def enable_controls(self):
        self.set_editor_play_visual(False, state="normal")
        self.back_button.configure(state="normal")
        self.forward_button.configure(state="normal")
        self.mark_start_button.configure(state="normal")
        self.mark_end_button.configure(state="normal")
        self.export_button.configure(state="normal")
        self.zoom_in_button.configure(state="normal")
        self.zoom_out_button.configure(state="normal")
        self.zoom_fit_button.configure(state="normal")
        self.editor_volume_slider.configure(state="normal")

    def disable_controls(self):
        if self.has_audio_focus:
            self.stop_editor_audio(reset_position=False, release_focus=True)

        self.is_loaded = False
        self.set_editor_play_visual(False, state="disabled")
        self.back_button.configure(state="disabled")
        self.forward_button.configure(state="disabled")
        self.mark_start_button.configure(state="disabled")
        self.mark_end_button.configure(state="disabled")
        self.export_button.configure(state="disabled")
        self.zoom_in_button.configure(state="disabled")
        self.zoom_out_button.configure(state="disabled")
        self.zoom_fit_button.configure(state="disabled")
        self.editor_volume_slider.configure(state="disabled")
        self.selection_label.configure(text=t("editor.selection_empty"))
        self.draw_editor_bar()

    # ------------------------------------------------------------
    # Canvas / waveform
    # ------------------------------------------------------------

    def time_to_x(self, seconds: float) -> float:
        if self.duration <= 0:
            return self.bar_left

        seconds = max(0, min(self.duration, seconds))
        view_duration = self.view_duration if self.view_duration > 0 else self.duration
        ratio = (seconds - self.view_start) / view_duration

        return self.bar_left + ratio * (self.bar_right - self.bar_left)

    def x_to_time(self, x: int) -> float:
        if self.duration <= 0:
            return 0.0

        x = max(self.bar_left, min(self.bar_right, x))
        ratio = (x - self.bar_left) / (self.bar_right - self.bar_left)

        view_duration = self.view_duration if self.view_duration > 0 else self.duration
        return max(0.0, min(self.duration, self.view_start + ratio * view_duration))

    @staticmethod
    def format_time_for_canvas(seconds: float) -> str:
        return format_time(seconds)

    def set_viewport(self, start: float, duration: float, *, redraw: bool = True):
        if self.duration <= 0:
            self.view_start = 0.0
            self.view_duration = 0.0
            return

        min_view = min(self.duration, 1.0)
        duration = max(min_view, min(self.duration, float(duration or self.duration)))
        start = max(0.0, min(self.duration - duration, float(start or 0.0)))
        changed = abs(start - self.view_start) > 0.001 or abs(duration - self.view_duration) > 0.001
        self.view_start = start
        self.view_duration = duration
        if changed and redraw:
            self.draw_editor_bar()

    def schedule_viewport_redraw(self, delay_ms: int = 16):
        try:
            if self._viewport_redraw_after_id:
                self.after_cancel(self._viewport_redraw_after_id)
        except Exception:
            pass
        self._viewport_redraw_after_id = self.after(delay_ms, self._run_scheduled_viewport_redraw)

    def _run_scheduled_viewport_redraw(self):
        self._viewport_redraw_after_id = None
        self.draw_editor_bar()

    def ensure_time_visible(self, seconds: float, *, margin_ratio: float = 0.18):
        if self.duration <= 0 or self.view_duration <= 0 or self.view_duration >= self.duration:
            return

        margin = self.view_duration * margin_ratio
        view_end = self.view_start + self.view_duration
        new_start = self.view_start

        if seconds < self.view_start + margin:
            new_start = seconds - margin
        elif seconds > view_end - margin:
            new_start = seconds - self.view_duration + margin

        if abs(new_start - self.view_start) > 0.001:
            self.set_viewport(new_start, self.view_duration)

    def zoom_at(self, factor: float, center_time: float | None = None):
        if not self.is_loaded or self.duration <= 0:
            return

        if center_time is None:
            center_time = self.position
            if not (self.view_start <= center_time <= self.view_start + self.view_duration):
                center_time = self.view_start + self.view_duration / 2

        old_duration = self.view_duration if self.view_duration > 0 else self.duration
        new_duration = old_duration * factor
        local_ratio = (center_time - self.view_start) / old_duration if old_duration else 0.5
        local_ratio = max(0.0, min(1.0, local_ratio))
        new_start = center_time - local_ratio * new_duration
        self.set_viewport(new_start, new_duration, redraw=False)
        self.schedule_viewport_redraw()

    def zoom_in(self):
        self.zoom_at(0.6)

    def zoom_out(self):
        self.zoom_at(1.67)

    def zoom_fit(self):
        if not self.is_loaded:
            return
        self.set_viewport(0.0, self.duration, redraw=False)
        self.schedule_viewport_redraw()

    def scroll_view(self, delta_seconds: float):
        if not self.is_loaded or self.view_duration >= self.duration:
            return
        self.set_viewport(self.view_start + delta_seconds, self.view_duration, redraw=False)
        self.schedule_viewport_redraw()

    def on_follow_toggle(self):
        try:
            self.follow_playback = bool(self.follow_var.get())
        except Exception:
            self.follow_playback = True

    def on_waveform_mode_change(self, value=None):
        label = (value or "").strip().lower()
        self.waveform_color_mode = "blue" if label == "blue" else "rgb"
        try:
            self.waveform_mode_var.set("Blue" if self.waveform_color_mode == "blue" else "RGB")
        except Exception:
            pass
        try:
            self.canvas_layers.clear_image_cache()
        except Exception:
            pass
        self.draw_editor_bar()

    def on_canvas_mousewheel(self, event):
        if not self.is_loaded:
            return

        delta = 1 if event.delta > 0 else -1
        ctrl_pressed = bool(event.state & 0x0004)
        shift_pressed = bool(event.state & 0x0001)

        if ctrl_pressed:
            center_time = self.x_to_time(event.x)
            self.zoom_at(0.82 if delta > 0 else 1.22, center_time=center_time)
            return "break"

        if shift_pressed:
            self.scroll_view((-delta) * self.view_duration * 0.12)
            return "break"

        return None

    def on_pan_start(self, event):
        if not self.is_loaded:
            return
        self.panning = True
        self.pan_start_x = event.x
        self.pan_start_view = self.view_start
        try:
            self.canvas.configure(cursor="fleur")
        except Exception:
            pass

    def on_pan_drag(self, event):
        if not self.is_loaded or not self.panning:
            return
        width = max(1, self.bar_right - self.bar_left)
        delta_px = event.x - self.pan_start_x
        delta_seconds = -(delta_px / width) * self.view_duration
        self.set_viewport(self.pan_start_view + delta_seconds, self.view_duration)

    def on_pan_release(self, _event):
        self.panning = False
        try:
            self.canvas.configure(cursor="hand2")
        except Exception:
            pass

    def draw_editor_bar(self):
        if not hasattr(self, "canvas_layers"):
            return
        try:
            self.canvas_layers.draw()
        except Exception as e:
            log_exception("[EDITOR] Error dibujando canvas", e)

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
            self.ensure_time_visible(self.position)

            if self.is_playing:
                self.play_from_position(self.position)
            else:
                self.draw_editor_bar()

        self.dragging = None

    def on_canvas_motion(self, event):
        if not self.is_loaded:
            return

        # Evita redibujar toda la waveform con cada píxel de movimiento.
        # El tooltip sigue siendo fluido, pero sin machacar el canvas.
        hover_threshold = 12 if self.view_duration and self.duration / self.view_duration >= 10 else 6
        if self._last_hover_draw_x is not None and abs(event.x - self._last_hover_draw_x) < hover_threshold:
            return

        self._last_hover_draw_x = event.x
        self.hover_x = event.x
        self.hover_seconds = self.x_to_time(event.x)
        self.draw_editor_bar()

    def on_canvas_leave(self, event):
        self.hover_x = None
        self.hover_seconds = None
        self._last_hover_draw_x = None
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
            self.ensure_time_visible(self.position)

            if seek_if_position and self.is_playing:
                self.play_from_position(self.position)

        self.hover_x = x
        self.hover_seconds = selected_time

        self.schedule_refresh_track_selector()
        self.update_selection_label()
        self.draw_editor_bar()

    # ------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------

    def toggle_play_selection(self):
        """
        Alterna reproducción del recorte marcado.

        La UI cambia primero y la acción real de audio se agenda con `after(1)`.
        Ese pequeño diferido deja repintar el botón antes de cargar/reanudar
        audio, haciendo que el control se sienta inmediato.
        """
        if not self.is_loaded:
            return

        try:
            if self.editor_transport_action_after_id:
                try:
                    self.after_cancel(self.editor_transport_action_after_id)
                except Exception:
                    pass
                self.editor_transport_action_after_id = None

            if self.is_playing:
                self.update_current_position()
                self.is_playing = False
                self.is_paused = True

                try:
                    if self.editor_loop_after_id:
                        self.after_cancel(self.editor_loop_after_id)
                except Exception:
                    pass
                self.editor_loop_after_id = None

                self.set_editor_play_visual(False)
                self.draw_editor_bar()
                self.editor_transport_action_after_id = self.after(1, self._pause_editor_audio_after_visual)
                return

            seconds = self.position if self.is_paused else (self.position if self.position else self.start_time)
            self.is_playing = True
            self.is_paused = False
            self.position = max(self.start_time, min(seconds, self.end_time))
            self.play_start_offset = self.position
            self.play_wall_time = time.time()

            self.set_editor_play_visual(True)
            self.draw_editor_bar()
            self.editor_transport_action_after_id = self.after(1, lambda s=self.position: self._play_editor_audio_after_visual(s))

        except Exception as e:
            log_exception("[EDITOR] Error en toggle_play_selection", e)

    def _pause_editor_audio_after_visual(self):
        self.editor_transport_action_after_id = None
        try:
            self.audio_focus.pause()
        except Exception:
            pass

    def _play_editor_audio_after_visual(self, seconds: float):
        self.editor_transport_action_after_id = None
        try:
            self.play_from_position(seconds)
        except Exception as e:
            self.is_playing = False
            self.is_paused = False
            self.set_editor_play_visual(False)
            self.draw_editor_bar()
            log_exception("[EDITOR] Error reproduciendo tras cambio visual", e)

    def play_from_position(self, seconds: float):
        editor_play_start = now_perf()
        if not self.is_loaded or not self.preview_file:
            perf_log("editor.play_ignored_not_loaded")
            return

        seconds = max(self.start_time, min(seconds, self.end_time))

        now_request = now_perf()
        if (
            self.has_audio_focus
            and self.last_editor_play_request_seconds is not None
            and abs(seconds - self.last_editor_play_request_seconds) < 0.05
            and (now_request - self.last_editor_play_request_time) < 0.20
        ):
            perf_log("editor.play_duplicate_ignored", seconds=seconds)
            return

        self.last_editor_play_request_time = now_request
        self.last_editor_play_request_seconds = seconds

        try:
            # Si el editor ya tiene el foco de audio, no recargamos el WAV.
            self.audio_focus.has_focus = self.has_audio_focus
            self.audio_focus.ensure_loaded(self.preview_file, self.stop_main_player, self.audio_session)
            self.has_audio_focus = self.audio_focus.has_focus

            audio_start = now_perf()
            self.audio_focus.play(seconds)
            try:
                if self.audio_session:
                    self.audio_session.claim("editor", self.preview_file, reason="editor_play")
            except Exception:
                pass
            perf_log(
                "editor.play_call",
                start=audio_start,
                seconds=seconds,
                reused_focus=self.has_audio_focus,
            )

            self.position = seconds
            self.play_start_offset = self.audio_focus.play_start_offset
            self.play_wall_time = self.audio_focus.play_wall_time
            self.ensure_time_visible(self.position)

            self.is_playing = True
            self.is_paused = False
            visual_start = now_perf()
            self.set_editor_play_visual(True)
            perf_log("editor.visual_icon_applied", start=visual_start, playing=True)

            perf_log(
                "editor.click_to_play_done",
                start=editor_play_start,
                seconds=seconds,
                focus=self.has_audio_focus,
            )

            self.start_editor_loop()

        except Exception as e:
            self.is_playing = False
            self.is_paused = False
            self.set_editor_play_visual(False)
            self.draw_editor_bar()
            log_exception("[EDITOR] Error reproduciendo selección", e)
            perf_log("editor.play_error", error=str(e))
            self.status_label.configure(text=f"No se pudo reproducir selección: {e}")

    def start_editor_loop(self):
        try:
            if self.editor_loop_after_id:
                self.after_cancel(self.editor_loop_after_id)
        except Exception:
            pass
        self.editor_loop_after_id = None
        self.update_editor_loop()

    def pause_editor_audio(self):
        try:
            self.update_current_position()

            self.audio_focus.pause()

            self.is_playing = False
            self.is_paused = True
            try:
                if self.editor_loop_after_id:
                    self.after_cancel(self.editor_loop_after_id)
            except Exception:
                pass
            self.editor_loop_after_id = None
            visual_start = now_perf()
            self.set_editor_play_visual(False)
            perf_log("editor.visual_icon_applied", start=visual_start, playing=False)
            self.draw_editor_bar()

        except Exception:
            pass

    def stop_editor_audio(self, reset_position=True, release_focus=True):
        try:
            self.audio_focus.has_focus = self.has_audio_focus
            self.audio_focus.stop(release_focus=release_focus)
            self.has_audio_focus = self.audio_focus.has_focus
            try:
                if self.audio_session and release_focus:
                    self.audio_session.release("editor", reason="editor_stop")
            except Exception:
                pass

            self.is_playing = False
            self.is_paused = False

            try:
                if self.editor_loop_after_id:
                    self.after_cancel(self.editor_loop_after_id)
            except Exception:
                pass
            self.editor_loop_after_id = None

            if reset_position:
                self.position = self.start_time

            visual_start = now_perf()
            self.set_editor_play_visual(False)
            perf_log("editor.visual_icon_applied", start=visual_start, playing=False)
            self.draw_editor_bar()

        except Exception as e:
            log_exception("[EDITOR] Error parando audio del editor", e)

    def external_stop(self):
        """
        Lo llama el reproductor inferior justo antes de volver a sonar.

        v35.10:
        - Si el editor ya está parado y no tiene foco real de audio, no hacemos nada.
        - Evitamos redibujar/cambiar iconos en cada seek del reproductor.
        - Solo paramos/actualizamos visual cuando el editor estaba realmente activo.
        """
        try:
            audio_focus_active = bool(self.has_audio_focus)
            try:
                audio_focus_active = audio_focus_active or bool(self.audio_focus.has_focus)
            except Exception:
                pass

            # Camino rápido: editor ya parado y sin foco.
            if not self.is_playing and not self.is_paused and not audio_focus_active:
                return

            if self.is_playing:
                self.update_current_position()

            self.stop_editor_audio(reset_position=False, release_focus=True)

            self.is_playing = False
            self.is_paused = False
            self.has_audio_focus = False

            try:
                self.audio_focus.has_focus = False
                self.audio_focus.loaded_preview_file = None
            except Exception:
                pass

            perf_log("editor.external_stop", position=self.position)

        except Exception as e:
            log_exception("[EDITOR] Error en external_stop", e)

    def update_current_position(self):
        if self.is_playing:
            self.position = self.audio_focus.current_position(self.end_time)

    def update_editor_loop(self):
        self.editor_loop_after_id = None
        if not self.is_loaded or not self.is_playing:
            return

        old_view_start = self.view_start
        old_view_duration = self.view_duration

        self.update_current_position()
        if self.follow_playback:
            self.ensure_time_visible(self.position)
        viewport_changed = (
            abs(old_view_start - self.view_start) > 0.001
            or abs(old_view_duration - self.view_duration) > 0.001
        )
        if viewport_changed and not self._viewport_redraw_after_id:
            self.draw_editor_bar()
        elif hasattr(self, "canvas_layers"):
            self.canvas_layers.update_playhead_overlay()
        else:
            self.draw_editor_bar()

        if self.position >= self.end_time:
            self.is_playing = False
            self.is_paused = False
            self.position = self.start_time

            if self.has_audio_focus:
                self.audio_focus.stop(release_focus=True)

            self.has_audio_focus = False
            try:
                if self.audio_session:
                    self.audio_session.release("editor", reason="editor_end")
            except Exception:
                pass

            visual_start = now_perf()
            self.set_editor_play_visual(False)
            perf_log("editor.visual_icon_applied", start=visual_start, playing=False)
            self.draw_editor_bar()
            return

        self.editor_loop_after_id = self.after(33, self.update_editor_loop)

    def skip_seconds(self, seconds: float):
        skip_start = now_perf()
        if not self.is_loaded:
            perf_log("editor.skip_ignored_not_loaded")
            return

        self.update_current_position()

        new_position = max(self.start_time, min(self.position + seconds, self.end_time))
        self.position = new_position

        if self.is_playing:
            self.play_from_position(new_position)
        else:
            self.ensure_time_visible(new_position)
            self.draw_editor_bar()

        perf_log(
            "editor.skip_done",
            start=skip_start,
            delta=seconds,
            new_position=new_position,
            playing=self.is_playing,
        )

    def mark_start_here(self):
        if not self.is_loaded:
            return

        self.update_current_position()
        self.start_time = max(0.0, min(self.position, self.end_time - 0.25))
        self.schedule_refresh_track_selector()
        self.update_selection_label()
        self.draw_editor_bar()
        perf_log("editor.mark_start", position=self.position, start_time=self.start_time)

    def mark_end_here(self):
        if not self.is_loaded:
            return

        self.update_current_position()
        self.end_time = min(self.duration, max(self.position, self.start_time + 0.25))
        self.schedule_refresh_track_selector()
        self.update_selection_label()
        self.draw_editor_bar()
        perf_log("editor.mark_end", position=self.position, end_time=self.end_time)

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
            title=t("editor.save_dialog_title"),
            initialdir=self.get_effective_export_folder()
        )

        if folder:
            self.set_export_folder(folder)
            self.status_label.configure(text=t("editor.destination_changed", folder=folder))

    def set_export_folder(self, folder: str | None):
        self.export_folder = folder if folder and os.path.isdir(folder) else None
        self._last_selector_signature = None
        self.update_export_folder_label()
        self.schedule_refresh_track_selector()

    def get_selected_editor_track(self) -> str | None:
        selected = self.track_selector_var.get()
        path = getattr(self, "selector_name_to_path", {}).get(selected)
        if path and os.path.exists(path):
            return path
        return None

    def reset_export_folder(self):
        self.export_folder = None
        self._last_selector_signature = None
        self.update_export_folder_label()
        self.refresh_track_selector()
        workspace_track = self.get_selected_editor_track() or self.get_current_file()
        if workspace_track and os.path.exists(workspace_track):
            self.status_label.configure(text=t("editor.returning_main_folder"))
            self.stop_editor_audio(reset_position=False)
            self.load_file(workspace_track, stop_main=False, force_reload=True)
        else:
            self.status_label.configure(text=t("editor.export_destination_current"))

    def update_export_folder_label(self):
        folder = self.get_effective_export_folder()

        try:
            if self.export_folder:
                text = t("editor.destination_custom", folder=folder)
            else:
                text = t("editor.destination_default", folder=folder)
            max_len = 105

            if len(text) > max_len:
                text = text[:45] + " ... " + text[-55:]

            self.export_folder_label.configure(text=text)
            if self.export_folder:
                if not self.reset_export_folder_button.winfo_ismapped():
                    self.reset_export_folder_button.pack(anchor="e", pady=(8, 0))
            else:
                if self.reset_export_folder_button.winfo_ismapped():
                    self.reset_export_folder_button.pack_forget()
        except Exception:
            pass

    # ------------------------------------------------------------
    # Export
    # ------------------------------------------------------------

    def export_selection(self):
        if not self.is_loaded or not self.original_file:
            return

        if self.end_time - self.start_time < 0.5:
            self.status_label.configure(text=t("editor.too_short"))
            return

        self.stop_editor_audio(reset_position=False)
        self.export_button.configure(state="disabled", text=t("editor.exporting"))
        self.status_label.configure(
            text=t("editor.exporting_ffmpeg", format=self.export_format_var.get())
        )

        thread = threading.Thread(target=self._export_thread, daemon=True)
        thread.start()

    def _export_thread(self):
        try:
            input_path = self.original_file
            folder = self.get_effective_export_folder()
            selected_format = internal_export_format(self.export_format_var.get())
            transform_settings = build_transform_settings(
                self.source_bpm_var.get(),
                self.target_bpm_var.get(),
                self.key_shift_var.get(),
            )

            output_path, ffmpeg_audio_args = build_cut_output_path(
                input_path=input_path,
                folder=folder,
                start_time=self.start_time,
                end_time=self.end_time,
                selected_format=selected_format,
            )
            output_path = service_get_unique_path(add_suffix_to_path(output_path, transform_settings.filename_suffix()))
            audio_filter = build_audio_filter(transform_settings, get_ffmpeg_executable())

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
            ]
            if audio_filter:
                command.extend(["-af", audio_filter])
            command.extend([*ffmpeg_audio_args, output_path])

            log_to_file(f"[EDITOR] exporting cut output={output_path} filter={audio_filter or 'none'}")
            result = run_subprocess_hidden(command)
            log_to_file(f"[EDITOR] export result returncode={result.returncode} exists={os.path.exists(output_path)} output={output_path}")

            if result.returncode != 0 or not os.path.exists(output_path):
                error_text = (result.stderr or result.stdout or "").strip()
                self.after(0, lambda m=error_text: self.export_failed(m or t("editor.export_failed_generic")))
                return

            self.after(0, lambda: self.export_finished(output_path))

        except Exception as e:
            msg = str(e)
            log_exception("[EDITOR] Error exportando recorte", e)
            self.after(0, lambda m=msg: self.export_failed(m))

    def export_finished(self, output_path: str):
        self.export_button.configure(state="normal", text=t("editor.export_button"))
        self.status_label.configure(text=t("editor.exported", name=os.path.basename(output_path)))
        self.log(f"Recorte exportado: {output_path}")
        self.on_export(output_path)

    def export_failed(self, message: str):
        self.export_button.configure(state="normal", text=t("editor.export_button"))
        self.status_label.configure(text=t("editor.export_error", message=message))
        self.log(f"Error exportando recorte: {message}")

    @staticmethod
    def get_export_settings(selected_format: str):
        return service_get_export_settings(selected_format)

    @staticmethod
    def get_unique_path(path: str) -> str:
        return service_get_unique_path(path)

    def update_selection_label(self):
        selected_duration = max(0, self.end_time - self.start_time)

        self.selection_label.configure(
            text=t(
                "editor.selection",
                start=format_time(self.start_time),
                end=format_time(self.end_time),
                duration=format_time(selected_duration),
            )
        )
