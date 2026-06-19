import threading
import pygame

import customtkinter as ctk
from tkinter import filedialog, messagebox

from .config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_OUTPUT_FOLDER,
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
from .app_logger import get_log_file, log_to_file, log_exception
from .config import BUNDLED_FFMPEG_EXE, BUNDLED_FFPROBE_EXE, get_ffmpeg_executable


class DownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("1040x940")
        self.minsize(960, 800)
        self.resizable(True, True)
        self.configure(fg_color=COLORS["bg"])

        self.output_folder = get_last_output_folder()
        ensure_dir(self.output_folder)

        self.downloader = DownloaderEngine()
        self.analyzer = AudioAnalyzer()
        self.icons = IconStore()

        self.last_downloaded_file = None
        self.current_player_file = None
        self.analysis_job_id = 0

        self._build_ui()

        self.log("App iniciada correctamente.")
        self.log(f"Archivo de diagnóstico: {get_log_file()}")
        self.log(f"FFmpeg usado: {get_ffmpeg_executable()}")
        self.log(f"FFmpeg interno existe: {BUNDLED_FFMPEG_EXE} -> {__import__('os').path.exists(BUNDLED_FFMPEG_EXE)}")
        self.log(f"FFprobe interno existe: {BUNDLED_FFPROBE_EXE} -> {__import__('os').path.exists(BUNDLED_FFPROBE_EXE)}")
        self.log("Todas las descargas irán a la carpeta seleccionada por el usuario.")
        self.log("El análisis musical está siempre activo y sigue la canción actual del reproductor.")
        self.log(f"Carpeta actual: {self.output_folder}")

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
            icon="⬇",
            subtitle="Pega un enlace, elige formato y descarga en tu carpeta actual.",
            start_expanded=True
        )
        self.download_card.pack(fill="x", padx=8, pady=(0, 12))

        # Espacio de trabajo visible también cuando "Nueva descarga" está minimizado.
        # Lo colocamos centrado en la cabecera, dejando el botón Mostrar/Ocultar a la derecha.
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

        # Left block (fixed width to avoid stretching too much)
        self.controls_panel = ctk.CTkFrame(self.download_inner, fg_color="transparent", width=760)
        self.controls_panel.grid(row=0, column=0, sticky="nw", padx=(0, 18))
        self.controls_panel.grid_propagate(False)

        # Right block: círculo arriba y botón abajo, bien separados
        self.download_side = ctk.CTkFrame(
            self.download_inner,
            fg_color="transparent",
            width=186,
            height=300
        )
        self.download_side.grid(row=0, column=1, sticky="n", padx=(12, 0))
        self.download_side.grid_propagate(False)

        self.circle_panel = ctk.CTkFrame(
            self.download_side,
            fg_color=COLORS["input"],
            corner_radius=18,
            border_width=1,
            border_color=COLORS["border"],
            width=160,
            height=170,
        )
        self.circle_panel.pack(anchor="center", pady=(8, 12))
        self.circle_panel.pack_propagate(False)

        self.download_circle = CircularProgress(
            self.circle_panel,
            size=112,
            stroke=12,
            title="Descarga"
        )
        self.download_circle.pack(expand=True)

        self.download_button = ctk.CTkButton(
            self.download_side,
            text="🚀 Descargar",
            image=self.icons.get("download", size=(22, 22)),
            compound="left",
            command=self.start_download,
            width=152,
            height=42,
            font=FONTS["big_button"],
            **self._button_style("accent")
        )
        self.download_button.pack(anchor="center", pady=(2, 0))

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
            placeholder_text="Pega aquí la URL de YouTube",
            fg_color=COLORS["card"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            placeholder_text_color=COLORS["muted_2"],
            corner_radius=14,
        )
        self.url_entry.pack(anchor="w", padx=14, pady=(0, 8))

        self.clipboard_row = ctk.CTkFrame(self.url_box, fg_color="transparent")
        self.clipboard_row.pack(fill="x", padx=14, pady=(0, 12))

        self.clipboard_button = ctk.CTkButton(
            self.clipboard_row,
            text="📋",
            command=self.paste_from_clipboard,
            width=50,
            height=50,
            font=("Segoe UI Emoji", 12),
            **self._button_style("normal")
        )
        self.clipboard_button.pack(side="right")

        self.actions_row = ctk.CTkFrame(self.controls_panel, fg_color="transparent")
        self.actions_row.pack(anchor="w", pady=(2, 0))

        self.folder_button = ctk.CTkButton(
            self.actions_row,
            text="📁  Elegir carpeta",
            command=self.choose_folder,
            width=170,
            height=40,
            font=FONTS["button"],
            **self._button_style("normal")
        )
        self.folder_button.pack(side="left", padx=(0, 8))

        self.open_folder_button = ctk.CTkButton(
            self.actions_row,
            text="🗂  Abrir",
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
            title="Análisis musical",
            icon="🎼",
            subtitle="Siempre activo: sigue la canción actual del reproductor.",
            start_expanded=True
        )
        self.analysis_frame.pack(fill="x", padx=8, pady=(0, 12))
        body = self.analysis_frame.body

        self.analysis_header_row = ctk.CTkFrame(body, fg_color="transparent")
        self.analysis_header_row.pack(fill="x", pady=(0, 7))

        self.analysis_result_label = ctk.CTkLabel(
            self.analysis_header_row,
            text="BPM: —   |   Tonalidad: —   |   Camelot: —",
            font=("Arial", 18, "bold"),
            text_color=COLORS["text"],
        )
        self.analysis_result_label.pack(side="left")

        self.analysis_spinner = TinySpinner(self.analysis_header_row, size=28, stroke=4)

        self.analysis_note_label = ctk.CTkLabel(
            body,
            text="El análisis se actualiza automáticamente cuando cambias de canción.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.analysis_note_label.pack(anchor="w")

    def _build_editor_card(self):
        self.track_editor = TrackEditor(
            self.main_frame,
            get_current_file=self.get_current_track_for_editor,
            stop_main_player=self.stop_player_for_editor,
            restore_main_player=self.restore_player_after_editor,
            log_callback=self.log,
            on_export=self.on_editor_export,
            get_default_export_folder=lambda: self.output_folder
        )
        self.track_editor.pack(fill="x", padx=8, pady=(0, 12))

    def get_current_track_for_editor(self):
        if self.current_player_file:
            return self.current_player_file

        if hasattr(self, "player") and self.player.original_file:
            return self.player.original_file

        return None

    def stop_player_for_editor(self):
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
            self.player.play_pause_button.configure(text="▶", width=42, height=42)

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
        """
        Lo llama el reproductor inferior justo antes de sonar.
        Si el editor estaba reproduciendo/pausado, se para y su botón vuelve a Play.
        """
        try:
            if hasattr(self, "track_editor"):
                self.track_editor.external_stop()
        except Exception:
            pass

    def on_editor_export(self, output_path: str):
        self.log(f"Archivo añadido a la biblioteca: {output_path}")

        if hasattr(self, "player"):
            self.player.set_library_folder(self.output_folder, auto_load_latest=False)

    def _build_player_card(self):
        self.player = IntegratedPlayer(
            self.bottom_player_container,
            log_callback=self.log,
            on_track_changed=self.on_player_track_changed,
            on_play_start=self.stop_editor_if_player_starts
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
            self.url_entry.configure(placeholder_text="Pega aquí la URL de YouTube")
            self.format_menu.configure(values=YOUTUBE_FORMATS)
            if self.format_var.get() not in YOUTUBE_FORMATS:
                self.format_var.set("Mejor audio original")
            self.log("Plataforma seleccionada: YouTube.")
        elif selected_platform == "SoundCloud":
            self.url_entry.configure(placeholder_text="Pega aquí la URL de SoundCloud")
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
                messagebox.showwarning("Portapapeles vacío", "No hay texto en el portapapeles.")
                return
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, clipboard_text)
            self.log("URL pegada desde el portapapeles.")
        except Exception:
            messagebox.showwarning("Portapapeles vacío", "No se pudo leer texto del portapapeles.")

    # ------------------------------------------------------------
    # THREAD-SAFE UI HELPERS
    # ------------------------------------------------------------

    def log(self, text: str):
        self.after(0, self._log_safe, text)

    def _log_safe(self, text: str):
        self.log_panel.write(text)

    def show_info(self, title: str, text: str):
        self.after(0, lambda: messagebox.showinfo(title, text))

    def show_error(self, title: str, text: str):
        self.after(0, lambda: messagebox.showerror(title, text))

    def set_download_button_state(self, enabled: bool):
        def update():
            if enabled:
                self.download_button.configure(state="normal", text="🚀 Descargar")
            else:
                self.download_button.configure(state="disabled", text="Descargando...")
        self.after(0, update)

    def set_progress(self, value: float):
        self.after(0, lambda: self.download_circle.set(value, f"{int(value * 100)}%"))

    def reset_progress(self):
        self.after(0, lambda: self.download_circle.reset())

    def set_analysis_result(self, bpm="—", key="—", camelot="—"):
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
                "URL no válida",
                f"Has elegido {platform}, pero la URL no parece ser de {platform}."
            )
            return

        if platform == "SoundCloud" and selected_format == "MP4":
            messagebox.showwarning(
                "Formato no válido",
                "SoundCloud es una plataforma de audio. Elige un formato de audio."
            )
            return

        self.set_download_button_state(False)
        self.reset_progress()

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

            downloaded_file, output_path = self.downloader.download(
                platform=platform,
                url=url,
                selected_format=selected_format,
                output_folder=self.output_folder,
                progress_hook=self.progress_hook,
            )

            self.set_progress(1)
            self.last_downloaded_file = downloaded_file

            self.log("DESCARGA COMPLETADA CON ÉXITO")
            self.log(f"Guardado en: {output_path}")

            if downloaded_file:
                self.log(f"Archivo actual detectado para reproductor/análisis: {downloaded_file}")
                self.player.refresh_library(selected_file=downloaded_file)

                autoplay = self.player.is_playing
                self.player.prepare(downloaded_file, autoplay=autoplay)
            else:
                self.log(
                    "No se pudo detectar con seguridad el archivo final de ESTA descarga. "
                    "No cargo una canción anterior para evitar errores."
                )

            self.show_info("Completado", f"Descarga completada.\n\nGuardado en:\n{output_path}")

        except Exception as e:
            self.handle_download_error(e)

        finally:
            self.set_download_button_state(True)

    def progress_hook(self, d: dict):
        status = d.get("status")

        if status == "downloading":
            downloaded = d.get("downloaded_bytes", 0)
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            progress = (downloaded / total) if total else 0.0

            if progress > 0:
                progress = max(0.02, progress)

            self.set_progress(progress)

        elif status == "finished":
            self.set_progress(1)
            self.log("Descarga base completada. Procesando archivo...")

    # ------------------------------------------------------------
    # ANALYSIS
    # ------------------------------------------------------------

    def on_player_track_changed(self, file_path: str):
        self.current_player_file = file_path
        self.start_analysis_for_current_track(file_path)

    def start_analysis_for_current_track(self, file_path: str):
        self.analysis_job_id += 1
        job_id = self.analysis_job_id

        self.set_analysis_result("Analizando...", "Analizando...", "—")
        self.analysis_spinner.start()
        self.log(f"Analizando canción actual del reproductor: {file_path}")
        log_to_file(f"[ANALYZER] job={job_id} start file={file_path}")

        thread = threading.Thread(
            target=self.analysis_thread,
            args=(file_path, job_id),
            daemon=True
        )
        thread.start()

    def analysis_thread(self, file_path: str, job_id: int):
        try:
            import time
            analysis_start = time.perf_counter()
            bpm, key_name, camelot = self.analyzer.analyze_audio(file_path)
            log_to_file(f"[ANALYZER] job={job_id} finished elapsed={time.perf_counter() - analysis_start:.2f}s bpm={bpm} key={key_name} camelot={camelot}")

            def update_if_current():
                if job_id != self.analysis_job_id:
                    return
                if not self.current_player_file:
                    return
                if self.current_player_file != file_path:
                    return

                self.analysis_spinner.stop()
                self.log(f"BPM estimado: {bpm}")
                self.log(f"Tonalidad estimada: {key_name}")
                self.log(f"Camelot: {camelot}")
                self.set_analysis_result(bpm, key_name, camelot)

            self.after(0, update_if_current)

        except Exception as e:
            def show_error():
                if job_id != self.analysis_job_id:
                    return
                self.analysis_spinner.stop()
                log_exception("[ANALYZER] No se pudo analizar BPM/tonalidad", e)
                self.log(f"No se pudo analizar BPM/tonalidad: {e}")
                self.set_analysis_result("Error", "Error", "—")

            self.after(0, show_error)

    # ------------------------------------------------------------
    # ERRORS
    # ------------------------------------------------------------

    def handle_download_error(self, error: Exception):
        self.log(f"ERROR: {error}")
        self.reset_progress()
        title, message = get_friendly_error(error)
        self.show_error(title, message)
