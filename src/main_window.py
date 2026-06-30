from pathlib import Path
import os
import threading
import subprocess
import sys
import pygame

import customtkinter as ctk
from PIL import Image, ImageTk
from tkinter import filedialog, messagebox

from .config import (
    APP_NAME,
    APP_VERSION,
    APP_SHORT_NAME,
    APP_BASE_PATH,
    PLATFORMS,
    YOUTUBE_FORMATS,
    SOUNDCLOUD_FORMATS,
)
from .downloader import DownloaderEngine
from .player import IntegratedPlayer
from .analyzer import AudioAnalyzer
from .errors import get_friendly_error
from .utils import ensure_dir, open_folder, format_time
from .settings import get_last_output_folder, set_last_output_folder
from .theme import COLORS, FONTS
from .components.collapsible_log import CollapsibleLog
from .components.about_panel import AboutPanel
from .components.icon_loader import IconStore
from .components.section_card import SectionCard
from .components.circular_progress import CircularProgress, TinySpinner
from .components.hero_header import HeroHeader
from .components.track_editor import TrackEditor
from .components.icon_button import IconButton
from .components.stem_separator_panel import StemSeparatorPanel
from .app_logger import get_log_file, log_to_file, log_exception
from .perf_logger import now_perf, perf_log
from .app_cache import get_cached_analysis, set_cached_analysis, delete_cached_analysis, get_cache_size_bytes, format_cache_size, ensure_analysis_wav, get_cache_root_for_manager
from .config import BUNDLED_FFMPEG_EXE, BUNDLED_FFPROBE_EXE, get_ffmpeg_executable
from .tool_manager import build_default_tool_registry
from .audio_session import AudioSessionManager
from .task_manager import TaskManager
from .cache_manager import CacheManager, CachePolicy, build_cache_paths
from .stem_separator import StemService


class DownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title(f"{APP_NAME} ({APP_SHORT_NAME}) v{APP_VERSION}")
        self.geometry("1040x940")
        self.minsize(960, 800)
        self.resizable(True, True)
        self.configure(fg_color=COLORS["bg"])
        self._window_icon_photo = None
        self._apply_brand_icon()

        self.output_folder = get_last_output_folder()
        ensure_dir(self.output_folder)

        self.downloader = DownloaderEngine()
        self.analyzer = AudioAnalyzer()
        self.icons = IconStore()
        self.tool_registry = build_default_tool_registry()
        self.audio_session = AudioSessionManager()
        self.task_manager = TaskManager(max_workers=1)
        self.cache_manager = CacheManager(build_cache_paths(get_cache_root_for_manager()), CachePolicy())
        self.cache_manager.ensure_structure()
        self.cache_manager.startup_maintenance()
        self.stem_service = StemService(self.task_manager)

        self.last_downloaded_file = None
        self.current_player_file = None
        self.analysis_job_id = 0
        self.analysis_timeout_after_id = None
        self.analysis_running = False
        self.analysis_pending_file = None
        self.analysis_debounce_after_id = None
        self.analysis_pending_queue_file = None
        self.batch_analysis_running = False
        self.batch_analysis_stop_requested = False
        self._last_download_progress_ui = 0.0
        self._last_download_progress_value = -1.0
        self._download_stage = "idle"
        self._download_display_name = ""
        self._download_selected_format = ""
        self._last_session_download_name = ""

        self._build_ui()
        self.after(80, self._maximize_window)

        self.log("App iniciada correctamente.")
        self.log(f"Archivo de diagnÃ³stico: {get_log_file()}")
        self.log(f"FFmpeg usado: {get_ffmpeg_executable()}")
        self.log(f"FFmpeg interno existe: {BUNDLED_FFMPEG_EXE} -> {__import__('os').path.exists(BUNDLED_FFMPEG_EXE)}")
        self.log(f"FFprobe interno existe: {BUNDLED_FFPROBE_EXE} -> {__import__('os').path.exists(BUNDLED_FFPROBE_EXE)}")
        try:
            self.log(self.cache_manager.summary_line())
        except Exception:
            self.log(f"CachÃ© actual: {format_cache_size(get_cache_size_bytes())}")
        self.log(f"Herramientas registradas: {', '.join(self.tool_registry.ids(include_disabled=True))}")
        self.log("Audio Session Manager activo.")
        self.log("Task Manager activo. Workers: 1")
        self.log("Cache Manager activo.")
        self.log("Separador de stems activo. Backends: Demucs y MDXNet.")
        self.log("Todas las descargas irÃ¡n a la carpeta seleccionada por el usuario.")
        self.log("El anÃ¡lisis musical usa cachÃ© y worker interno ligero.")
        self.log(f"Carpeta actual: {self.output_folder}")

    def _maximize_window(self):
        try:
            self.state("zoomed")
            return
        except Exception:
            pass

        try:
            width = self.winfo_screenwidth()
            height = self.winfo_screenheight()
            self.geometry(f"{width}x{height}+0+0")
        except Exception:
            pass

    def _apply_brand_icon(self):
        try:
            icon_path = Path(APP_BASE_PATH) / "assets" / "branding" / "fsdle_logo_mark.png"
            if not icon_path.exists():
                return
            img = Image.open(icon_path).convert("RGBA")
            img = img.resize((64, 64))
            self._window_icon_photo = ImageTk.PhotoImage(img)
            self.iconphoto(True, self._window_icon_photo)
        except Exception:
            # No bloquea la app si falla el icono de ventana.
            pass

    def _build_ui(self):
        # Reproductor fijo abajo, fuera del scroll principal.
        self.bottom_player_container = ctk.CTkFrame(
            self,
            fg_color=COLORS["bg"],
            corner_radius=0
        )
        self.bottom_player_container.pack(
            side="bottom",
            fill="x",
            padx=14,
            pady=(0, 12)
        )

        self.main_frame = ctk.CTkScrollableFrame(
            self,
            width=980,
            height=760,
            fg_color="transparent"
        )
        self.main_frame.pack(
            side="top",
            fill="both",
            expand=True,
            padx=18,
            pady=(18, 8)
        )

        self.hero = HeroHeader(self.main_frame)
        self.hero.pack(fill="x", padx=8, pady=(0, 12))

        self.about_panel = AboutPanel(self.main_frame)
        self.about_panel.pack(fill="x", padx=8, pady=(0, 12))

        # Registro justo debajo de "Acerca de la app".
        self._build_log_card()

        self._build_download_card()
        self._build_analysis_card()
        self._build_stem_separator_card()
        self._build_editor_card()

        # Reproductor fijo inferior.
        self._build_player_card()

    def _button_style(self, kind="normal"):
        if kind == "accent":
            return {
                "fg_color": COLORS["accent"],
                "hover_color": COLORS["accent_hover"],
                "text_color": COLORS["bg"],
                "corner_radius": 16,
            }

        return {
            "fg_color": COLORS["card_2"],
            "hover_color": COLORS["card_hover"],
            "text_color": COLORS["text"],
            "corner_radius": 16,
        }

    def _build_download_card(self):
        self.download_card = SectionCard(
            self.main_frame,
            title="Nueva descarga",
            icon="icon:download",
            subtitle="Pega un enlace, elige formato y descarga en tu carpeta actual.",
            start_expanded=True
        )
        self.download_card.pack(fill="x", padx=8, pady=(0, 12))

        # Espacio de trabajo visible tambiÃ©n cuando "Nueva descarga" estÃ¡ minimizado.
        # Lo colocamos centrado en la cabecera, dejando el botÃ³n Mostrar/Ocultar a la derecha.
        self.download_header_folder = ctk.CTkFrame(self.download_card.header, fg_color="transparent")
        self.download_header_folder.place(relx=0.50, rely=0.50, anchor="center")

        self.header_choose_folder_button = ctk.CTkButton(
            self.download_header_folder,
            text="Espacio de trabajo",
            command=self.choose_folder,
            width=145,
            height=30,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.header_choose_folder_button.pack(side="left", padx=(0, 14))

        self.header_folder_label = ctk.CTkLabel(
            self.download_header_folder,
            text=f"Carpeta: {self.output_folder}",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=420,
            anchor="w",
            justify="left"
        )
        self.header_folder_label.pack(side="left")

        body = self.download_card.body

        self.download_inner = ctk.CTkFrame(body, fg_color="transparent")
        self.download_inner.pack(anchor="w", pady=(0, 4))
        self.download_inner.grid_columnconfigure(0, weight=0)
        self.download_inner.grid_columnconfigure(1, weight=0)
        self.download_inner.grid_columnconfigure(2, weight=1)

        # Left block (fixed width to avoid stretching too much)
        self.controls_panel = ctk.CTkFrame(self.download_inner, fg_color="transparent", width=760)
        self.controls_panel.grid(row=0, column=0, sticky="nw", padx=(0, 18))
        self.controls_panel.grid_propagate(False)

        # Right block: cÃ­rculo alineado con la base del recuadro URL.
        self.download_side = ctk.CTkFrame(
            self.download_inner,
            fg_color="transparent",
            width=186,
            height=220
        )
        self.download_side.grid(row=0, column=1, sticky="n", padx=(12, 0))
        self.download_side.grid_propagate(False)

        self.circle_panel = ctk.CTkFrame(
            self.download_side,
            fg_color=COLORS["card"],
            corner_radius=20,
            border_width=1,
            border_color=COLORS["border"],
            width=166,
            height=178,
        )
        self.circle_panel.pack(anchor="center", pady=(40, 0))
        self.circle_panel.pack_propagate(False)

        self.download_circle = CircularProgress(
            self.circle_panel,
            size=134,
            stroke=9,
            title="Descarga",
            command=self.start_download,
        )
        self.download_circle.pack(expand=True)
        self.download_button = self.download_circle

        self.download_status_panel = ctk.CTkFrame(
            self.download_inner,
            fg_color=COLORS["input"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
            width=620,
            height=122,
        )
        self.download_status_panel.grid(row=0, column=2, sticky="nw", padx=(16, 0), pady=(96, 0))
        self.download_status_panel.grid_propagate(False)
        self.download_status_panel.pack_propagate(False)

        self.download_status_title = ctk.CTkLabel(
            self.download_status_panel,
            text="Estado de descarga",
            font=FONTS["label"],
            text_color=COLORS["text"],
        )
        self.download_status_title.pack(anchor="w", padx=14, pady=(10, 3))

        self.download_status_line_1 = ctk.CTkLabel(
            self.download_status_panel,
            text="Listo para descargar.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=580,
            anchor="w",
            justify="left",
            wraplength=580,
        )
        self.download_status_line_1.pack(anchor="w", fill="x", padx=14)

        self.download_status_line_2 = ctk.CTkLabel(
            self.download_status_panel,
            text="",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=580,
            anchor="w",
            justify="left",
            wraplength=580,
        )
        self.download_status_line_2.pack(anchor="w", fill="x", padx=14, pady=(4, 0))

        self.platform_format_row = ctk.CTkFrame(self.controls_panel, fg_color="transparent")
        self.platform_format_row.pack(anchor="w", pady=(0, 10))

        self.platform_box = ctk.CTkFrame(
            self.platform_format_row,
            fg_color=COLORS["input"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
            width=150,
            height=86,
        )
        self.platform_box.pack(side="left", padx=(0, 10))
        self.platform_box.pack_propagate(False)

        self.platform_label = ctk.CTkLabel(
            self.platform_box, text="Plataforma", font=FONTS["label"], text_color=COLORS["text"]
        )
        self.platform_label.pack(anchor="w", padx=14, pady=(10, 4))

        self.platform_var = ctk.StringVar(value="YouTube")
        self.platform_menu = ctk.CTkOptionMenu(
            self.platform_box,
            values=PLATFORMS,
            variable=self.platform_var,
            command=self.on_platform_change,
            width=110,
            height=34,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
            corner_radius=14,
        )
        self.platform_menu.pack(padx=14, pady=(0, 12), anchor="w")

        self.format_box = ctk.CTkFrame(
            self.platform_format_row,
            fg_color=COLORS["input"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
            width=190,
            height=86,
        )
        self.format_box.pack(side="left")
        self.format_box.pack_propagate(False)

        self.format_label = ctk.CTkLabel(
            self.format_box, text="Formato", font=FONTS["label"], text_color=COLORS["text"]
        )
        self.format_label.pack(anchor="w", padx=14, pady=(10, 4))

        self.format_var = ctk.StringVar(value="Mejor audio original")
        self.format_menu = ctk.CTkOptionMenu(
            self.format_box,
            values=YOUTUBE_FORMATS,
            variable=self.format_var,
            width=150,
            height=34,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
            corner_radius=14,
        )
        self.format_menu.pack(padx=14, pady=(0, 12), anchor="w")

        self.url_box = ctk.CTkFrame(
            self.controls_panel,
            fg_color=COLORS["input"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
            width=760,
            height=122
        )
        self.url_box.pack(anchor="w", pady=(0, 15))
        self.url_box.pack_propagate(False)

        self.url_label = ctk.CTkLabel(
            self.url_box,
            text="URL",
            font=FONTS["label"],
            text_color=COLORS["text"],
        )
        self.url_label.pack(anchor="w", padx=14, pady=(10, 4))

        self.url_entry = ctk.CTkEntry(
            self.url_box,
            width=710,
            height=40,
            placeholder_text="Pega aquÃ­ la URL de YouTube",
            fg_color=COLORS["card"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            placeholder_text_color=COLORS["muted_2"],
            corner_radius=14,
        )
        self.url_entry.pack(anchor="w", padx=14, pady=(0, 8))

        self.clipboard_row = ctk.CTkFrame(self.url_box, fg_color="transparent")
        self.clipboard_row.pack(fill="x", padx=14, pady=(0, 12))

        self.clipboard_button = IconButton(
            self.clipboard_row,
            text=" ",
            image=self.icons.get("clipboard", size=(24, 24), variant="cyan"),
            compound="center",
            anchor="center",
            command=self.paste_from_clipboard,
            width=74,
            height=44,
            font=("Segoe UI Emoji", 12),
            **self._button_style("normal")
        )
        self.clipboard_button.pack(side="right")

        self.actions_row = ctk.CTkFrame(self.controls_panel, fg_color="transparent")
        self.actions_row.pack(anchor="w", pady=(2, 0))

        self.folder_button = ctk.CTkButton(
            self.actions_row,
            text="Elegir carpeta",
            image=self.icons.get("folder", size=(18, 18), variant="cyan"),
            compound="left",
            command=self.choose_folder,
            width=170,
            height=40,
            font=FONTS["button"],
            **self._button_style("normal")
        )
        self.folder_button.pack(side="left", padx=(0, 8))

        self.open_folder_button = ctk.CTkButton(
            self.actions_row,
            text="Abrir",
            image=self.icons.get("open_folder", size=(18, 18), variant="cyan"),
            compound="left",
            command=self.open_output_folder,
            width=126,
            height=40,
            font=FONTS["button"],
            **self._button_style("normal")
        )
        self.open_folder_button.pack(side="left")

        self.folder_label = ctk.CTkLabel(
            self.controls_panel,
            text=f"Carpeta: {self.output_folder}",
            wraplength=720,
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.folder_label.pack(anchor="w", pady=(10, 0))

    def _build_analysis_card(self):
        self.analysis_frame = SectionCard(
            self.main_frame,
            title="AnÃ¡lisis musical",
            icon="icon:analysis",
            subtitle="AutomÃ¡tico: analiza canciones nuevas y guarda BPM/tonalidad en cachÃ©.",
            start_expanded=False
        )
        self.analysis_frame.pack(fill="x", padx=8, pady=(0, 12))
        body = self.analysis_frame.body

        self.analysis_header_row = ctk.CTkFrame(body, fg_color="transparent")
        self.analysis_header_row.pack(fill="x", pady=(0, 7))

        self.analysis_result_label = ctk.CTkLabel(
            self.analysis_header_row,
            text="BPM: â€”   |   Tonalidad: Sin analizar   |   Camelot: â€”",
            font=("Arial", 18, "bold"),
            text_color=COLORS["text"],
        )
        self.analysis_result_label.pack(side="left", padx=(0, 12))

        self.analysis_spinner = TinySpinner(self.analysis_header_row, size=28, stroke=4)

        # v33.8: el anÃ¡lisis vuelve a ser automÃ¡tico, pero con cachÃ© y cola segura.
        # Mantenemos el botÃ³n creado internamente sin mostrarlo para no romper callbacks antiguos.
        self.analysis_button = ctk.CTkButton(
            self.analysis_header_row,
            text="Analizar",
            command=self.analyze_current_track_manual,
            width=110,
            height=34,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            corner_radius=14,
            font=FONTS["button"],
        )

        self.reanalyze_library_button = ctk.CTkButton(
            self.analysis_header_row,
            text="Reanalizar lista",
            command=self.reanalyze_library_once,
            width=140,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.reanalyze_library_button.pack(side="right")

        self.analysis_note_label = ctk.CTkLabel(
            body,
            text="AutomÃ¡tico: analiza en segundo plano con audio ligero y guarda cachÃ©.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.analysis_note_label.pack(anchor="w")

    def _build_stem_separator_card(self):
        self.stem_separator_card = SectionCard(
            self.main_frame,
            title="Separador de stems",
            icon="icon:analysis",
            subtitle="Experimental: elige una canciÃ³n fija y prepara separaciÃ³n vocal/instrumental o 4 stems.",
            start_expanded=False,
            on_expand=lambda: self.stem_separator_panel.activate_panel() if hasattr(self, "stem_separator_panel") else None,
        )
        self.stem_separator_card.pack(fill="x", padx=8, pady=(0, 12))

        self.stem_separator_panel = StemSeparatorPanel(
            self.stem_separator_card.body,
            stem_service=self.stem_service,
            get_current_file=self.get_current_track_for_editor,
            get_output_folder=lambda: self.output_folder,
            get_library_files=lambda: list(self.player.library_files) if hasattr(self, "player") else [],
            log_callback=self.log,
            on_mixer_play_start=self.stop_audio_for_stems,
            on_send_stem_to_editor=self.send_stem_to_editor,
            audio_session=self.audio_session,
        )
        self.stem_separator_panel.pack(fill="x")

    def _build_editor_card(self):
        self.track_editor = TrackEditor(
            self.main_frame,
            get_current_file=self.get_current_track_for_editor,
            stop_main_player=self.stop_player_for_editor,
            restore_main_player=self.restore_player_after_editor,
            audio_session=self.audio_session,
            log_callback=self.log,
            on_export=self.on_editor_export,
            get_default_export_folder=lambda: self.output_folder,
            get_library_files=lambda: list(self.player.library_files) if hasattr(self, 'player') else [],
            on_track_loaded_for_analysis=self.on_editor_track_loaded_for_analysis,
        )
        self.track_editor.pack(fill="x", padx=8, pady=(0, 12))

    def get_current_track_for_editor(self):
        if self.current_player_file:
            return self.current_player_file

        if hasattr(self, "player") and self.player.original_file:
            return self.player.original_file

        return None

    def stop_stem_mixer_if_other_audio_starts(self):
        try:
            if hasattr(self, "stem_separator_panel"):
                self.stem_separator_panel.external_stop()
        except Exception as e:
            log_exception("[APP] Error parando mixer de stems", e)

    def stop_audio_for_stems(self):
        # Lo llama el mixer de stems justo antes de reproducir.
        # Paramos player y editor, pero no llamamos a stop_stem_mixer_if_other_audio_starts
        # para no auto-parar el mixer que estÃ¡ arrancando.
        try:
            self.stop_player_for_editor(stop_stems=False)
        except TypeError:
            self.stop_player_for_editor()
        try:
            if hasattr(self, "track_editor"):
                self.track_editor.external_stop()
        except Exception as e:
            log_exception("[APP] Error parando editor antes de reproducir stems", e)

    def stop_player_for_editor(self, stop_stems: bool = True):
        """
        Lo llama el editor SOLO cuando se le da Play al recorte.

        Importante:
        NO usamos player.pause_audio(), porque eso deja el reproductor inferior
        en is_paused=True. Si despuÃ©s el usuario pulsa Play abajo, intentarÃ­a
        hacer pygame.unpause() sobre el audio del editor y se buguea.

        Lo correcto aquÃ­ es:
        - guardar la posiciÃ³n actual del reproductor inferior,
        - parar pygame,
        - dejar el reproductor inferior en estado listo/play,
        - NO reiniciar la posiciÃ³n visual.
        """
        if stop_stems:
            self.stop_stem_mixer_if_other_audio_starts()

        if not hasattr(self, "player"):
            return

        try:
            if self.player.is_playing:
                self.player.update_current_position()

            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

            self.player.is_playing = False
            self.player.is_paused = False
            self.player.has_audio_focus = False

            # Importante:
            # El reproductor inferior usa IconButton. No podemos hacer configure(text="â–¶")
            # porque dejarÃ­a la imagen anterior pegada y podrÃ­a superponer play/pause.
            # Usamos su mÃ©todo visual oficial.
            try:
                self.player.set_play_pause_visual(False)
            except Exception:
                pass

            # Mantiene el punto donde iba la canciÃ³n, no la reinicia.
            progress = (
                self.player.position / self.player.duration
                if self.player.duration > 0
                else 0
            )
            self.player.draw_seek_bar_with_hover(progress)
            self.player.current_time_label.configure(text=format_time(self.player.position))

        except Exception:
            pass

    def restore_player_after_editor(self):
        """
        Ya no recargamos ni reiniciamos nada al cerrar el editor.
        Si el usuario da Play al reproductor inferior despuÃ©s de usar el editor,
        el propio reproductor recarga su preview antes de sonar.
        """
        return

    def stop_editor_if_player_starts(self):
        self.stop_stem_mixer_if_other_audio_starts()
        """
        Lo llama el reproductor inferior justo antes de sonar.
        Si el editor estaba reproduciendo/pausado, se para y su botÃ³n vuelve a Play.

        v35.10:
        Evita llamar al editor en cada seek del reproductor si el editor estÃ¡
        claramente parado y sin foco de audio.
        """
        try:
            if not hasattr(self, "track_editor"):
                return

            editor = self.track_editor
            audio_focus_active = bool(getattr(editor, "has_audio_focus", False))
            try:
                audio_focus_active = audio_focus_active or bool(getattr(editor.audio_focus, "has_focus", False))
            except Exception:
                pass

            if (
                not getattr(editor, "is_playing", False)
                and not getattr(editor, "is_paused", False)
                and not audio_focus_active
            ):
                return

            editor.external_stop()
        except Exception as e:
            log_exception("[APP] Error parando editor antes de reproducir reproductor", e)

    def on_editor_export(self, output_path: str):
        self.log(f"Archivo aÃ±adido a la biblioteca: {output_path}")

        if hasattr(self, "player"):
            self.player.set_library_folder(self.output_folder, auto_load_latest=False)

    def send_stem_to_editor(self, stem_path: str, stem_name: str | None = None):
        if not stem_path or not os.path.exists(stem_path):
            self.log("No se pudo enviar el stem al editor: archivo no disponible.")
            return

        try:
            if hasattr(self, "stem_separator_panel"):
                results_panel = getattr(self.stem_separator_panel, "results_panel", None)
                if results_panel:
                    results_panel.pause()
        except Exception as e:
            log_exception("[APP] Error pausando mixer antes de abrir stem en editor", e)

        try:
            if hasattr(self, "player"):
                self.player.pause_audio()
        except Exception:
            pass

        if not hasattr(self, "track_editor"):
            return

        export_folder = os.path.dirname(stem_path)
        self.track_editor.open_file_from_stem(stem_path, export_folder=export_folder)
        label = stem_name or os.path.basename(stem_path)
        self.log(f"Stem enviado al editor: {label} -> {stem_path}")

    def _build_player_card(self):
        self.player = IntegratedPlayer(
            self.bottom_player_container,
            log_callback=self.log,
            on_track_changed=self.on_player_track_changed,
            on_play_start=self.stop_editor_if_player_starts,
            audio_session=self.audio_session
        )
        self.player.pack(fill="x")
        self.player.set_library_folder(self.output_folder, auto_load_latest=True)

    def _build_log_card(self):
        self.log_panel = CollapsibleLog(self.main_frame)
        self.log_panel.pack(fill="x", padx=8, pady=(0, 14))

    # ------------------------------------------------------------
    # UI EVENTS
    # ------------------------------------------------------------

    def on_platform_change(self, selected_platform: str):
        self.url_entry.delete(0, "end")

        if selected_platform == "YouTube":
            self.url_entry.configure(placeholder_text="Pega aquÃ­ la URL de YouTube")
            self.format_menu.configure(values=YOUTUBE_FORMATS)
            if self.format_var.get() not in YOUTUBE_FORMATS:
                self.format_var.set("Mejor audio original")
            self.log("Plataforma seleccionada: YouTube.")
        elif selected_platform == "SoundCloud":
            self.url_entry.configure(placeholder_text="Pega aquÃ­ la URL de SoundCloud")
            self.format_menu.configure(values=SOUNDCLOUD_FORMATS)
            if self.format_var.get() == "MP4":
                self.format_var.set("Mejor audio original")
            self.log("Plataforma seleccionada: SoundCloud.")

    def choose_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_folder = folder
            set_last_output_folder(self.output_folder)
            self.update_work_folder_labels()
            self.player.set_library_folder(self.output_folder, auto_load_latest=True)

            if hasattr(self, "track_editor"):
                self.track_editor.update_export_folder_label()

            self.log(f"Carpeta cambiada a: {self.output_folder}")

    def update_work_folder_labels(self):
        self.folder_label.configure(text=f"Carpeta: {self.output_folder}")

        if hasattr(self, "header_folder_label"):
            text = f"Carpeta: {self.output_folder}"

            if len(text) > 92:
                text = text[:40] + " ... " + text[-48:]

            self.header_folder_label.configure(text=text)

    def open_output_folder(self):
        try:
            open_folder(self.output_folder)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la carpeta:\n\n{e}")

    def paste_from_clipboard(self):
        try:
            clipboard_text = self.clipboard_get().strip()
            if not clipboard_text:
                messagebox.showwarning("Portapapeles vacÃ­o", "No hay texto en el portapapeles.")
                return
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, clipboard_text)
            self.log("URL pegada desde el portapapeles.")
        except Exception:
            messagebox.showwarning("Portapapeles vacÃ­o", "No se pudo leer texto del portapapeles.")

    # ------------------------------------------------------------
    # THREAD-SAFE UI HELPERS
    # ------------------------------------------------------------

    def log(self, text: str):
        self.after(0, self._log_safe, text)

    def _log_safe(self, text: str):
        self.log_panel.write(text)

    def show_info(self, title: str, text: str, on_close=None):
        def show():
            messagebox.showinfo(title, text)
            if callable(on_close):
                on_close()

        self.after(0, show)

    def show_error(self, title: str, text: str):
        self.after(0, lambda: messagebox.showerror(title, text))

    def set_download_button_state(self, enabled: bool):
        def update():
            if enabled:
                self.download_button.configure(state="normal", text="Descargar")
            else:
                self.download_button.configure(state="disabled", text="Descargando...")
        self.after(0, update)

    def set_progress(self, value: float):
        self.after(0, lambda: self.download_circle.set(value, f"{int(value * 100)}%"))

    def reset_progress(self):
        self.after(0, lambda: self.download_circle.reset())
        self.set_download_status("idle")

    def _short_download_name(self, file_path: str | None, fallback: str = "archivo") -> str:
        if not file_path:
            return fallback
        name = os.path.basename(str(file_path))
        if name.endswith(".part"):
            name = name[:-5]
        if len(name) > 58:
            return name[:27] + "..." + name[-27:]
        return name

    def set_download_status(self, stage: str, name: str | None = None, selected_format: str | None = None):
        if name:
            self._download_display_name = self._short_download_name(name)
        if selected_format:
            self._download_selected_format = selected_format
        self._download_stage = stage

        def update():
            current_name = self._download_display_name or "archivo"
            fmt = self._download_selected_format or self.format_var.get()

            if stage == "idle":
                self.download_status_line_1.configure(text="Listo para descargar.", text_color=COLORS["muted"])
                last_text = (
                    f"Ãšltima descarga: {self._last_session_download_name}"
                    if self._last_session_download_name
                    else "Ãšltima descarga: todavÃ­a no hay descargas en esta sesiÃ³n."
                )
                self.download_status_line_2.configure(text=last_text, text_color=COLORS["muted"])
            elif stage == "downloading":
                self.download_status_line_1.configure(text=f"Descargando: {current_name}", text_color=COLORS["text"])
                self.download_status_line_2.configure(text="Esperando procesamiento final...", text_color=COLORS["muted"])
            elif stage == "downloaded":
                self.download_status_line_1.configure(text=f"Descargado: {current_name}  OK", text_color=COLORS["success"])
                self.download_status_line_2.configure(text=f"Convirtiendo a: {fmt}", text_color=COLORS["text"])
            elif stage == "loading_player":
                self.download_status_line_1.configure(text=f"Descargado: {current_name}  OK", text_color=COLORS["success"])
                self.download_status_line_2.configure(text="Cargando en reproductor...", text_color=COLORS["text"])
            elif stage == "finished":
                self.download_status_line_1.configure(text=f"Descargado: {current_name}  OK", text_color=COLORS["success"])
                self.download_status_line_2.configure(text=f"Listo en formato: {fmt}", text_color=COLORS["success"])
            elif stage == "error":
                self.download_status_line_1.configure(text=f"Error descargando: {current_name}", text_color=COLORS["danger"])
                self.download_status_line_2.configure(text="", text_color=COLORS["muted"])

        self.after(0, update)

    def set_analysis_result(self, bpm="â€”", key="â€”", camelot="â€”"):
        def update():
            self.analysis_result_label.configure(
                text=f"BPM: {bpm}   |   Tonalidad: {key}   |   Camelot: {camelot}"
            )
        self.after(0, update)

    # ------------------------------------------------------------
    # DOWNLOAD
    # ------------------------------------------------------------

    def start_download(self):
        platform = self.platform_var.get()
        selected_format = self.format_var.get()
        url = self.url_entry.get().strip()

        if not url:
            messagebox.showwarning("Falta URL", f"Pega una URL de {platform} antes de descargar.")
            return

        if not self.downloader.validate_url(platform, url):
            messagebox.showwarning(
                "URL no vÃ¡lida",
                f"Has elegido {platform}, pero la URL no parece ser de {platform}."
            )
            return

        if platform == "SoundCloud" and selected_format == "MP4":
            messagebox.showwarning(
                "Formato no vÃ¡lido",
                "SoundCloud es una plataforma de audio. Elige un formato de audio."
            )
            return

        self.set_download_button_state(False)
        self.reset_progress()
        self._download_display_name = ""
        self._download_selected_format = selected_format
        self.set_download_status("downloading", name="archivo", selected_format=selected_format)
        self._last_download_progress_ui = 0.0
        self._last_download_progress_value = -1.0

        self.log("-" * 70)
        self.log("Iniciando descarga...")
        self.log(f"Plataforma: {platform}")
        self.log(f"URL: {url}")
        self.log(f"Formato elegido: {selected_format}")

        thread = threading.Thread(
            target=self.download_thread,
            args=(platform, url, selected_format),
            daemon=True
        )
        thread.start()

    def download_thread(self, platform: str, url: str, selected_format: str):
        waiting_for_player_ready = False
        try:
            self.log("Descargando con la mejor calidad disponible para ese formato...")
            perf_log("download.thread_started", platform=platform, selected_format=selected_format)

            dl_engine_start = now_perf()
            downloaded_file, output_path = self.downloader.download(
                platform=platform,
                url=url,
                selected_format=selected_format,
                output_folder=self.output_folder,
                progress_hook=self.progress_hook,
            )
            perf_log(
                "download.engine_finished",
                start=dl_engine_start,
                file=os.path.basename(downloaded_file) if downloaded_file else None,
            )

            self.set_progress(1)
            self.last_downloaded_file = downloaded_file

            self.log("DESCARGA COMPLETADA CON Ã‰XITO")
            self.log(f"Guardado en: {output_path}")

            if downloaded_file:
                waiting_for_player_ready = True
                self.after(
                    0,
                    lambda path=downloaded_file, out=output_path, fmt=selected_format: (
                        self._finish_download_in_player(path, out, fmt)
                    ),
                )
            else:
                self.log(
                    "No se pudo detectar con seguridad el archivo final de ESTA descarga. "
                    "No cargo una canciÃ³n anterior para evitar errores."
                )
                self.show_info(
                    "Completado",
                    f"Descarga completada.\n\nGuardado en:\n{output_path}",
                    on_close=self.reset_progress,
                )

        except Exception as e:
            self.set_download_status("error")
            self.handle_download_error(e)

        finally:
            if not waiting_for_player_ready:
                self.set_download_button_state(True)

    def _finish_download_in_player(self, downloaded_file: str, output_path: str, selected_format: str):
        if not downloaded_file:
            return

        try:
            self.log(f"Archivo actual detectado para reproductor/analisis: {downloaded_file}")
            self.set_download_status("loading_player", name=downloaded_file, selected_format=selected_format)
            try:
                self.player.add_file_to_library_fast(downloaded_file)
            except Exception as e:
                log_exception("[APP] Error actualizando biblioteca tras descarga", e)
                self.log("Aviso: no se pudo actualizar la lista, pero intento cargar la pista descargada.")

            autoplay = self.player.is_playing

            def on_ready(file_path: str):
                self._last_session_download_name = self._short_download_name(file_path)
                self.set_download_status("finished", name=file_path, selected_format=selected_format)
                self.set_download_button_state(True)
                self.show_info(
                    "Completado",
                    f"Descarga completada.\n\nGuardado en:\n{output_path}",
                    on_close=self.reset_progress,
                )

            self.player.prepare(downloaded_file, autoplay=autoplay, on_ready=on_ready)
        except Exception as e:
            log_exception("[APP] Error finalizando descarga en reproductor", e)
            self.set_download_status("error", name=downloaded_file)
            self.set_download_button_state(True)
            self.show_error("Error", f"La descarga termino, pero no se pudo cargar en el reproductor:\n\n{e}")

    def progress_hook(self, d: dict):
        status = d.get("status")

        if status == "downloading":
            filename = d.get("filename") or d.get("tmpfilename")
            if filename and self._short_download_name(filename) != self._download_display_name:
                self.set_download_status("downloading", name=filename)
            downloaded = d.get("downloaded_bytes", 0)
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            progress = (downloaded / total) if total else 0.0

            if progress > 0:
                progress = max(0.02, progress)

            now = now_perf()
            progress_delta = abs(progress - self._last_download_progress_value)
            if progress < 0.999 and progress_delta < 0.01 and (now - self._last_download_progress_ui) < 0.12:
                return

            self._last_download_progress_ui = now
            self._last_download_progress_value = progress
            self.set_progress(progress)

        elif status == "finished":
            filename = d.get("filename") or d.get("tmpfilename")
            if filename:
                self.set_download_status("downloaded", name=filename)
            self._last_download_progress_ui = now_perf()
            self._last_download_progress_value = 1.0
            self.set_progress(1)
            self.log("Descarga base completada. Procesando archivo...")

        elif status in {"started", "processing"}:
            info = d.get("info_dict") or {}
            filename = d.get("filename") or info.get("filepath") or info.get("filename") or info.get("_filename")
            self.set_download_status("downloaded", name=filename or self._download_display_name)

    # ------------------------------------------------------------
    # ANALYSIS
    # ------------------------------------------------------------

    def on_player_track_changed(self, file_path: str):
        """
        Punto Ãºnico de entrada del anÃ¡lisis.
        Lo llama el reproductor cuando una canciÃ³n queda realmente preparada.
        """
        self.current_player_file = file_path
        self.prepare_analysis_for_track(file_path)

    def on_editor_track_loaded_for_analysis(self, file_path: str):
        if not file_path or not os.path.exists(file_path):
            return
        self.current_player_file = file_path
        self.prepare_analysis_for_track(file_path)

    def reanalyze_library_once(self):
        if self.batch_analysis_running:
            self.log("Ya hay un reanalisis de lista en marcha.")
            return

        files = []
        try:
            files.extend(list(self.player.library_files) if hasattr(self, "player") else [])
        except Exception:
            pass

        try:
            editor_file = getattr(self.track_editor, "original_file", None) if hasattr(self, "track_editor") else None
            if editor_file:
                files.append(editor_file)
        except Exception:
            pass

        valid_ext = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".webm", ".mp4")
        try:
            if self.output_folder and os.path.isdir(self.output_folder):
                for name in os.listdir(self.output_folder):
                    path = os.path.join(self.output_folder, name)
                    if os.path.isfile(path) and name.lower().endswith(valid_ext):
                        files.append(path)
        except Exception:
            pass

        unique_files = []
        seen = set()
        for path in files:
            try:
                full = os.path.abspath(path)
            except Exception:
                continue
            if full in seen or not os.path.exists(full):
                continue
            seen.add(full)
            unique_files.append(full)

        if not unique_files:
            self.log("No hay canciones en la lista/carpeta para reanalizar.")
            return

        self.batch_analysis_running = True
        self.batch_analysis_stop_requested = False
        self.analysis_spinner.start()
        try:
            self.reanalyze_library_button.configure(state="disabled", text="Reanalizando...")
        except Exception:
            pass
        self.log(f"Reanalisis completo solicitado: {len(unique_files)} pistas.")

        thread = threading.Thread(
            target=self.reanalyze_library_thread,
            args=(unique_files,),
            daemon=True,
        )
        thread.start()

    def reanalyze_library_thread(self, files: list[str]):
        total = len(files)
        for index, file_path in enumerate(files, start=1):
            if self.batch_analysis_stop_requested:
                break
            try:
                delete_cached_analysis(file_path)
                bpm, key_name, camelot = self.analyze_audio_file_safely(file_path)
                set_cached_analysis(file_path, bpm, key_name, camelot)
                self.after(
                    0,
                    lambda p=file_path, b=bpm, k=key_name, c=camelot, i=index, t=total:
                    self._reanalyze_library_progress(p, b, k, c, i, t)
                )
            except Exception as e:
                msg = str(e)
                log_exception(f"[ANALYZER] batch failed file={file_path}", e)
                self.after(
                    0,
                    lambda p=file_path, m=msg, i=index, t=total:
                    self.log(f"Reanalisis {i}/{t} fallido: {os.path.basename(p)} -> {m}")
                )

        self.after(0, self._reanalyze_library_finished)

    def _reanalyze_library_progress(self, file_path: str, bpm, key_name, camelot, index: int, total: int):
        self.log(f"Reanalisis {index}/{total}: {os.path.basename(file_path)} | BPM {bpm} | {key_name} | {camelot}")
        if self.current_player_file and os.path.abspath(self.current_player_file) == os.path.abspath(file_path):
            self.set_analysis_result(bpm, key_name, camelot)

    def _reanalyze_library_finished(self):
        self.batch_analysis_running = False
        self.analysis_spinner.stop()
        try:
            self.reanalyze_library_button.configure(state="normal", text="Reanalizar lista")
        except Exception:
            pass
        self.log("Reanalisis de lista terminado.")

    def prepare_analysis_for_track(self, file_path: str):
        """
        v33.9: anÃ¡lisis automÃ¡tico real.
        - Primero intenta leer cachÃ©.
        - Si no hay cachÃ©, arranca inmediatamente un worker en segundo plano.
        - Si ya hay anÃ¡lisis corriendo, deja SOLO la Ãºltima canciÃ³n en cola.
        """
        if not file_path or not os.path.exists(file_path):
            self.set_analysis_result("â€”", "Sin canciÃ³n", "â€”")
            return

        cached = get_cached_analysis(file_path)
        if cached:
            bpm, key_name, camelot = cached
            self.analysis_spinner.stop()
            self.set_analysis_result(bpm, key_name, camelot)
            self.log(f"AnÃ¡lisis recuperado de cachÃ©: BPM {bpm} | {key_name} | Camelot {camelot}")
            log_to_file(f"[ANALYZER] cache hit file={file_path} bpm={bpm} key={key_name} camelot={camelot}")
            return

        self.set_analysis_result("Analizando...", "Analizando...", "â€”")
        log_to_file(f"[ANALYZER] no cache, auto analysis requested file={file_path}")

        if self.analysis_running:
            self.analysis_pending_queue_file = file_path
            self.log("AnÃ¡lisis en cola: se analizarÃ¡ la Ãºltima canciÃ³n seleccionada.")
            log_to_file(f"[ANALYZER] queued because running file={file_path}")
            return

        self.start_analysis_for_current_track(file_path)

    def analyze_current_track_manual(self):
        """
        MÃ©todo de compatibilidad.

        En v33.9 el anÃ¡lisis vuelve a ser automÃ¡tico y el botÃ³n visible desaparece,
        pero la UI interna aÃºn crea un botÃ³n oculto que necesita este callback.
        Si algÃºn flujo lo llama, analiza la canciÃ³n actual.
        """
        file_path = self.current_player_file

        if (not file_path or not os.path.exists(file_path)) and hasattr(self, "player"):
            file_path = getattr(self.player, "original_file", None)

        if (not file_path or not os.path.exists(file_path)) and hasattr(self, "track_editor"):
            file_path = getattr(self.track_editor, "original_file", None)

        if not file_path or not os.path.exists(file_path):
            self.log("No hay canciÃ³n cargada para analizar.")
            self.set_analysis_result("â€”", "Sin canciÃ³n", "â€”")
            return

        self.current_player_file = file_path
        self.prepare_analysis_for_track(file_path)

    def start_analysis_for_current_track(self, file_path: str, force: bool = True):
        if not file_path or not os.path.exists(file_path):
            self.set_analysis_result("â€”", "Sin canciÃ³n", "â€”")
            return

        # Segunda comprobaciÃ³n por si otro hilo acaba de guardarlo en cachÃ©.
        cached = get_cached_analysis(file_path)
        if cached:
            bpm, key_name, camelot = cached
            self.analysis_spinner.stop()
            self.set_analysis_result(bpm, key_name, camelot)
            log_to_file(f"[ANALYZER] cache hit before worker file={file_path}")
            return

        self.analysis_job_id += 1
        job_id = self.analysis_job_id
        self.analysis_running = True
        self.analysis_pending_queue_file = None

        self.set_analysis_result("Analizando...", "Analizando...", "â€”")
        self.analysis_spinner.start()
        self.log(f"Analizando canciÃ³n automÃ¡ticamente: {file_path}")
        log_to_file(f"[ANALYZER] job={job_id} start file={file_path}")

        thread = threading.Thread(
            target=self.analysis_thread,
            args=(file_path, job_id),
            daemon=True
        )
        thread.start()

    def _analysis_command(self, file_path: str):
        if getattr(sys, "frozen", False):
            return [sys.executable, "--analyze-audio-worker", file_path]
        return [sys.executable, "-m", "src.safe_analyzer_worker", file_path]

    def _finish_analysis_worker(self):
        self.analysis_running = False

        queued = self.analysis_pending_queue_file
        self.analysis_pending_queue_file = None

        if queued and os.path.exists(queued) and self.current_player_file == queued:
            self.log("Lanzando anÃ¡lisis pendiente de la Ãºltima canciÃ³n.")
            self.after(100, lambda p=queued: self.prepare_analysis_for_track(p))

    def analyze_audio_file_safely(self, original_file_path: str):
        """
        v33.11:
        Analiza dentro de un hilo interno usando un WAV ligero cacheado.

        Motivo:
        En portable, lanzar otro DescargadorLocal.exe solo para analizar obligaba a
        PyInstaller a arrancar de nuevo e importar librosa/scipy/numpy, provocando
        timeouts falsos en el primer anÃ¡lisis.
        """
        analysis_wav, generated = ensure_analysis_wav(original_file_path)
        duration = 0.0
        try:
            from .app_cache import get_audio_duration_fast
            duration = get_audio_duration_fast(analysis_wav)
        except Exception:
            pass

        log_to_file(
            f"[ANALYZER] internal thread using analysis_wav={analysis_wav} "
            f"generated={generated} duration={duration:.2f}s"
        )

        result = self.analyzer.analyze_audio_detailed(analysis_wav)
        log_to_file(
            f"[ANALYZER] detailed bpm={result['bpm']} "
            f"beats={result.get('beat_count', 0)} confidence={result.get('confidence', 0.0)}"
        )
        return result["bpm"], result["key"], result["camelot"]

    def analysis_thread(self, file_path: str, job_id: int):
        try:
            import time
            analysis_start = time.perf_counter()

            bpm, key_name, camelot = self.analyze_audio_file_safely(file_path)

            elapsed = time.perf_counter() - analysis_start
            set_cached_analysis(file_path, bpm, key_name, camelot)
            log_to_file(
                f"[ANALYZER] job={job_id} finished elapsed={elapsed:.2f}s "
                f"bpm={bpm} key={key_name} camelot={camelot} cached_original={file_path}"
            )

            self.after(0, lambda: self.update_analysis_result(bpm, key_name, camelot, job_id, file_path))

        except subprocess.TimeoutExpired:
            log_to_file(f"[ANALYZER] job={job_id} timeout killed after 30s file={file_path}")
            self.after(0, lambda: self.analysis_failed("AnÃ¡lisis cancelado por tardar demasiado.", job_id))
        except Exception as e:
            log_exception("[ANALYZER] No se pudo analizar BPM/tonalidad", e)
            msg = str(e)
            self.after(0, lambda m=msg: self.analysis_failed(m, job_id))
        finally:
            self.after(0, self._finish_analysis_worker)

    def update_analysis_result(self, bpm, key_name, camelot, job_id: int, file_path: str):
        if job_id != self.analysis_job_id:
            return

        # Si el usuario ya estÃ¡ en otra pista, no pintamos esta; queda guardada en cachÃ©.
        if self.current_player_file != file_path:
            log_to_file(f"[ANALYZER] result cached but not displayed because track changed file={file_path}")
            return

        self.analysis_spinner.stop()
        self.log(f"BPM estimado: {bpm}")
        self.log(f"Tonalidad estimada: {key_name}")
        self.log(f"Camelot: {camelot}")
        self.set_analysis_result(bpm, key_name, camelot)

    def analysis_failed(self, message: str, job_id: int):
        if job_id != self.analysis_job_id:
            return
        self.analysis_spinner.stop()
        self.set_analysis_result("No disponible", "No disponible", "â€”")
        self.log(f"No se pudo analizar BPM/tonalidad: {message}")

    # ------------------------------------------------------------
    # ERRORS
    # ------------------------------------------------------------

    def handle_download_error(self, error: Exception):
        self.log(f"ERROR: {error}")
        self.reset_progress()
        title, message = get_friendly_error(error)
        self.show_error(title, message)
