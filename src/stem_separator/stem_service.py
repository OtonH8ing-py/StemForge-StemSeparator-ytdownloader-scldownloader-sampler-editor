"""
Servicio de separación de stems.

La UI no llama directamente a Demucs o MDXNet. Construye un `StemJobRequest` y
lo entrega a este servicio, que selecciona backend, valida modelo/opciones y
manda el trabajo al TaskManager para no bloquear Tk.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import time

from ..app_logger import log_to_file
from ..task_manager import TaskManager, TaskJob
from .stem_models import StemMode, StemModelRegistry
from .stem_paths import build_stem_output_dir
from .backends.demucs_backend import DemucsBackend, DemucsProbeResult
from .backends.mdx_backend import MDXBackend, MDXProbeResult


@dataclass(frozen=True, slots=True)
class StemJobRequest:
    audio_path: str
    output_root: str
    model_id: str
    mode: StemMode
    options: dict | None = None


@dataclass(frozen=True, slots=True)
class StemJobResult:
    output_dir: str
    stems: list[str]
    manifest_path: str


class StemService:
    """
    Fachada estable entre la interfaz y los motores reales.

    Mantiene el registro de modelos y los backends activos. También concentra
    las comprobaciones de instalación/GPU para que el panel visual solo tenga
    que preguntar por estados simples.
    """

    def __init__(self, task_manager: TaskManager):
        self.task_manager = task_manager
        self.models = StemModelRegistry()
        self.backends = {
            "demucs": DemucsBackend(),
            "mdx": MDXBackend(),
        }

    def probe_mdx(self, *, force: bool = False) -> MDXProbeResult:
        backend = self.backends.get("mdx")
        if not isinstance(backend, MDXBackend):
            raise RuntimeError("Backend MDX no está registrado")
        return backend.probe(force=force)

    def mdx_status_line(self, *, force: bool = False) -> str:
        backend = self.backends.get("mdx")
        if not isinstance(backend, MDXBackend):
            return "MDX: backend no registrado"
        try:
            return backend.status_line(force=force)
        except Exception as exc:
            return f"MDX: error al comprobar instalación - {exc}"

    def probe_demucs(self, *, force: bool = False) -> DemucsProbeResult:
        backend = self.backends.get("demucs")
        if not isinstance(backend, DemucsBackend):
            raise RuntimeError("Backend Demucs no está registrado")
        return backend.probe(force=force)

    def probe_demucs_cuda_quick(self, *, force: bool = False) -> bool:
        backend = self.backends.get("demucs")
        if not isinstance(backend, DemucsBackend):
            return False
        return backend.probe_cuda_quick(force=force)

    def demucs_status_line(self, *, force: bool = False) -> str:
        try:
            probe = self.probe_demucs(force=force)
        except Exception as exc:
            return f"Demucs: error al comprobar instalación - {exc}"

        torch = "OK" if probe.torch_available else "no detectado"
        device = "CUDA/GPU" if probe.cuda_available else "CPU"
        source = "módulo Python" if probe.demucs_module else "ejecutable"
        py_name = "venv_demucs" if ".venv_demucs" in str(probe.python_executable).lower() else "venv app"

        if not probe.available:
            return f"Demucs: no instalado - PyTorch: {torch}"

        if getattr(probe, "torchcodec_required", False):
            torchcodec = "OK" if getattr(probe, "torchcodec_encoder_available", False) else "falta"
            return f"Demucs: detectado ({source}) - {py_name} - PyTorch: {torch} - TorchCodec: {torchcodec} - dispositivo: {device}"

        ta = getattr(probe, "torchaudio_version", None) or ""
        return f"Demucs: detectado ({source}) - {py_name} - PyTorch: {torch} - torchaudio: {ta} - dispositivo: {device}"

    def available_models(self):
        return self.models.all()

    def submit(self, request: StemJobRequest) -> TaskJob:
        model = self.models.get(request.model_id)
        if model is None:
            raise ValueError(f"Modelo no encontrado: {request.model_id}")
        # Demucs se deja seleccionar aunque el registro ponga installed=False:
        # el backend hace probe real de .venv_demucs/.venv app y muestra error claro si falta.
        if not model.installed and model.backend not in ("demucs", "mdx"):
            raise ValueError(f"Modelo no instalado todavía: {model.name}")

        backend = self.backends.get(model.backend)
        if backend is None:
            raise ValueError(f"Backend no disponible todavía: {model.backend}")

        def run(job: TaskJob):
            return backend.separate(job, request)

        log_to_file(
            f"[STEMS] queued file={Path(request.audio_path).name} "
            f"model={model.model_id} mode={request.mode.value}"
        )
        return self.task_manager.submit(
            name=f"Separar stems: {Path(request.audio_path).name}",
            func=run,
            metadata={
                "tool": "stem_separator",
                "audio_path": request.audio_path,
                "model_id": request.model_id,
                "mode": request.mode.value,
            },
        )

    def build_request(self, audio_path: str, output_root: str, model_id: str, options: dict | None = None) -> StemJobRequest:
        model = self.models.get(model_id)
        if model is None:
            raise ValueError(f"Modelo no encontrado: {model_id}")
        return StemJobRequest(
            audio_path=audio_path,
            output_root=output_root,
            model_id=model_id,
            mode=model.mode,
            options=options or {},
        )

    @staticmethod
    def write_manifest(request: StemJobRequest, stems: list[str], output_dir: str | Path | None = None) -> StemJobResult:
        output_dir = Path(output_dir) if output_dir is not None else build_stem_output_dir(request.output_root, request.audio_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        manifest_path = output_dir / "stems_manifest_v36_13_3.json"
        engine = "unknown"
        if "demucs" in request.model_id.lower():
            engine = "demucs"
        elif "mdx" in request.model_id.lower():
            engine = "mdx"
        stem_files = {
            stem: str(output_dir / f"{stem}.wav")
            for stem in stems
            if (output_dir / f"{stem}.wav").exists()
        }

        data = {
            "version": "v36.13.3-mdx-audio-separator",
            "engine": engine,
            "note": "Contiene stems reales por backend. Soporta Demucs y MDXNet en carpetas separadas.",
            "source": str(request.audio_path),
            "model_id": request.model_id,
            "mode": request.mode.value,
            "options": request.options or {},
            "stems": stems,
            "stem_files": stem_files,
            "created_at": time.time(),
        }
        manifest_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

        return StemJobResult(
            output_dir=str(output_dir),
            stems=stems,
            manifest_path=str(manifest_path),
        )
