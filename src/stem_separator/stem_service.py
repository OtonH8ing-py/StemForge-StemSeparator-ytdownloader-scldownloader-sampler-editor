from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import time

from ..app_logger import log_to_file
from ..task_manager import TaskManager, TaskJob
from .stem_models import StemMode, StemModelRegistry
from .stem_paths import build_stem_output_dir
from .backends.mock_backend import MockStemBackend
from .backends.demucs_backend import DemucsBackend, DemucsProbeResult


@dataclass(frozen=True, slots=True)
class StemJobRequest:
    audio_path: str
    output_root: str
    model_id: str
    mode: StemMode


@dataclass(frozen=True, slots=True)
class StemJobResult:
    output_dir: str
    stems: list[str]
    manifest_path: str


class StemService:
    """
    Servicio central de separación de stems.

    v36.0:
    - Solo backend mock.
    - Usa TaskManager para validar flujo sin bloquear UI.
    - No instala ni ejecuta modelos pesados todavía.
    """

    def __init__(self, task_manager: TaskManager):
        self.task_manager = task_manager
        self.models = StemModelRegistry()
        self.backends = {
            "mock": MockStemBackend(),
            "demucs": DemucsBackend(),
        }


    def probe_demucs(self) -> DemucsProbeResult:
        backend = self.backends.get("demucs")
        if not isinstance(backend, DemucsBackend):
            raise RuntimeError("Backend Demucs no está registrado")
        return backend.probe()

    def demucs_status_line(self) -> str:
        try:
            probe = self.probe_demucs()
        except Exception as exc:
            return f"Demucs: error al comprobar instalación · {exc}"

        torch = "OK" if probe.torch_available else "no detectado"
        device = "CUDA/GPU" if probe.cuda_available else "CPU"
        source = "módulo Python" if probe.demucs_module else "ejecutable"
        py_name = "venv_demucs" if ".venv_demucs" in str(probe.python_executable).lower() else "venv app"

        if not probe.available:
            return f"Demucs: no instalado · PyTorch: {torch}"

        if getattr(probe, "torchcodec_required", False):
            torchcodec = "OK" if getattr(probe, "torchcodec_encoder_available", False) else "falta"
            return f"Demucs: detectado ({source}) · {py_name} · PyTorch: {torch} · TorchCodec: {torchcodec} · dispositivo: {device}"

        ta = getattr(probe, "torchaudio_version", None) or "?"
        return f"Demucs: detectado ({source}) · {py_name} · PyTorch: {torch} · torchaudio: {ta} · dispositivo: {device}"

    def available_models(self):
        return self.models.all()

    def submit(self, request: StemJobRequest) -> TaskJob:
        model = self.models.get(request.model_id)
        if model is None:
            raise ValueError(f"Modelo no encontrado: {request.model_id}")
        # Demo/mock está siempre disponible.
        # Demucs se deja seleccionar aunque el registro ponga installed=False:
        # el backend hace probe real de .venv_demucs/.venv app y muestra error claro si falta.
        if not model.installed and model.backend != "demucs":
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

    def build_request(self, audio_path: str, output_root: str, model_id: str) -> StemJobRequest:
        model = self.models.get(model_id)
        if model is None:
            raise ValueError(f"Modelo no encontrado: {model_id}")
        return StemJobRequest(
            audio_path=audio_path,
            output_root=output_root,
            model_id=model_id,
            mode=model.mode,
        )

    @staticmethod
    def write_manifest(request: StemJobRequest, stems: list[str]) -> StemJobResult:
        output_dir = build_stem_output_dir(request.output_root, request.audio_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        manifest_path = output_dir / "stems_manifest_v36_0.json"
        engine = "demucs" if "demucs" in request.model_id.lower() else "mock"
        stem_files = {
            stem: str(output_dir / f"{stem}.wav")
            for stem in stems
            if (output_dir / f"{stem}.wav").exists()
        }

        data = {
            "version": "v36.10-real-stem-waveforms",
            "engine": engine,
            "note": "Contiene stems reales si engine=demucs; mock si se usa modo demo.",
            "source": str(request.audio_path),
            "model_id": request.model_id,
            "mode": request.mode.value,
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
