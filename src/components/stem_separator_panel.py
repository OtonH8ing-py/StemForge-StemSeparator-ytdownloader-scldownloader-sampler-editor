from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
import threading
import customtkinter as ctk

from ..theme import COLORS, FONTS
from ..utils import open_folder
from ..task_manager import TaskStatus
from ..stem_separator import StemService
from ..stem_separator.stem_paths import build_stem_output_dir
from .stem_results_panel import StemResultsPanel


class StemSeparatorPanel(ctk.CTkFrame):
    """
    Panel experimental de stems.

    v36.1.1:
    - Pensado para vivir dentro de SectionCard colapsable.
    - La lista del workspace se carga automáticamente al mostrar el panel.
    - Se elimina el botón manual "Actualizar lista".
    - La canción a separar sigue siendo fija: no cambia sola al cambiar el reproductor.
    """

    def __init__(
        self,
        master,
        *,
        stem_service: StemService,
        get_current_file,
        get_output_folder,
        get_library_files=None,
        log_callback=None,
        on_mixer_play_start=None,
        audio_session=None,
    ):
        super().__init__(master, fg_color="transparent", corner_radius=0)

        self.stem_service = stem_service
        self.get_current_file = get_current_file
        self.get_output_folder = get_output_folder
        self.get_library_files = get_library_files or (lambda: [])
        self.log_callback = log_callback or (lambda text: None)
        self.on_mixer_play_start = on_mixer_play_start or (lambda: None)
        self.audio_session = audio_session

        self.current_job_id = None
        self.current_output_dir = None
        self.existing_stems_dir = None
        self.existing_stems = []
        self.demucs_check_running = False

        self.selected_audio_path = None
        self.output_root = None
        self.activated_once = False
        self._autoload_after_id = None

        self.model_map = {model.name: model for model in self.stem_service.available_models()}
        self.track_map = {}

        self._build_ui()

    def _build_ui(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="x")

        # ---------------- Source section ----------------
        source_title = ctk.CTkLabel(
            body,
            text="Canción a separar",
            font=("Arial", 15, "bold"),
            text_color=COLORS["text"],
        )
        source_title.pack(anchor="w", pady=(0, 5))

        self.file_label = ctk.CTkLabel(
            body,
            text="Seleccionada: —",
            font=FONTS["body"],
            text_color=COLORS["text"],
            anchor="w",
        )
        self.file_label.pack(fill="x", pady=(0, 6))

        row_source = ctk.CTkFrame(body, fg_color="transparent")
        row_source.pack(fill="x", pady=(0, 8))

        self.track_var = ctk.StringVar(value="Cargando workspace...")
        self.track_menu = ctk.CTkOptionMenu(
            row_source,
            variable=self.track_var,
            values=["Cargando workspace..."],
            width=520,
            height=36,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
            command=self.on_track_selected,
        )
        self.track_menu.pack(side="left", fill="x", expand=True)

        self.use_current_button = ctk.CTkButton(
            row_source,
            text="Usar canción actual",
            command=self.use_current_track,
            width=170,
            height=36,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.use_current_button.pack(side="left", padx=(10, 0))

        source_note = ctk.CTkLabel(
            body,
            text="La canción elegida queda fijada. Si cambias de pista en el reproductor, el separador no cambia hasta que pulses 'Usar canción actual' o elijas otra de la lista.",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
            justify="left",
        )
        source_note.pack(fill="x", pady=(0, 10))

        # ---------------- Output section ----------------
        out_title = ctk.CTkLabel(
            body,
            text="Carpeta de salida",
            font=("Arial", 15, "bold"),
            text_color=COLORS["text"],
        )
        out_title.pack(anchor="w", pady=(0, 5))

        row_out = ctk.CTkFrame(body, fg_color="transparent")
        row_out.pack(fill="x", pady=(0, 8))

        self.output_label = ctk.CTkLabel(
            row_out,
            text="Salida: —",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.output_label.pack(side="left", fill="x", expand=True)

        self.choose_output_button = ctk.CTkButton(
            row_out,
            text="Elegir carpeta",
            command=self.choose_output_folder,
            width=135,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.choose_output_button.pack(side="left", padx=(10, 0))

        self.default_output_button = ctk.CTkButton(
            row_out,
            text="Usar workspace",
            command=self.use_default_output_folder,
            width=140,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.default_output_button.pack(side="left", padx=(10, 0))

        # ---------------- Model section ----------------
        model_title = ctk.CTkLabel(
            body,
            text="Modelo / modo",
            font=("Arial", 15, "bold"),
            text_color=COLORS["text"],
        )
        model_title.pack(anchor="w", pady=(4, 5))

        row_model = ctk.CTkFrame(body, fg_color="transparent")
        row_model.pack(fill="x", pady=(0, 8))

        names = list(self.model_map.keys())
        default_name = names[0] if names else "Sin modelos"
        self.model_var = ctk.StringVar(value=default_name)

        self.model_menu = ctk.CTkOptionMenu(
            row_model,
            variable=self.model_var,
            values=names or ["Sin modelos"],
            width=340,
            height=36,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
            command=self.on_model_change,
        )
        self.model_menu.pack(side="left")

        self.run_button = ctk.CTkButton(
            row_model,
            text="Separar stems",
            command=self.start_stem_job,
            width=160,
            height=36,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.run_button.pack(side="left", padx=(10, 0))

        self.cancel_button = ctk.CTkButton(
            row_model,
            text="Cancelar",
            command=self.cancel_current_job,
            width=110,
            height=36,
            state="disabled",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.cancel_button.pack(side="left", padx=(10, 0))

        self.open_button = ctk.CTkButton(
            row_model,
            text="Abrir salida",
            command=self.open_output,
            width=130,
            height=36,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=14,
            font=FONTS["button"],
        )
        self.open_button.pack(side="left", padx=(10, 0))

        row_existing = ctk.CTkFrame(body, fg_color="transparent")
        row_existing.pack(fill="x", pady=(0, 8))

        self.existing_stems_label = ctk.CTkLabel(
            row_existing,
            text="Stems existentes: sin canción seleccionada",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.existing_stems_label.pack(side="left", fill="x", expand=True)

        self.load_existing_button = ctk.CTkButton(
            row_existing,
            text="Elegir carpeta de stems",
            command=self.load_existing_stems,
            width=180,
            height=32,
            state="normal",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["button"],
        )
        self.load_existing_button.pack(side="right", padx=(10, 0))

        self.progress = ctk.CTkProgressBar(body, height=12, progress_color=COLORS["accent"])
        self.progress.pack(fill="x", pady=(4, 6))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(
            body,
            text="Estado: listo",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.status_label.pack(fill="x")

        self.model_info_label = ctk.CTkLabel(
            body,
            text="",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
            justify="left",
        )
        self.model_info_label.pack(fill="x", pady=(4, 0))

        row_demucs = ctk.CTkFrame(body, fg_color="transparent")
        row_demucs.pack(fill="x", pady=(4, 0))

        self.demucs_status_label = ctk.CTkLabel(
            row_demucs,
            text="Demucs: sin comprobar",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.demucs_status_label.pack(side="left", fill="x", expand=True)

        self.demucs_check_button = ctk.CTkButton(
            row_demucs,
            text="Comprobar Demucs",
            command=self.check_demucs_status,
            width=150,
            height=30,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["button"],
        )
        self.demucs_check_button.pack(side="right", padx=(10, 0))

        self.results_panel = StemResultsPanel(
            body,
            log_callback=self.log_callback,
            on_play_start=self.on_mixer_play_start,
            audio_session=self.audio_session,
        )
        self.results_panel.pack(fill="x", pady=(8, 0))

        self.use_default_output_folder()
        self.update_model_info()
        self.update_existing_stems_status()

    def activate_panel(self):
        """
        Llamado cuando el SectionCard se muestra.
        Carga workspace ya con el player creado y fija la canción actual una vez.
        """
        self.refresh_track_list(retry_if_empty=True)

        if not self.activated_once:
            self.use_current_track(log_if_missing=False)
            self.activated_once = True

        self.update_output_label()
        self.update_existing_stems_status()

    def refresh_track_list(self, retry_if_empty: bool = False):
        files = []
        try:
            files = list(self.get_library_files() or [])
        except Exception:
            files = []

        self.track_map = {}
        values = []

        for file_path in files:
            try:
                path = Path(file_path)
                label = path.name
                if label in self.track_map:
                    label = str(path)
                self.track_map[label] = str(path)
                values.append(label)
            except Exception:
                continue

        if values:
            self.track_menu.configure(values=values)
            if self.selected_audio_path:
                selected_name = Path(self.selected_audio_path).name
                matched = False
                for label, path in self.track_map.items():
                    if Path(path).name == selected_name:
                        self.track_var.set(label)
                        matched = True
                        break
                if not matched:
                    self.track_var.set(values[0])
            else:
                self.track_var.set(values[0])
            return

        self.track_menu.configure(values=["Cargando workspace..."])
        self.track_var.set("Cargando workspace...")

        if retry_if_empty:
            try:
                if self._autoload_after_id:
                    self.after_cancel(self._autoload_after_id)
            except Exception:
                pass
            self._autoload_after_id = self.after(400, lambda: self.refresh_track_list(retry_if_empty=False))

    def on_track_selected(self, label: str):
        path = self.track_map.get(label)
        if not path:
            return
        self.set_selected_audio(path, source="lista")

    def use_current_track(self, log_if_missing: bool = True):
        path = self.get_current_file()
        if not path:
            if log_if_missing:
                self.log_callback("[STEMS] No hay canción actual en reproductor/editor.")
            return
        self.set_selected_audio(path, source="actual")
        self.refresh_track_list(retry_if_empty=True)

    def set_selected_audio(self, path: str, source: str = "manual"):
        self.selected_audio_path = str(path)
        self.file_label.configure(text=f"Seleccionada: {Path(path).name}")
        self.status_label.configure(text=f"Estado: canción fijada desde {source}")
        self.log_callback(f"[STEMS] Canción fijada ({source}): {Path(path).name}")

        self.update_existing_stems_status()

    def update_selected_existing_stems(self):
        self.update_existing_stems_status()

    def use_default_output_folder(self):
        self.output_root = self.get_output_folder()
        self.update_output_label()
        self.update_existing_stems_status()

    def choose_output_folder(self):
        folder = filedialog.askdirectory(
            title="Elegir carpeta donde guardar stems",
            initialdir=self.output_root or self.get_output_folder(),
        )
        if not folder:
            return
        self.output_root = folder
        self.update_output_label()
        self.update_existing_stems_status()
        self.log_callback(f"[STEMS] Carpeta de salida fijada: {folder}")

    def update_output_label(self):
        root = self.output_root or self.get_output_folder()
        self.output_label.configure(text=f"Salida: {root} / Stems / <canción>")

    def update_model_info(self):
        model = self.model_map.get(self.model_var.get())
        if not model:
            self.model_info_label.configure(text="Modelo no disponible.")
            return

        installed = "instalado" if model.installed else "pendiente"
        self.model_info_label.configure(
            text=f"Modelo: {model.backend} · modo: {model.mode.value} · {installed}\n{model.description}"
        )


    def on_model_change(self, _selected=None):
        self.update_model_info()
        self.update_existing_stems_status()

    def _known_stem_sets(self) -> list[list[str]]:
        return [
            ["vocals", "drums", "bass", "other"],
            ["vocals", "instrumental"],
        ]

    def find_existing_stems(self):
        audio_path = self.selected_audio_path
        if not audio_path:
            return None, []

        output_root = self.output_root or self.get_output_folder()
        output_dir = build_stem_output_dir(output_root, audio_path)
        return self.find_stems_in_folder(output_dir)

    def find_stems_in_folder(self, folder):
        output_dir = Path(folder)
        if not output_dir.exists():
            return str(output_dir), []

        for stem_set in self._known_stem_sets():
            if all((output_dir / f"{stem}.wav").exists() for stem in stem_set):
                return str(output_dir), list(stem_set)

        loose_stems = []
        for stem in ("vocals", "drums", "bass", "other", "instrumental"):
            path = output_dir / f"{stem}.wav"
            if path.exists() and path.stat().st_size > 44:
                loose_stems.append(stem)

        return str(output_dir), loose_stems if len(loose_stems) >= 2 else []

    def update_existing_stems_status(self):
        output_dir, stems = self.find_existing_stems()
        self.existing_stems_dir = output_dir
        self.existing_stems = stems

        if not hasattr(self, "existing_stems_label"):
            return

        if not self.selected_audio_path:
            self.existing_stems_label.configure(
                text="Stems existentes: elige una carpeta manualmente",
                text_color=COLORS["muted"],
            )
            self.load_existing_button.configure(state="normal")
            return

        if stems:
            self.existing_stems_label.configure(
                text=f"Stems existentes encontrados: {', '.join(stems)}",
                text_color=COLORS["accent"],
            )
            self.load_existing_button.configure(state="normal")
            if not self.current_job_id:
                self.run_button.configure(text="Separar de nuevo")
            return

        folder_name = Path(output_dir).name if output_dir else Path(self.selected_audio_path).stem
        self.existing_stems_label.configure(
            text=f"Stems existentes: no encontrados ({folder_name})",
            text_color=COLORS["muted"],
        )
        self.load_existing_button.configure(state="normal")
        if not self.current_job_id:
            self.run_button.configure(text="Separar stems")

    def load_existing_stems(self):
        initial_path = Path(self.existing_stems_dir or Path(self.output_root or self.get_output_folder()) / "Stems")
        if not initial_path.exists():
            initial_path = initial_path.parent if initial_path.parent.exists() else Path(self.output_root or self.get_output_folder())
        folder = filedialog.askdirectory(
            title="Elegir carpeta que contiene los stems WAV",
            initialdir=str(initial_path),
        )
        if not folder:
            return

        output_dir, stems = self.find_stems_in_folder(folder)
        if not output_dir or not stems:
            self.update_existing_stems_status()
            self.status_label.configure(text="Estado: la carpeta elegida no contiene stems WAV validos.")
            self.log_callback(f"[STEMS] Carpeta sin stems validos: {folder}")
            return

        self.current_output_dir = output_dir
        self.progress.set(1)
        self.status_label.configure(text=f"Estado: stems existentes cargados · salida: {Path(output_dir).name}")
        self.log_callback(f"[STEMS] Cargando stems existentes: {output_dir}")
        try:
            self.results_panel.show_results(stems, output_dir)
        except Exception as e:
            self.status_label.configure(text=f"Estado: error cargando stems · {e}")
            self.log_callback(f"[STEMS] No se pudieron cargar stems existentes: {e}")

    def _model_requires_demucs_check(self) -> bool:
        try:
            model = self.model_map.get(self.model_var.get())
            return bool(model and model.backend == "demucs")
        except Exception:
            return False

    def check_demucs_status(self):
        if self.demucs_check_running:
            return
        self.demucs_check_running = True
        self.demucs_status_label.configure(text="Demucs: comprobando...")
        self.demucs_check_button.configure(state="disabled", text="Comprobando...")
        threading.Thread(target=self._check_demucs_status_worker, daemon=True).start()

    def _check_demucs_status_worker(self):
        try:
            status = self.stem_service.demucs_status_line()
        except Exception as e:
            status = f"Demucs: error - {e}"
        self.after(0, lambda s=status: self._finish_demucs_status_check(s))

    def _finish_demucs_status_check(self, status: str):
        self.demucs_check_running = False
        self.demucs_status_label.configure(text=status)
        self.demucs_check_button.configure(state="normal", text="Comprobar Demucs")
        self.log_callback(f"[STEMS] {status}")

    def _check_demucs_status_now(self):
        try:
            status = self.stem_service.demucs_status_line()
        except Exception as e:
            status = f"Demucs: error · {e}"
        self.demucs_status_label.configure(text=status)
        self.log_callback(f"[STEMS] {status}")

    def _set_processing_state(self, processing: bool):
        if processing:
            self.run_button.configure(state="disabled", text="Procesando...")
            self.cancel_button.configure(state="normal", text="Cancelar")
            self.model_menu.configure(state="disabled")
            self.track_menu.configure(state="disabled")
            self.use_current_button.configure(state="disabled")
            self.choose_output_button.configure(state="disabled")
            self.default_output_button.configure(state="disabled")
            self.demucs_check_button.configure(state="disabled")
            self.load_existing_button.configure(state="disabled")
        else:
            self.run_button.configure(state="normal", text="Separar stems")
            self.cancel_button.configure(state="disabled", text="Cancelar")
            self.model_menu.configure(state="normal")
            self.track_menu.configure(state="normal")
            self.use_current_button.configure(state="normal")
            self.choose_output_button.configure(state="normal")
            self.default_output_button.configure(state="normal")
            self.demucs_check_button.configure(state="normal")
            self.update_existing_stems_status()

    def start_stem_job(self):
        audio_path = self.selected_audio_path
        if not audio_path:
            self.status_label.configure(text="Estado: elige una canción para separar.")
            self.log_callback("[STEMS] No hay canción fijada para separar.")
            return

        if not Path(audio_path).exists():
            self.status_label.configure(text="Estado: el archivo elegido ya no existe.")
            self.log_callback(f"[STEMS] Archivo no encontrado: {audio_path}")
            return

        model = self.model_map.get(self.model_var.get())
        if not model:
            self.status_label.configure(text="Estado: modelo no disponible.")
            return

        try:
            output_root = self.output_root or self.get_output_folder()
            request = self.stem_service.build_request(
                audio_path=audio_path,
                output_root=output_root,
                model_id=model.model_id,
            )
            job = self.stem_service.submit(request)
            self.current_job_id = job.task_id
            self.current_output_dir = None
            self._set_processing_state(True)
            self.progress.set(0)
            self.status_label.configure(text=f"Estado: tarea creada · {Path(audio_path).name}")
            self.log_callback(f"[STEMS] Tarea creada: {Path(audio_path).name} · {model.name}")
            self.after(200, self.poll_job)
        except Exception as e:
            self._set_processing_state(False)
            self.status_label.configure(text=f"Estado: error · {e}")
            self.log_callback(f"[STEMS] Error: {e}")

    def cancel_current_job(self):
        if not self.current_job_id:
            return
        try:
            job = self.stem_service.task_manager.get(self.current_job_id)
            ok = self.stem_service.task_manager.cancel(self.current_job_id)
        except Exception as e:
            ok = False
            job = None
            self.log_callback(f"[STEMS] No se pudo cancelar: {e}")

        if ok:
            self.cancel_button.configure(state="disabled", text="Cancelando...")
            progress = getattr(job, "progress", 0.0) if job else 0.0
            self.status_label.configure(text=f"Estado: cancelando · {progress:.0f}%")
            self.log_callback("[STEMS] Cancelación solicitada.")
        else:
            self.cancel_button.configure(state="normal", text="Cancelar")
            self.log_callback("[STEMS] No se pudo solicitar la cancelación.")

    def poll_job(self):
        if not self.current_job_id:
            return

        job = self.stem_service.task_manager.get(self.current_job_id)
        if not job:
            self._set_processing_state(False)
            self.current_job_id = None
            return

        self.progress.set(max(0, min(1, job.progress / 100.0)))
        self.status_label.configure(text=f"Estado: {job.status.value} · {job.progress:.0f}% · {job.message}")

        if job.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            self._set_processing_state(False)
            finished_status = job.status

            if finished_status == TaskStatus.CANCELLED:
                self.status_label.configure(text="Estado: cancelado por el usuario.")
                self.progress.set(max(0, min(1, job.progress / 100.0)))
                self.log_callback(f"[STEMS] Tarea cancelada: {job.name}")
                self.current_job_id = None
                return

            if job.result and job.result.ok and job.result.value:
                result = job.result.value
                self.current_output_dir = result.output_dir
                self.status_label.configure(
                    text=f"Estado: stems finalizados · salida: {Path(result.output_dir).name}"
                )
                try:
                    self.results_panel.show_results(result.stems, result.output_dir)
                except Exception as e:
                    self.log_callback(f"[STEMS] No se pudo mostrar resultados: {e}")
                self.log_callback(f"[STEMS] Stems finalizados. Manifest: {result.manifest_path}")
            elif job.result and job.result.error:
                self.log_callback(f"[STEMS] Tarea terminó con estado {job.status.value}: {job.result.error}")
            self.current_job_id = None
            return

        self.after(250, self.poll_job)

    def external_stop(self):
        try:
            self.results_panel.external_stop()
        except Exception:
            pass

    def open_output(self):
        if self.current_output_dir:
            open_folder(self.current_output_dir)
            return
        root = self.output_root or self.get_output_folder()
        open_folder(str(Path(root) / "Stems"))
