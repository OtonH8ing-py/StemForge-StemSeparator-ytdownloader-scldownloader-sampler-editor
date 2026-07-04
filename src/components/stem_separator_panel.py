"""
Panel de separación de stems.

Construye el formulario de modelos/opciones, lanza trabajos de separación en
segundo plano mediante StemService y muestra el resultado en StemResultsPanel.
No ejecuta Demucs/MDX directamente: solo prepara opciones, valida UI y observa
el estado del TaskManager.
"""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
import threading
import customtkinter as ctk

from ..settings import is_writable_folder
from ..theme import COLORS, FONTS
from ..utils import open_folder
from ..task_manager import TaskStatus
from ..stem_separator import StemService
from ..stem_separator.stem_paths import build_stem_output_dir
from .stem_results_panel import StemResultsPanel
from .icon_loader import IconStore


class StemSeparatorPanel(ctk.CTkFrame):
    """
    UI del separador y puente hacia el mixer de stems.

    Mantiene una canción fijada, permite cargar stems ya existentes, prepara
    opciones Demucs/MDXNet y conserva la interfaz viva mientras el backend
    trabaja.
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
        on_send_stem_to_editor=None,
        audio_session=None,
    ):
        super().__init__(master, fg_color="transparent", corner_radius=0)

        self.stem_service = stem_service
        self.get_current_file = get_current_file
        self.get_output_folder = get_output_folder
        self.get_library_files = get_library_files or (lambda: [])
        self.log_callback = log_callback or (lambda text: None)
        self.on_mixer_play_start = on_mixer_play_start or (lambda: None)
        self.on_send_stem_to_editor = on_send_stem_to_editor or (lambda _path, _stem: None)
        self.audio_session = audio_session
        self.icons = IconStore()

        self.current_job_id = None
        self.current_output_dir = None
        self.existing_stems_dir = None
        self.existing_stems = []
        self.demucs_check_running = False
        self.mdx_status_running = False
        self.mdx_status_token = 0
        self.mdx_status_cache = None
        self.gpu_status_running = False
        self.mdx_gpu_available = None
        self.demucs_gpu_available = None

        self.selected_audio_path = None
        self.output_root = None
        self.activated_once = False
        self._autoload_after_id = None

        visible_models = [
            model for model in self.stem_service.available_models()
            if model.backend in ("demucs", "mdx")
        ]
        self.model_map = {model.name: model for model in visible_models}
        self.track_map = {}

        self._build_ui()

    def _build_ui(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="x")

        # ---------------- Source section ----------------
        source_title = ctk.CTkLabel(
            body,
            text="Cancion a separar",
            font=("Arial", 15, "bold"),
            text_color=COLORS["text"],
        )
        source_title.pack(anchor="w", pady=(0, 5))

        self.file_label = ctk.CTkLabel(
            body,
            text="Seleccionada: -",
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
            text="Usar cancion actual",
            image=self.icons.get("use_current", size=(16, 16), variant="cyan"),
            compound="left",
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
            text="La cancion elegida queda fijada. Si cambias de pista en el reproductor, el separador no cambia hasta que pulses 'Usar cancion actual' o elijas otra de la lista.",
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
            text="Salida: -",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.output_label.pack(side="left", fill="x", expand=True)

        self.choose_output_button = ctk.CTkButton(
            row_out,
            text="Elegir carpeta",
            image=self.icons.get("choose_folder", size=(16, 16), variant="cyan"),
            compound="left",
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
            image=self.icons.get("folder_work", size=(16, 16), variant="cyan"),
            compound="left",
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
            image=self.icons.get("open_folder", size=(16, 16), variant="cyan"),
            compound="left",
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

        self._build_advanced_options_ui(body)

        row_existing = ctk.CTkFrame(body, fg_color="transparent")
        row_existing.pack(fill="x", pady=(0, 8))

        self.existing_stems_label = ctk.CTkLabel(
            row_existing,
            text="Stems existentes: sin cancion seleccionada",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.existing_stems_label.pack(side="left", fill="x", expand=True)

        self.load_existing_button = ctk.CTkButton(
            row_existing,
            text="Elegir carpeta de stems",
            image=self.icons.get("choose_folder", size=(16, 16), variant="cyan"),
            compound="left",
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
            text="Comprobar modelo",
            image=self.icons.get("refresh", size=(16, 16), variant="cyan"),
            compound="left",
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
            on_send_stem_to_editor=self.on_send_stem_to_editor,
            audio_session=self.audio_session,
        )
        self.results_panel.pack(fill="x", pady=(8, 0))

        self.use_default_output_folder()
        self.update_model_info()
        self.update_advanced_options_visibility()
        self.update_existing_stems_status()
        self._probe_gpu_status_async()

    def _build_advanced_options_ui(self, body):
        self.advanced_options_frame = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        self.advanced_options_frame.pack(fill="x", pady=(0, 10))

        self.mdx_segment_var = ctk.StringVar(value="256")
        self.mdx_overlap_var = ctk.StringVar(value="Default")
        self.mdx_batch_var = ctk.StringVar(value="Default")
        self.mdx_normalization_var = ctk.StringVar(value="0.9")
        self.mdx_gpu_var = ctk.BooleanVar(value=False)
        self.mdx_instrumental_only_var = ctk.BooleanVar(value=False)
        self.mdx_vocals_only_var = ctk.BooleanVar(value=False)
        self.mdx_denoise_var = ctk.BooleanVar(value=False)
        self.mdx_invert_spect_var = ctk.BooleanVar(value=False)
        self.mdx_sample_var = ctk.BooleanVar(value=False)

        self.demucs_stem_var = ctk.StringVar(value="All Stems")
        self.demucs_segment_var = ctk.StringVar(value="Default")
        self.demucs_gpu_var = ctk.BooleanVar(value=False)
        self.demucs_primary_only_var = ctk.BooleanVar(value=False)
        self.demucs_secondary_only_var = ctk.BooleanVar(value=False)
        self.demucs_sample_var = ctk.BooleanVar(value=False)

        self.mdx_options_frame = ctk.CTkFrame(self.advanced_options_frame, fg_color="transparent")
        self.demucs_options_frame = ctk.CTkFrame(self.advanced_options_frame, fg_color="transparent")

        self._build_mdx_options(self.mdx_options_frame)
        self._build_demucs_options(self.demucs_options_frame)

    def _section_label(self, parent, text):
        return ctk.CTkLabel(parent, text=text, font=FONTS["small"], text_color=COLORS["muted"], anchor="w")

    def _option_menu(self, parent, variable, values, command=None, width=160):
        return ctk.CTkOptionMenu(
            parent,
            variable=variable,
            values=values,
            width=width,
            height=32,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            dropdown_fg_color=COLORS["card_2"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
            text_color=COLORS["text"],
            font=FONTS["body"],
            command=command,
        )

    def _option_check(self, parent, text, variable, command=None):
        return ctk.CTkCheckBox(
            parent,
            text=text,
            variable=variable,
            command=command,
            checkbox_width=18,
            checkbox_height=18,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            font=FONTS["body"],
        )

    def _build_mdx_options(self, parent):
        for col in range(4):
            parent.grid_columnconfigure(col, weight=1)

        self._section_label(parent, "Segment size").grid(row=0, column=0, sticky="w", padx=12, pady=(10, 3))
        self._option_menu(
            parent,
            self.mdx_segment_var,
            ["32", "64", "128", "256", "512", "1024", "2048", "4000", "User input..."],
            command=lambda value: self._handle_user_input(self.mdx_segment_var, value, "Segment size MDX", integer=True, minimum=1, maximum=4000),
        ).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 10))

        self._section_label(parent, "Overlap").grid(row=0, column=1, sticky="w", padx=12, pady=(10, 3))
        self._option_menu(
            parent,
            self.mdx_overlap_var,
            ["Default", "0.25", "0.50", "0.75", "0.99", "User input..."],
            command=lambda value: self._handle_user_input(self.mdx_overlap_var, value, "Overlap MDX", integer=False, minimum=0.001, maximum=0.999),
        ).grid(row=1, column=1, sticky="w", padx=12, pady=(0, 10))

        self._section_label(parent, "Batch size").grid(row=0, column=2, sticky="w", padx=12, pady=(10, 3))
        self._option_menu(
            parent,
            self.mdx_batch_var,
            ["Default", "1", "2", "4", "8", "User input..."],
            command=lambda value: self._handle_user_input(self.mdx_batch_var, value, "Batch size MDX", integer=True, minimum=1, maximum=16),
        ).grid(row=1, column=2, sticky="w", padx=12, pady=(0, 10))

        self._section_label(parent, "Normalization").grid(row=2, column=0, sticky="w", padx=12, pady=(0, 3))
        self._option_menu(
            parent,
            self.mdx_normalization_var,
            ["0.9", "0.7", "0.5", "0", "User input..."],
            command=lambda value: self._handle_user_input(self.mdx_normalization_var, value, "Normalization MDX", integer=False, minimum=0, maximum=1),
        ).grid(row=3, column=0, sticky="w", padx=12, pady=(0, 10))

        checks = ctk.CTkFrame(parent, fg_color="transparent")
        checks.grid(row=0, column=3, rowspan=4, sticky="w", padx=12, pady=8)
        self.mdx_gpu_check = self._option_check(checks, "GPU conversion", self.mdx_gpu_var)
        self.mdx_gpu_check.pack(anchor="w", pady=2)
        self._option_check(checks, "Instrumental only", self.mdx_instrumental_only_var, self._sync_mdx_only_checks).pack(anchor="w", pady=2)
        self._option_check(checks, "Vocals only", self.mdx_vocals_only_var, self._sync_mdx_only_checks).pack(anchor="w", pady=2)
        self._option_check(checks, "Denoise", self.mdx_denoise_var).pack(anchor="w", pady=2)
        self._option_check(checks, "Invert spect", self.mdx_invert_spect_var).pack(anchor="w", pady=2)
        self._option_check(checks, "Sample mode (30s)", self.mdx_sample_var).pack(anchor="w", pady=2)

    def _build_demucs_options(self, parent):
        for col in range(3):
            parent.grid_columnconfigure(col, weight=1)

        self._section_label(parent, "Choose stem(s)").grid(row=0, column=0, sticky="w", padx=12, pady=(10, 3))
        self._option_menu(
            parent,
            self.demucs_stem_var,
            ["All Stems", "Vocals", "Other", "Bass", "Drums"],
            command=lambda _value: self.update_demucs_stem_options(),
        ).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 10))

        self._section_label(parent, "Segment").grid(row=0, column=1, sticky="w", padx=12, pady=(10, 3))
        self._option_menu(
            parent,
            self.demucs_segment_var,
            ["Default"] + [str(v) for v in range(5, 101, 5)] + ["User input..."],
            command=lambda value: self._handle_user_input(self.demucs_segment_var, value, "Segment Demucs", integer=True, minimum=1, maximum=100),
        ).grid(row=1, column=1, sticky="w", padx=12, pady=(0, 10))

        self.demucs_checks_frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.demucs_checks_frame.grid(row=0, column=2, rowspan=2, sticky="w", padx=12, pady=8)
        self.demucs_gpu_check = self._option_check(self.demucs_checks_frame, "GPU conversion", self.demucs_gpu_var)
        self.demucs_gpu_check.pack(anchor="w", pady=2)
        self.demucs_primary_check = self._option_check(self.demucs_checks_frame, "Primary stem only", self.demucs_primary_only_var, self._sync_demucs_only_checks)
        self.demucs_primary_check.pack(anchor="w", pady=2)
        self.demucs_secondary_check = self._option_check(self.demucs_checks_frame, "Secondary stem only", self.demucs_secondary_only_var, self._sync_demucs_only_checks)
        self.demucs_secondary_check.pack(anchor="w", pady=2)
        self._option_check(self.demucs_checks_frame, "Sample mode (30s)", self.demucs_sample_var).pack(anchor="w", pady=2)
        self.update_demucs_stem_options()

    def _handle_user_input(self, variable, value, title, *, integer: bool, minimum: float, maximum: float):
        if value != "User input...":
            return
        prompt = f"Valor entre {minimum:g} y {maximum:g}:"
        answer = simpledialog.askinteger(title, prompt, minvalue=int(minimum), maxvalue=int(maximum)) if integer else simpledialog.askfloat(title, prompt, minvalue=minimum, maxvalue=maximum)
        if answer is None:
            if "Normalization" in title:
                variable.set("0.9")
            else:
                variable.set("Default" if "Overlap" in title or "Segment Demucs" in title or "Batch" in title else "256")
            return
        variable.set(str(int(answer)) if integer else f"{float(answer):.3g}")

    def _sync_mdx_only_checks(self):
        if self.mdx_instrumental_only_var.get() and self.mdx_vocals_only_var.get():
            self.mdx_vocals_only_var.set(False)

    def _sync_demucs_only_checks(self):
        if self.demucs_primary_only_var.get() and self.demucs_secondary_only_var.get():
            self.demucs_secondary_only_var.set(False)

    def update_demucs_stem_options(self):
        stem = self.demucs_stem_var.get()
        if stem == "All Stems":
            self.demucs_primary_only_var.set(False)
            self.demucs_secondary_only_var.set(False)
            self.demucs_primary_check.configure(state="disabled", text="Primary stem only")
            self.demucs_secondary_check.configure(state="disabled", text="Secondary stem only")
            return
        primary = f"{stem} only"
        secondary = "Instrumental only" if stem == "Vocals" else f"No {stem.lower()} only"
        self.demucs_primary_check.configure(state="normal", text=primary)
        self.demucs_secondary_check.configure(state="normal", text=secondary)

    def _refresh_gpu_option_state(self):
        if hasattr(self, "mdx_gpu_check"):
            if self.mdx_gpu_available is None:
                self.mdx_gpu_var.set(False)
                self.mdx_gpu_check.configure(state="disabled", text="GPU conversion (comprobando...)")
            elif self.mdx_gpu_available:
                self.mdx_gpu_check.configure(state="normal", text="GPU conversion")
            else:
                self.mdx_gpu_var.set(False)
                self.mdx_gpu_check.configure(state="disabled", text="GPU conversion (no disponible)")

        if hasattr(self, "demucs_gpu_check"):
            if self.demucs_gpu_available is None:
                self.demucs_gpu_var.set(False)
                self.demucs_gpu_check.configure(state="disabled", text="GPU conversion (comprobando...)")
            elif self.demucs_gpu_available:
                self.demucs_gpu_check.configure(state="normal", text="GPU conversion")
            else:
                self.demucs_gpu_var.set(False)
                self.demucs_gpu_check.configure(state="disabled", text="GPU conversion (no disponible)")

    def _probe_gpu_status_async(self):
        if self.gpu_status_running:
            return
        self.gpu_status_running = True
        self._refresh_gpu_option_state()
        threading.Thread(target=self._probe_gpu_status_worker, daemon=True).start()

    def _probe_gpu_status_worker(self):
        mdx_gpu = False
        demucs_gpu = False
        try:
            mdx_probe = self.stem_service.probe_mdx()
            mdx_gpu = bool(mdx_probe.cuda_available)
        except Exception:
            mdx_gpu = False
        try:
            demucs_gpu = bool(self.stem_service.probe_demucs_cuda_quick())
        except Exception:
            demucs_gpu = False
        self.after(0, lambda: self._apply_gpu_status(mdx_gpu, demucs_gpu))

    def _apply_gpu_status(self, mdx_gpu: bool, demucs_gpu: bool):
        self.gpu_status_running = False
        self.mdx_gpu_available = bool(mdx_gpu)
        self.demucs_gpu_available = bool(demucs_gpu)
        self._refresh_gpu_option_state()

    def update_advanced_options_visibility(self):
        model = self.model_map.get(self.model_var.get())
        self.mdx_options_frame.pack_forget()
        self.demucs_options_frame.pack_forget()
        if not model:
            self.advanced_options_frame.pack_forget()
            return
        self.advanced_options_frame.pack(fill="x", pady=(0, 8))
        if model.backend == "mdx":
            self.mdx_options_frame.pack(fill="x")
        elif model.backend == "demucs":
            self.demucs_options_frame.pack(fill="x")
            self.update_demucs_stem_options()
        else:
            self.advanced_options_frame.pack_forget()
        self._refresh_gpu_option_state()

    def activate_panel(self):
        """
        Llamado cuando el SectionCard se muestra.
        Carga workspace ya con el player creado y fija la cancion actual una vez.
        """
        self.refresh_track_list(retry_if_empty=True)

        if not self.activated_once:
            self.use_current_track(log_if_missing=False)
            self.activated_once = True

        self.update_output_label()
        self._probe_gpu_status_async()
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
                self.log_callback("[STEMS] No hay cancion actual en reproductor/editor.")
            return
        self.set_selected_audio(path, source="actual")
        self.refresh_track_list(retry_if_empty=True)

    def set_selected_audio(self, path: str, source: str = "manual"):
        self.selected_audio_path = str(path)
        self.file_label.configure(text=f"Seleccionada: {Path(path).name}")
        self.status_label.configure(text=f"Estado: cancion fijada desde {source}")
        self.log_callback(f"[STEMS] Cancion fijada ({source}): {Path(path).name}")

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
        if not is_writable_folder(folder):
            messagebox.showerror(
                "Carpeta no valida",
                "No se puede escribir en esa carpeta. Elige otra carpeta de salida.",
            )
            self.log_callback(f"[STEMS] Carpeta de salida rechazada porque no permite escritura: {folder}")
            return
        self.output_root = folder
        self.update_output_label()
        self.update_existing_stems_status()
        self.log_callback(f"[STEMS] Carpeta de salida fijada: {folder}")

    def update_output_label(self):
        root = self.output_root or self.get_output_folder()
        self.output_label.configure(text=f"Salida: {root} / Stems / <cancion>")

    def update_model_info(self):
        model = self.model_map.get(self.model_var.get())
        if not model:
            self.model_info_label.configure(text="Modelo no disponible.")
            return

        if model.backend == "demucs":
            installed = "comprobar entorno Demucs"
        elif model.backend == "mdx":
            installed = "comprobar audio-separator/modelo"
        else:
            installed = "instalado" if model.installed else "pendiente"
        extra = ""
        if model.backend == "mdx":
            extra = "\n" + (self.mdx_status_cache or "MDXNet: comprobando en segundo plano...")
            if self.mdx_status_cache is None:
                self._start_mdx_status_probe()
        self.model_info_label.configure(
            text=f"Modelo: {model.backend} - modo: {model.mode.value} - {installed}\n{model.description}{extra}"
        )

    def _start_mdx_status_probe(self):
        if self.mdx_status_running:
            return
        self.mdx_status_running = True
        self.mdx_status_token += 1
        token = self.mdx_status_token

        def worker():
            try:
                status = self.stem_service.mdx_status_line()
            except Exception:
                status = "MDXNet: sin comprobar"
            self.after(0, lambda s=status, t=token: self._finish_mdx_status_probe(s, t))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_mdx_status_probe(self, status: str, token: int):
        if token != self.mdx_status_token:
            return
        self.mdx_status_running = False
        self.mdx_status_cache = status
        model = self.model_map.get(self.model_var.get())
        if model and model.backend == "mdx":
            self.update_model_info()


    def on_model_change(self, _selected=None):
        self.update_model_info()
        self.update_advanced_options_visibility()
        self.update_existing_stems_status()

    def _known_stem_sets(self) -> list[list[str]]:
        return [
            ["vocals", "drums", "bass", "other"],
            ["vocals", "instrumental"],
            ["drums", "no_drums"],
            ["bass", "no_bass"],
            ["other", "no_other"],
        ]

    def find_existing_stems(self):
        audio_path = self.selected_audio_path
        if not audio_path:
            return None, []

        output_root = self.output_root or self.get_output_folder()
        output_dir = build_stem_output_dir(output_root, audio_path)
        model = self.model_map.get(self.model_var.get())
        engine_dirs = []
        if model and model.backend == "mdx":
            engine_dirs = ["MDXNet", "Demucs"]
        elif model and model.backend == "demucs":
            engine_dirs = ["Demucs", "MDXNet"]
        else:
            engine_dirs = ["Demucs", "MDXNet"]

        for engine_name in engine_dirs:
            found_dir, stems = self.find_stems_in_folder(output_dir / engine_name)
            if stems:
                return found_dir, stems
        return self.find_stems_in_folder(output_dir)

    def find_stems_in_folder(self, folder):
        output_dir = Path(folder)
        if not output_dir.exists():
            return str(output_dir), []

        for engine_name in ("Demucs", "MDXNet"):
            engine_dir = output_dir / engine_name
            if engine_dir.exists():
                found_dir, stems = self.find_stems_in_folder(engine_dir)
                if stems:
                    return found_dir, stems

        for stem_set in self._known_stem_sets():
            if all((output_dir / f"{stem}.wav").exists() for stem in stem_set):
                return str(output_dir), list(stem_set)

        loose_stems = []
        for stem in ("vocals", "drums", "bass", "other", "instrumental", "no_drums", "no_bass", "no_other"):
            path = output_dir / f"{stem}.wav"
            if path.exists() and path.stat().st_size > 44:
                loose_stems.append(stem)

        return str(output_dir), loose_stems if len(loose_stems) >= 1 else []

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
        self.status_label.configure(text=f"Estado: stems existentes cargados - salida: {Path(output_dir).name}")
        self.log_callback(f"[STEMS] Cargando stems existentes: {output_dir}")
        try:
            self.results_panel.show_results(stems, output_dir)
        except Exception as e:
            self.status_label.configure(text=f"Estado: error cargando stems - {e}")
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
        model = self.model_map.get(self.model_var.get())
        backend = getattr(model, "backend", "demucs") if model else "demucs"
        label = "MDX" if backend == "mdx" else "Demucs"
        self.demucs_status_label.configure(text=f"{label}: comprobando...")
        self.demucs_check_button.configure(state="disabled", text="Comprobando...")
        threading.Thread(target=self._check_backend_status_worker, args=(backend,), daemon=True).start()

    def _check_backend_status_worker(self, backend: str):
        try:
            if backend == "mdx":
                status = self.stem_service.mdx_status_line(force=True)
            else:
                status = self.stem_service.demucs_status_line(force=True)
        except Exception as e:
            status = f"{backend.upper()}: error - {e}"
        self.after(0, lambda s=status: self._finish_backend_status_check(s))

    def _finish_backend_status_check(self, status: str):
        self.demucs_check_running = False
        self.demucs_status_label.configure(text=status)
        self.demucs_check_button.configure(state="normal", text="Comprobar modelo")
        self._probe_gpu_status_async()
        if status.lower().startswith("mdx"):
            self.mdx_status_cache = status
            model = self.model_map.get(self.model_var.get())
            if model and model.backend == "mdx":
                self.update_model_info()
        self.log_callback(f"[STEMS] {status}")

    def _check_demucs_status_now(self):
        try:
            status = self.stem_service.demucs_status_line()
        except Exception as e:
            status = f"Demucs: error - {e}"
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
            self._set_advanced_options_state("disabled")
        else:
            self.run_button.configure(state="normal", text="Separar stems")
            self.cancel_button.configure(state="disabled", text="Cancelar")
            self.model_menu.configure(state="normal")
            self.track_menu.configure(state="normal")
            self.use_current_button.configure(state="normal")
            self.choose_output_button.configure(state="normal")
            self.default_output_button.configure(state="normal")
            self.demucs_check_button.configure(state="normal")
            self._set_advanced_options_state("normal")
            self.update_existing_stems_status()

    def _set_advanced_options_state(self, state: str):
        widgets = []
        for frame_name in ("mdx_options_frame", "demucs_options_frame", "demucs_checks_frame"):
            frame = getattr(self, frame_name, None)
            if frame is not None:
                widgets.extend(frame.winfo_children())
        for widget in widgets:
            try:
                widget.configure(state=state)
            except Exception:
                pass
            try:
                for child in widget.winfo_children():
                    try:
                        child.configure(state=state)
                    except Exception:
                        pass
            except Exception:
                pass
        if state == "normal":
            self.update_demucs_stem_options()
            self._refresh_gpu_option_state()

    def _selected_stem_key(self) -> str:
        return {
            "All Stems": "all",
            "Vocals": "vocals",
            "Other": "other",
            "Bass": "bass",
            "Drums": "drums",
        }.get(self.demucs_stem_var.get(), "all")

    def _collect_stem_options(self, model) -> dict:
        if not model:
            return {}
        if model.backend == "mdx":
            single_stem = None
            if self.mdx_instrumental_only_var.get():
                single_stem = "Instrumental"
            elif self.mdx_vocals_only_var.get():
                single_stem = "Vocals"
            overlap = self.mdx_overlap_var.get()
            batch = self.mdx_batch_var.get()
            normalization = self.mdx_normalization_var.get()
            return {
                "mdx_segment_size": int(float(self.mdx_segment_var.get() or 256)),
                "mdx_overlap": None if overlap == "Default" else float(overlap),
                "mdx_batch_size": None if batch == "Default" else int(float(batch)),
                "mdx_normalization": None if normalization == "Default" else float(normalization),
                "mdx_single_stem": single_stem,
                "mdx_denoise": bool(self.mdx_denoise_var.get()),
                "mdx_invert_spect": bool(self.mdx_invert_spect_var.get()),
                "gpu": bool(self.mdx_gpu_var.get() and self.mdx_gpu_available),
                "sample_mode": bool(self.mdx_sample_var.get()),
            }
        if model.backend == "demucs":
            stem = self._selected_stem_key()
            segment = self.demucs_segment_var.get()
            output = "both"
            if stem != "all":
                if self.demucs_primary_only_var.get():
                    output = "primary"
                elif self.demucs_secondary_only_var.get():
                    output = "secondary"
            return {
                "demucs_stem": stem,
                "demucs_output": output,
                "segment": None if segment == "Default" else int(float(segment)),
                "gpu": bool(self.demucs_gpu_var.get() and self.demucs_gpu_available),
                "sample_mode": bool(self.demucs_sample_var.get()),
            }
        return {}

    def start_stem_job(self):
        audio_path = self.selected_audio_path
        if not audio_path:
            self.status_label.configure(text="Estado: elige una cancion para separar.")
            self.log_callback("[STEMS] No hay cancion fijada para separar.")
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
                options=self._collect_stem_options(model),
            )
            job = self.stem_service.submit(request)
            self.current_job_id = job.task_id
            self.current_output_dir = None
            self._set_processing_state(True)
            self.progress.set(0)
            self.status_label.configure(text=f"Estado: tarea creada - {Path(audio_path).name}")
            self.log_callback(f"[STEMS] Tarea creada: {Path(audio_path).name} - {model.name}")
            self.after(200, self.poll_job)
        except Exception as e:
            self._set_processing_state(False)
            self.status_label.configure(text=f"Estado: error - {e}")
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
            self.status_label.configure(text=f"Estado: cancelando - {progress:.0f}%")
            self.log_callback("[STEMS] Cancelacion solicitada.")
        else:
            self.cancel_button.configure(state="normal", text="Cancelar")
            self.log_callback("[STEMS] No se pudo solicitar la cancelacion.")

    def poll_job(self):
        if not self.current_job_id:
            return

        job = self.stem_service.task_manager.get(self.current_job_id)
        if not job:
            self._set_processing_state(False)
            self.current_job_id = None
            return

        self.progress.set(max(0, min(1, job.progress / 100.0)))
        self.status_label.configure(text=f"Estado: {job.status.value} - {job.progress:.0f}% - {job.message}")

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
                    text=f"Estado: stems finalizados - salida: {Path(result.output_dir).name}"
                )
                try:
                    self.results_panel.show_results(result.stems, result.output_dir)
                except Exception as e:
                    self.log_callback(f"[STEMS] No se pudo mostrar resultados: {e}")
                self.log_callback(f"[STEMS] Stems finalizados. Manifest: {result.manifest_path}")
            elif job.result and job.result.error:
                self.log_callback(f"[STEMS] Tarea termino con estado {job.status.value}: {job.result.error}")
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

