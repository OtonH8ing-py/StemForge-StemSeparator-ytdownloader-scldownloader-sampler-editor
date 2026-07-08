"""
Ventana principal de StemForge.

Este módulo actúa como orquestador de la aplicación: construye las secciones de
la interfaz, conecta el descargador, el reproductor, el editor, el análisis
musical y el separador de stems, y coordina qué componente tiene el foco de
audio en cada momento.
"""
from pathlib import Path
import os
import threading
import subprocess
import sys
import time
import pygame

import customtkinter as ctk
from PIL import Image, ImageTk
from tkinter import filedialog, messagebox

from .config import (
    APP_NAME,
    APP_VERSION,
    APP_TAGLINE,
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
from .settings import get_last_output_folder, is_writable_folder, set_last_output_folder
from .settings import get_language as get_saved_language, has_saved_language, set_language as save_language
from .settings import should_show_welcome, set_show_welcome
from .i18n import set_language as set_app_language, t
from .i18n.format_labels import display_download_format, internal_download_format
from .theme import COLORS, FONTS
from .components.collapsible_log import CollapsibleLog
from .components.about_panel import AboutPanel
from .components.icon_loader import IconStore
from .components.section_card import SectionCard
from .components.circular_progress import CircularProgress, TinySpinner
from .components.hero_header import HeroHeader
from .components.track_editor import TrackEditor
from .components.icon_button import IconButton
from .components.responsive_scroll_frame import ResponsiveScrollableFrame
from .components.stem_separator_panel import StemSeparatorPanel
from .components.welcome_dialog import WelcomeDialog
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
    """
    Aplicación Tk principal.

    Mantiene vivos los servicios compartidos (cache, tareas, audio session,
    stem service) y evita que cada panel tenga que conocer detalles internos de
    los demás. Cuando un reproductor toma el audio, esta clase se encarga de
    parar de forma ordenada los otros transportes.
    """

    def __init__(self):
        super().__init__()

        try:
            self.withdraw()
        except Exception:
            pass

        self.title(f"{APP_NAME} - {APP_TAGLINE} v{APP_VERSION}")
        self.geometry("1180x900")
        self.minsize(920, 720)
        self.resizable(True, True)
        self.configure(fg_color=COLORS["bg"])
        self._window_icon_photo = None
        self._apply_brand_icon()
        self._language_selector_opened = False
        self._initial_language_choice = None

        set_app_language(get_saved_language())
        if not has_saved_language():
            self._select_initial_language()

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
        # Recuerda qué transporte controla Espacio/K/J/L. No se calcula solo por
        # "está sonando", porque al pausar un mixer debe poder reanudarse con la
        # siguiente pulsación de espacio.
        self._transport_shortcut_target = "player"

        self._build_ui()
        self.after(0, self.deiconify)
        self._bind_keyboard_shortcuts()
        self.after(80, self._maximize_window)
        self.after(700, self._show_welcome_if_needed)
        self.after(1200, self._warmup_stem_backends_async)

        self.log("App iniciada correctamente.")
        self.log(f"Archivo de diagnóstico: {get_log_file()}")
        self.log(f"FFmpeg usado: {get_ffmpeg_executable()}")
        self.log(f"FFmpeg interno existe: {BUNDLED_FFMPEG_EXE} -> {__import__('os').path.exists(BUNDLED_FFMPEG_EXE)}")
        self.log(f"FFprobe interno existe: {BUNDLED_FFPROBE_EXE} -> {__import__('os').path.exists(BUNDLED_FFPROBE_EXE)}")
        try:
            self.log(self.cache_manager.summary_line())
        except Exception:
            self.log(f"Caché actual: {format_cache_size(get_cache_size_bytes())}")
        self.log(f"Herramientas registradas: {', '.join(self.tool_registry.ids(include_disabled=True))}")
        self.log("Audio Session Manager activo.")
        self.log("Task Manager activo. Workers: 1")
        self.log("Cache Manager activo.")
        self.log("Separador de stems activo. Backends: Demucs y MDXNet.")
        self.log("Todas las descargas irán a la carpeta seleccionada por el usuario.")
        self.log("El análisis musical usa caché y worker interno ligero.")
        self.log(f"Carpeta actual: {self.output_folder}")

    def _download_format_values(self, formats: list[str]) -> list[str]:
        return [display_download_format(value) for value in formats]

    def _set_download_format(self, internal_value: str):
        self.format_var.set(display_download_format(internal_value))

    def _get_download_format(self) -> str:
        return internal_download_format(self.format_var.get())

    def _select_initial_language(self):
        self._language_selector_opened = True
        try:
            self.withdraw()
        except Exception:
            pass

        dialog = ctk.CTkToplevel(self)
        dialog.title("StemForge - Language / Idioma")
        dialog.geometry("430x260")
        dialog.resizable(False, False)
        dialog.configure(fg_color=COLORS["bg"])
        dialog.transient(self)
        dialog.grab_set()

        selected = ctk.StringVar(value="es")

        shell = ctk.CTkFrame(
            dialog,
            fg_color=COLORS["card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=18,
        )
        shell.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            shell,
            text="StemForge",
            font=FONTS["section"],
            text_color=COLORS["text_strong"],
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            shell,
            text="Elige el idioma / Choose language",
            font=FONTS["body"],
            text_color=COLORS["muted"],
        ).pack(pady=(0, 16))

        options = ctk.CTkFrame(shell, fg_color="transparent")
        options.pack(pady=(0, 18))
        ctk.CTkRadioButton(
            options,
            text="Español",
            variable=selected,
            value="es",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
        ).pack(anchor="w", pady=4)
        ctk.CTkRadioButton(
            options,
            text="English",
            variable=selected,
            value="en",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
        ).pack(anchor="w", pady=4)

        def confirm():
            language = save_language(selected.get())
            set_app_language(language)
            self._initial_language_choice = language
            dialog.destroy()

        ctk.CTkButton(
            shell,
            text="Continuar / Continue",
            command=confirm,
            width=170,
            height=38,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            corner_radius=14,
            font=FONTS["button"],
        ).pack(pady=(0, 14))

        dialog.protocol("WM_DELETE_WINDOW", confirm)
        try:
            dialog.update_idletasks()
            width = dialog.winfo_width()
            height = dialog.winfo_height()
            x = max(0, (dialog.winfo_screenwidth() - width) // 2)
            y = max(0, (dialog.winfo_screenheight() - height) // 2)
            dialog.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            pass
        self.wait_window(dialog)

    def _warmup_stem_backends_async(self):
        def worker():
            try:
                demucs_gpu = self.stem_service.probe_demucs_cuda_quick()
                mdx = self.stem_service.mdx_status_line()
                demucs = "Demucs GPU: CUDA/GPU" if demucs_gpu else "Demucs GPU: CPU"
                self.after(0, lambda d=demucs, m=mdx: self.log(f"Separador precalentado: {d} / {m}"))
            except Exception as exc:
                error = str(exc)
                self.after(0, lambda e=error: self.log(f"Separador: precalentamiento omitido - {e}"))
        threading.Thread(target=worker, daemon=True).start()

    def _show_welcome_if_needed(self):
        if not should_show_welcome():
            return
        try:
            WelcomeDialog(self, on_close=self._finish_welcome_dialog)
        except Exception as exc:
            log_to_file(f"[WELCOME] no se pudo mostrar onboarding: {exc}")

    def _finish_welcome_dialog(self, dont_show_again: bool):
        if dont_show_again:
            set_show_welcome(False)
            self.log("Pantalla de bienvenida desactivada por el usuario.")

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
            icon_path = Path(APP_BASE_PATH) / "assets" / "branding" / "stemforge_logo_mark.png"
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

        self.main_scroll = ResponsiveScrollableFrame(
            self,
            min_content_width=1180,
            min_content_height=720,
            fg_color="transparent"
        )
        self.main_scroll.pack(
            side="top",
            fill="both",
            expand=True,
            padx=18,
            pady=(18, 8)
        )
        self.main_frame = self.main_scroll.content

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

    def _bind_keyboard_shortcuts(self):
        """Registra atajos globales sin robar escritura a inputs/desplegables."""
        shortcuts = {
            "<space>": self._shortcut_toggle_play_pause,
            "<KeyPress-k>": self._shortcut_toggle_play_pause,
            "<KeyPress-K>": self._shortcut_toggle_play_pause,
            "<KeyPress-j>": lambda event: self._shortcut_seek(-5),
            "<KeyPress-J>": lambda event: self._shortcut_seek(-5),
            "<KeyPress-l>": lambda event: self._shortcut_seek(10),
            "<KeyPress-L>": lambda event: self._shortcut_seek(10),
            "<KeyPress-i>": self._shortcut_mark_editor_start,
            "<KeyPress-I>": self._shortcut_mark_editor_start,
            "<KeyPress-o>": self._shortcut_mark_editor_end,
            "<KeyPress-O>": self._shortcut_mark_editor_end,
            "<KeyPress-f>": self._shortcut_fit_editor,
            "<KeyPress-F>": self._shortcut_fit_editor,
            "<plus>": self._shortcut_zoom_editor_in,
            "<KP_Add>": self._shortcut_zoom_editor_in,
            "<equal>": self._shortcut_zoom_editor_in,
            "<minus>": self._shortcut_zoom_editor_out,
            "<KP_Subtract>": self._shortcut_zoom_editor_out,
            "<Control-Left>": self._shortcut_previous_track,
            "<Control-Right>": self._shortcut_next_track,
        }
        for sequence, callback in shortcuts.items():
            self.bind_all(sequence, callback, add="+")
        self.bind_all("<Button-1>", self._remember_transport_target_from_click, add="+")

    def _shortcut_should_ignore(self, event=None) -> bool:
        """Evita que Espacio/K/J/L actúen mientras el usuario escribe."""
        try:
            widget = event.widget if event is not None and event.widget is not None else self.focus_get()
        except Exception:
            widget = None

        while widget is not None:
            try:
                widget_class = widget.winfo_class().lower()
            except Exception:
                widget_class = ""

            if widget_class in {
                "entry",
                "text",
                "spinbox",
                "tcombobox",
                "ctkentry",
                "ctktextbox",
                "ctkoptionmenu",
            }:
                return True

            try:
                widget = widget.master
            except Exception:
                widget = None

        return False

    def _widget_is_inside(self, widget, parent) -> bool:
        if widget is None or parent is None:
            return False
        while widget is not None:
            if widget == parent:
                return True
            try:
                widget = widget.master
            except Exception:
                return False
        return False

    def _remember_transport_target_from_click(self, event=None):
        """Hace que el último bloque pulsado con el ratón conserve el espacio."""
        try:
            widget = event.widget if event is not None else None
        except Exception:
            widget = None

        if self._widget_is_inside(widget, getattr(self, "bottom_player_container", None)):
            self._set_transport_shortcut_target("player")
            return None

        if self._widget_is_inside(widget, getattr(self, "track_editor", None)):
            self._set_transport_shortcut_target("editor")
            return None

        if self._widget_is_inside(widget, getattr(self, "stem_separator_panel", None)):
            self._set_transport_shortcut_target("stems")
            return None

        return None

    def _editor_shortcuts_available(self) -> bool:
        editor = getattr(self, "track_editor", None)
        return bool(
            editor
            and getattr(editor, "is_expanded", False)
            and getattr(editor, "is_loaded", False)
        )

    def _stem_mixer_shortcuts_available(self) -> bool:
        mixer = self._get_stem_mixer()
        if not mixer:
            return False

        panel_visible = bool(getattr(getattr(self, "stem_separator_card", None), "is_expanded", False))
        has_rows = bool(getattr(mixer, "rows", []))
        has_duration = float(getattr(mixer, "duration", 0.0) or 0.0) > 0
        return has_rows and has_duration and (panel_visible or bool(getattr(mixer, "is_playing", False)))

    def _get_stem_mixer(self):
        panel = getattr(self, "stem_separator_panel", None)
        return getattr(panel, "results_panel", None) if panel else None

    def _set_transport_shortcut_target(self, target: str):
        if target in {"player", "editor", "stems"}:
            self._transport_shortcut_target = target

    def _transport_target_available(self, target: str) -> bool:
        """Comprueba si el transporte guardado sigue siendo usable."""
        if target == "editor":
            return self._editor_shortcuts_available()
        if target == "stems":
            return self._stem_mixer_shortcuts_available()
        if target == "player":
            player = getattr(self, "player", None)
            return bool(player and getattr(player, "is_loaded", False))
        return False

    def _active_shortcut_target(self):
        """Decide qué reproductor responde a los atajos de transporte."""
        editor = getattr(self, "track_editor", None)
        mixer = self._get_stem_mixer()
        player = getattr(self, "player", None)

        retained_target = getattr(self, "_transport_shortcut_target", "player")
        if self._transport_target_available(retained_target):
            return retained_target

        if mixer and getattr(mixer, "is_playing", False):
            return "stems"

        if editor and getattr(editor, "is_loaded", False):
            if getattr(editor, "is_playing", False) or getattr(editor, "is_paused", False):
                return "editor"

        if player and getattr(player, "is_loaded", False):
            if getattr(player, "is_playing", False) or getattr(player, "is_paused", False):
                return "player"

        if self._editor_shortcuts_available():
            return "editor"

        if self._stem_mixer_shortcuts_available():
            return "stems"

        if player and getattr(player, "is_loaded", False):
            return "player"

        return None

    def _shortcut_toggle_play_pause(self, event=None):
        if self._shortcut_should_ignore(event):
            return None

        target = self._active_shortcut_target()
        try:
            if target == "editor":
                self._set_transport_shortcut_target("editor")
                self.track_editor.toggle_play_selection()
                return "break"
            if target == "stems":
                mixer = self._get_stem_mixer()
                if mixer:
                    self._set_transport_shortcut_target("stems")
                    mixer.toggle_play()
                    return "break"
            if target == "player" and hasattr(self, "player"):
                self._set_transport_shortcut_target("player")
                self.player.toggle_play_pause()
                return "break"
        except Exception as e:
            log_exception("[APP] Error ejecutando atajo play/pausa", e)
        return None

    def _shortcut_seek(self, seconds: float):
        if self._shortcut_should_ignore():
            return None

        target = self._active_shortcut_target()
        try:
            if target == "editor":
                self._set_transport_shortcut_target("editor")
                self.track_editor.skip_seconds(seconds)
                return "break"
            if target == "stems":
                self._set_transport_shortcut_target("stems")
                self._seek_stem_mixer(seconds)
                return "break"
            if target == "player":
                self._set_transport_shortcut_target("player")
                self._seek_player(seconds)
                return "break"
        except Exception as e:
            log_exception("[APP] Error ejecutando atajo de salto", e)
        return None

    def _seek_player(self, seconds: float):
        player = getattr(self, "player", None)
        if not player or not getattr(player, "is_loaded", False):
            return

        player.update_current_position()
        duration = float(getattr(player, "duration", 0.0) or 0.0)
        new_position = max(0.0, min(duration, float(getattr(player, "position", 0.0) or 0.0) + seconds))

        if getattr(player, "is_playing", False):
            player.play_from_position(new_position)
            return

        player.position = new_position
        player.start_offset = new_position
        if getattr(player, "is_paused", False):
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
            player.is_paused = False
            player.has_audio_focus = False
            player.set_play_pause_visual(False)

        progress = new_position / duration if duration else 0.0
        player.draw_seek_bar_with_hover(progress)
        player.current_time_label.configure(text=format_time(new_position))

    def _seek_stem_mixer(self, seconds: float):
        mixer = self._get_stem_mixer()
        if not mixer:
            return

        duration = float(getattr(mixer, "duration", 0.0) or 0.0)
        if duration <= 0:
            return

        new_position = max(0.0, min(duration, float(getattr(mixer, "position", 0.0) or 0.0) + seconds))
        mixer.position = new_position
        mixer._last_tick = time.perf_counter()
        if getattr(mixer, "is_playing", False):
            try:
                mixer.audio_engine.seek(new_position, mixer._stem_audio_state)
            except Exception:
                pass
        mixer._refresh_all_rows()

    def _shortcut_mark_editor_start(self, event=None):
        if self._shortcut_should_ignore(event) or not self._editor_shortcuts_available():
            return None
        self.track_editor.mark_start_here()
        return "break"

    def _shortcut_mark_editor_end(self, event=None):
        if self._shortcut_should_ignore(event) or not self._editor_shortcuts_available():
            return None
        self.track_editor.mark_end_here()
        return "break"

    def _shortcut_fit_editor(self, event=None):
        if self._shortcut_should_ignore(event) or not self._editor_shortcuts_available():
            return None
        self.track_editor.zoom_fit()
        return "break"

    def _shortcut_zoom_editor_in(self, event=None):
        if self._shortcut_should_ignore(event) or not self._editor_shortcuts_available():
            return None
        self.track_editor.zoom_in()
        return "break"

    def _shortcut_zoom_editor_out(self, event=None):
        if self._shortcut_should_ignore(event) or not self._editor_shortcuts_available():
            return None
        self.track_editor.zoom_out()
        return "break"

    def _shortcut_previous_track(self, event=None):
        if self._shortcut_should_ignore(event) or not hasattr(self, "player"):
            return None
        self.player.previous_track()
        return "break"

    def _shortcut_next_track(self, event=None):
        if self._shortcut_should_ignore(event) or not hasattr(self, "player"):
            return None
        self.player.next_track()
        return "break"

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
            title=t("download.title"),
            icon="icon:download",
            subtitle=t("download.subtitle"),
            start_expanded=True
        )
        self.download_card.pack(fill="x", padx=8, pady=(0, 12))

        # Espacio de trabajo visible también cuando "Nueva descarga" está minimizado.
        # Lo colocamos centrado en la cabecera, dejando el botón Mostrar/Ocultar a la derecha.
        self.download_header_folder = ctk.CTkFrame(self.download_card.header, fg_color="transparent")
        self.download_header_folder.place(relx=0.50, rely=0.50, anchor="center")

        self.header_choose_folder_button = ctk.CTkButton(
            self.download_header_folder,
            text=t("download.workspace"),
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
            text=t("download.folder", folder=self.output_folder),
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=420,
            anchor="w",
            justify="left"
        )
        self.header_folder_label.pack(side="left")

        body = self.download_card.body

        self.download_inner = ctk.CTkFrame(body, fg_color="transparent")
        self.download_inner.pack(anchor="center", pady=(0, 4))
        self.download_inner.grid_columnconfigure(0, weight=0)
        self.download_inner.grid_columnconfigure(1, weight=0)
        self.download_inner.grid_columnconfigure(2, weight=1)

        # Left block (fixed width to avoid stretching too much)
        self.controls_panel = ctk.CTkFrame(self.download_inner, fg_color="transparent", width=760)
        self.controls_panel.grid(row=0, column=0, sticky="nw", padx=(0, 18))
        self.controls_panel.grid_propagate(False)

        # Right block: círculo alineado con la base del recuadro URL.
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
            title=t("download.circle_title"),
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
            width=760,
            height=122,
        )
        self.download_status_panel.grid(row=0, column=2, sticky="nw", padx=(30, 0), pady=(96, 0))
        self.download_status_panel.grid_propagate(False)
        self.download_status_panel.pack_propagate(False)

        self.download_status_title = ctk.CTkLabel(
            self.download_status_panel,
            text=t("download.status_title"),
            font=FONTS["label"],
            text_color=COLORS["text"],
        )
        self.download_status_title.pack(anchor="w", padx=14, pady=(10, 3))

        self.download_status_line_1 = ctk.CTkLabel(
            self.download_status_panel,
            text=t("download.ready"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=720,
            anchor="w",
            justify="left",
            wraplength=720,
        )
        self.download_status_line_1.pack(anchor="w", fill="x", padx=14)

        self.download_status_line_2 = ctk.CTkLabel(
            self.download_status_panel,
            text="",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=720,
            anchor="w",
            justify="left",
            wraplength=720,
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
            self.platform_box, text=t("download.platform"), font=FONTS["label"], text_color=COLORS["text"]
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
            self.format_box, text=t("download.format"), font=FONTS["label"], text_color=COLORS["text"]
        )
        self.format_label.pack(anchor="w", padx=14, pady=(10, 4))

        self.format_var = ctk.StringVar(value=display_download_format("Mejor audio original"))
        self.format_menu = ctk.CTkOptionMenu(
            self.format_box,
            values=self._download_format_values(YOUTUBE_FORMATS),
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
            text=t("download.url"),
            font=FONTS["label"],
            text_color=COLORS["text"],
        )
        self.url_label.pack(anchor="w", padx=14, pady=(10, 4))

        self.url_entry = ctk.CTkEntry(
            self.url_box,
            width=710,
            height=40,
            placeholder_text=t("download.url_placeholder_youtube"),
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
            text=t("common.choose_folder"),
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
            text=t("download.open"),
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
            text=t("download.folder", folder=self.output_folder),
            wraplength=720,
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.folder_label.pack(anchor="w", pady=(10, 0))

    def _build_analysis_card(self):
        self.analysis_frame = SectionCard(
            self.main_frame,
            title=t("analysis.title"),
            icon="icon:analysis",
            subtitle=t("analysis.subtitle"),
            start_expanded=False
        )
        self.analysis_frame.pack(fill="x", padx=8, pady=(0, 12))
        body = self.analysis_frame.body

        self.analysis_header_row = ctk.CTkFrame(body, fg_color="transparent")
        self.analysis_header_row.pack(fill="x", pady=(0, 7))

        self.analysis_result_label = ctk.CTkLabel(
            self.analysis_header_row,
            text=t("analysis.result", bpm="--", key=t("analysis.unanalyzed"), camelot="--"),
            font=("Arial", 18, "bold"),
            text_color=COLORS["text"],
        )
        self.analysis_result_label.pack(side="left", padx=(0, 12))

        self.analysis_spinner = TinySpinner(self.analysis_header_row, size=28, stroke=4)

        # v33.8: el análisis vuelve a ser automático, pero con caché y cola segura.
        # Mantenemos el botón creado internamente sin mostrarlo para no romper callbacks antiguos.
        self.analysis_button = ctk.CTkButton(
            self.analysis_header_row,
            text=t("analysis.analyze"),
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
            text=t("analysis.reanalyze"),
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
            text=t("analysis.subtitle"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.analysis_note_label.pack(anchor="w")

    def _build_stem_separator_card(self):
        self.stem_separator_card = SectionCard(
            self.main_frame,
            title=t("stems.title"),
            icon="icon:waveform",
            subtitle=t("stems.subtitle"),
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
            on_mixer_play_start=self.prepare_stem_mixer_playback,
            on_send_stem_to_editor=self.send_stem_to_editor,
            audio_session=self.audio_session,
        )
        self.stem_separator_panel.pack(fill="x")

    def _build_editor_card(self):
        self.track_editor = TrackEditor(
            self.main_frame,
            get_current_file=self.get_current_track_for_editor,
            stop_main_player=self.prepare_editor_playback,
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
        # para no auto-parar el mixer que está arrancando.
        try:
            self.stop_player_for_editor(stop_stems=False)
        except TypeError:
            self.stop_player_for_editor()
        try:
            if hasattr(self, "track_editor"):
                self.track_editor.external_stop()
        except Exception as e:
            log_exception("[APP] Error parando editor antes de reproducir stems", e)

    def prepare_stem_mixer_playback(self):
        self._set_transport_shortcut_target("stems")
        self.stop_audio_for_stems()

    def prepare_editor_playback(self):
        self._set_transport_shortcut_target("editor")
        self.stop_player_for_editor()

    def stop_player_for_editor(self, stop_stems: bool = True):
        """
        Lo llama el editor SOLO cuando se le da Play al recorte.

        Importante:
        NO usamos player.pause_audio(), porque eso deja el reproductor inferior
        en is_paused=True. Si después el usuario pulsa Play abajo, intentaría
        hacer pygame.unpause() sobre el audio del editor y se buguea.

        Lo correcto aquí es:
        - guardar la posición actual del reproductor inferior,
        - parar pygame,
        - dejar el reproductor inferior en estado listo/play,
        - NO reiniciar la posición visual.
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
            # El reproductor inferior usa IconButton. No podemos hacer configure(text="▶")
            # porque dejaría la imagen anterior pegada y podría superponer play/pause.
            # Usamos su método visual oficial.
            try:
                self.player.set_play_pause_visual(False)
            except Exception:
                pass

            # Mantiene el punto donde iba la canción, no la reinicia.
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
        Si el usuario da Play al reproductor inferior después de usar el editor,
        el propio reproductor recarga su preview antes de sonar.
        """
        return

    def stop_editor_if_player_starts(self):
        self._set_transport_shortcut_target("player")
        self.stop_stem_mixer_if_other_audio_starts()
        """
        Lo llama el reproductor inferior justo antes de sonar.
        Si el editor estaba reproduciendo/pausado, se para y su botón vuelve a Play.

        v35.10:
        Evita llamar al editor en cada seek del reproductor si el editor está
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
        self.log(f"Archivo añadido a la biblioteca: {output_path}")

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
            self.url_entry.configure(placeholder_text=t("download.url_placeholder_youtube"))
            self.format_menu.configure(values=self._download_format_values(YOUTUBE_FORMATS))
            if self._get_download_format() not in YOUTUBE_FORMATS:
                self._set_download_format("Mejor audio original")
            self.log("Plataforma seleccionada: YouTube.")
        elif selected_platform == "SoundCloud":
            self.url_entry.configure(placeholder_text=t("download.url_placeholder_soundcloud"))
            self.format_menu.configure(values=self._download_format_values(SOUNDCLOUD_FORMATS))
            if self._get_download_format() == "MP4":
                self._set_download_format("Mejor audio original")
            self.log("Plataforma seleccionada: SoundCloud.")

    def choose_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            if not is_writable_folder(folder):
                messagebox.showerror(
                    "Carpeta no válida",
                    "No se puede escribir en esa carpeta. Elige otra carpeta de trabajo.",
                )
                self.log(f"Carpeta rechazada porque no permite escritura: {folder}")
                return
            self.output_folder = folder
            set_last_output_folder(self.output_folder)
            self.update_work_folder_labels()
            self.player.set_library_folder(self.output_folder, auto_load_latest=True)

            if hasattr(self, "track_editor"):
                self.track_editor.update_export_folder_label()

            self.log(f"Carpeta cambiada a: {self.output_folder}")

    def update_work_folder_labels(self):
        self.folder_label.configure(text=t("download.folder", folder=self.output_folder))

        if hasattr(self, "header_folder_label"):
            text = t("download.folder", folder=self.output_folder)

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
                messagebox.showwarning(t("popup.empty_clipboard_title"), t("popup.empty_clipboard_message"))
                return
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, clipboard_text)
            self.log("URL pegada desde el portapapeles.")
        except Exception:
            messagebox.showwarning(t("popup.empty_clipboard_title"), t("popup.clipboard_read_error"))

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
                self.download_button.configure(state="normal", text=t("download.button"))
            else:
                self.download_button.configure(state="disabled", text=t("download.downloading", name=""))
        self.after(0, update)

    def set_progress(self, value: float):
        self.after(0, lambda: self.download_circle.set(value, f"{int(value * 100)}%"))

    def reset_progress(self):
        self.after(0, lambda: self.download_circle.reset())
        self.set_download_status("idle")

    def _short_download_name(self, file_path: str | None, fallback: str | None = None) -> str:
        fallback = fallback or t("download.file_fallback")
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
            current_name = self._download_display_name or t("download.file_fallback")
            fmt = display_download_format(self._download_selected_format or self._get_download_format())

            if stage == "idle":
                self.download_status_line_1.configure(text=t("download.ready"), text_color=COLORS["muted"])
                last_text = (
                    t("download.last_download", name=self._last_session_download_name)
                    if self._last_session_download_name
                    else t("download.no_session_download")
                )
                self.download_status_line_2.configure(text=last_text, text_color=COLORS["muted"])
            elif stage == "downloading":
                self.download_status_line_1.configure(text=t("download.downloading", name=current_name), text_color=COLORS["text"])
                self.download_status_line_2.configure(text=t("download.waiting_processing"), text_color=COLORS["muted"])
            elif stage == "downloaded":
                self.download_status_line_1.configure(text=t("download.downloaded", name=current_name), text_color=COLORS["success"])
                self.download_status_line_2.configure(text=t("download.converting_to", format=fmt), text_color=COLORS["text"])
            elif stage == "finished":
                self.download_status_line_1.configure(text=t("download.downloaded", name=current_name), text_color=COLORS["success"])
                self.download_status_line_2.configure(text=t("download.completed", format=fmt), text_color=COLORS["success"])
            elif stage == "error":
                self.download_status_line_1.configure(text=t("download.error_downloading", name=current_name), text_color=COLORS["danger"])
                self.download_status_line_2.configure(text="", text_color=COLORS["muted"])

        self.after(0, update)

    def set_analysis_result(self, bpm="—", key="—", camelot="—"):
        def update():
            self.analysis_result_label.configure(
                text=t("analysis.result", bpm=bpm, key=key, camelot=camelot)
            )
        self.after(0, update)

    # ------------------------------------------------------------
    # DOWNLOAD
    # ------------------------------------------------------------

    def start_download(self):
        platform = self.platform_var.get()
        selected_format = self._get_download_format()
        url = self.url_entry.get().strip()

        if not url:
            messagebox.showwarning(t("popup.missing_url_title"), t("popup.missing_url_message", platform=platform))
            return

        if not self.downloader.validate_url(platform, url):
            messagebox.showwarning(
                t("popup.invalid_url_title"),
                t("popup.invalid_url_message", platform=platform)
            )
            return

        if platform == "SoundCloud" and selected_format == "MP4":
            messagebox.showwarning(
                t("popup.invalid_format_title"),
                t("popup.soundcloud_audio_only")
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

            self.log("DESCARGA COMPLETADA CON ÉXITO")
            self.log(f"Guardado en: {output_path}")

            if downloaded_file:
                self.after(
                    0,
                    lambda path=downloaded_file, out=output_path, fmt=selected_format: (
                        self._finish_download_in_player(path, out, fmt)
                    ),
                )
            else:
                self.log(
                    "No se pudo detectar con seguridad el archivo final de ESTA descarga. "
                    "No cargo una canción anterior para evitar errores."
                )
                self.show_info(
                    t("popup.download_completed_title"),
                    t("popup.download_completed_message", path=output_path),
                    on_close=self.reset_progress,
                )

        except Exception as e:
            self.set_download_status("error")
            self.handle_download_error(e)

        finally:
            self.set_download_button_state(True)

    def _finish_download_in_player(self, downloaded_file: str, output_path: str, selected_format: str):
        if not downloaded_file:
            return

        self.log(f"Archivo actual detectado para reproductor/análisis: {downloaded_file}")
        self.player.add_file_to_library_fast(downloaded_file)

        autoplay = self.player.is_playing

        def on_ready(file_path: str):
            self._last_session_download_name = self._short_download_name(file_path)
            self.set_download_status("finished", name=file_path, selected_format=selected_format)
            self.show_info(
                t("popup.download_completed_title"),
                t("popup.download_completed_message", path=output_path),
                on_close=self.reset_progress,
            )

        self.player.prepare(downloaded_file, autoplay=autoplay, on_ready=on_ready)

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

    # ------------------------------------------------------------
    # ANALYSIS
    # ------------------------------------------------------------

    def on_player_track_changed(self, file_path: str):
        """
        Punto único de entrada del análisis.
        Lo llama el reproductor cuando una canción queda realmente preparada.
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
            self.reanalyze_library_button.configure(state="disabled", text=t("analysis.reanalyzing"))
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
            self.reanalyze_library_button.configure(state="normal", text=t("analysis.reanalyze"))
        except Exception:
            pass
        self.log("Reanalisis de lista terminado.")

    def prepare_analysis_for_track(self, file_path: str):
        """
        v33.9: análisis automático real.
        - Primero intenta leer caché.
        - Si no hay caché, arranca inmediatamente un worker en segundo plano.
        - Si ya hay análisis corriendo, deja SOLO la última canción en cola.
        """
        if not file_path or not os.path.exists(file_path):
            self.set_analysis_result("—", "Sin canción", "—")
            return

        cached = get_cached_analysis(file_path)
        if cached:
            bpm, key_name, camelot = cached
            self.analysis_spinner.stop()
            self.set_analysis_result(bpm, key_name, camelot)
            self.log(f"Análisis recuperado de caché: BPM {bpm} | {key_name} | Camelot {camelot}")
            log_to_file(f"[ANALYZER] cache hit file={file_path} bpm={bpm} key={key_name} camelot={camelot}")
            return

        self.set_analysis_result("Analizando...", "Analizando...", "—")
        log_to_file(f"[ANALYZER] no cache, auto analysis requested file={file_path}")

        if self.analysis_running:
            self.analysis_pending_queue_file = file_path
            self.log("Análisis en cola: se analizará la última canción seleccionada.")
            log_to_file(f"[ANALYZER] queued because running file={file_path}")
            return

        self.start_analysis_for_current_track(file_path)

    def analyze_current_track_manual(self):
        """
        Método de compatibilidad.

        En v33.9 el análisis vuelve a ser automático y el botón visible desaparece,
        pero la UI interna aún crea un botón oculto que necesita este callback.
        Si algún flujo lo llama, analiza la canción actual.
        """
        file_path = self.current_player_file

        if (not file_path or not os.path.exists(file_path)) and hasattr(self, "player"):
            file_path = getattr(self.player, "original_file", None)

        if (not file_path or not os.path.exists(file_path)) and hasattr(self, "track_editor"):
            file_path = getattr(self.track_editor, "original_file", None)

        if not file_path or not os.path.exists(file_path):
            self.log("No hay canción cargada para analizar.")
            self.set_analysis_result("—", "Sin canción", "—")
            return

        self.current_player_file = file_path
        self.prepare_analysis_for_track(file_path)

    def start_analysis_for_current_track(self, file_path: str, force: bool = True):
        if not file_path or not os.path.exists(file_path):
            self.set_analysis_result("—", "Sin canción", "—")
            return

        # Segunda comprobación por si otro hilo acaba de guardarlo en caché.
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

        self.set_analysis_result("Analizando...", "Analizando...", "—")
        self.analysis_spinner.start()
        self.log(f"Analizando canción automáticamente: {file_path}")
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
            self.log("Lanzando análisis pendiente de la última canción.")
            self.after(100, lambda p=queued: self.prepare_analysis_for_track(p))

    def analyze_audio_file_safely(self, original_file_path: str):
        """
        v33.11:
        Analiza dentro de un hilo interno usando un WAV ligero cacheado.

        Motivo:
        En portable, lanzar otro StemForge.exe solo para analizar obligaba a
        PyInstaller a arrancar de nuevo e importar librosa/scipy/numpy, provocando
        timeouts falsos en el primer análisis.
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
            self.after(0, lambda: self.analysis_failed("Análisis cancelado por tardar demasiado.", job_id))
        except Exception as e:
            log_exception("[ANALYZER] No se pudo analizar BPM/tonalidad", e)
            msg = str(e)
            self.after(0, lambda m=msg: self.analysis_failed(m, job_id))
        finally:
            self.after(0, self._finish_analysis_worker)

    def update_analysis_result(self, bpm, key_name, camelot, job_id: int, file_path: str):
        if job_id != self.analysis_job_id:
            return

        # Si el usuario ya está en otra pista, no pintamos esta; queda guardada en caché.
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
        self.set_analysis_result("No disponible", "No disponible", "—")
        self.log(f"No se pudo analizar BPM/tonalidad: {message}")

    # ------------------------------------------------------------
    # ERRORS
    # ------------------------------------------------------------

    def handle_download_error(self, error: Exception):
        self.log(f"ERROR: {error}")
        self.reset_progress()
        title, message = get_friendly_error(error)
        self.show_error(title, message)
