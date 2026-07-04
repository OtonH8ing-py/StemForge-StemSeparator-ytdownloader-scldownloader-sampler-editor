"""
Backend Demucs.

Responsabilidades:
- localizar el Python correcto de Demucs en desarrollo, portable o instalación;
- comprobar PyTorch/CUDA sin bloquear la UI;
- construir el comando `python -m demucs ...`;
- normalizar la salida para que el mixer siempre encuentre los stems esperados.
"""

from __future__ import annotations

import os

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

from ...config import APP_BASE_PATH, APP_RUNTIME_PATH
from ...app_logger import (
    get_subprocess_creationflags,
    get_subprocess_startupinfo,
    log_to_file,
    run_subprocess_hidden,
)
from ...config import get_ffmpeg_executable
from ...portable_runtime import prepare_portable_venv
from ...task_manager import TaskJob
from ..stem_paths import build_stem_engine_output_dir
from ..stem_models import StemMode
from ..stem_service_types import StemJobRequestProtocol


def _build_demucs_subprocess_env() -> dict[str, str]:
    """Prepara PATH para que Demucs encuentre FFmpeg/FFprobe incluidos con StemForge."""
    env = os.environ.copy()
    bundled_bin = Path(APP_BASE_PATH) / "bin"
    path_parts = []
    if bundled_bin.exists():
        path_parts.append(str(bundled_bin))
        ffmpeg = bundled_bin / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        ffprobe = bundled_bin / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if ffmpeg.exists():
            env["FFMPEG_BINARY"] = str(ffmpeg)
            env["IMAGEIO_FFMPEG_EXE"] = str(ffmpeg)
        if ffprobe.exists():
            env["FFPROBE_BINARY"] = str(ffprobe)
    path_parts.append(env.get("PATH", ""))
    env["PATH"] = os.pathsep.join([p for p in path_parts if p])
    return env

@dataclass(frozen=True, slots=True)
class DemucsProbeResult:
    available: bool
    python_executable: str
    demucs_module: bool
    demucs_executable: str | None
    torch_available: bool
    cuda_available: bool
    torch_version: str | None
    torchaudio_version: str | None
    torchcodec_available: bool
    torchcodec_encoder_available: bool
    torchcodec_required: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class DemucsCommandPlan:
    command: list[str]
    output_dir: str
    model_name: str
    device: str


class DemucsBackend:
    """
    Adaptador entre StemService y Demucs.

    El probe completo valida instalación y dependencias; `probe_cuda_quick` se
    usa para activar/desactivar la casilla GPU de la UI sin importar Demucs ni
    torchaudio en el arranque.
    """

    DEFAULT_MODEL = "htdemucs"
    EXPECTED_FOUR_STEMS = ("vocals", "drums", "bass", "other")
    EXPECTED_VOCAL_INSTRUMENTAL = ("vocals", "instrumental")
    PROBE_CACHE_SECONDS = 300

    def __init__(self, python_executable: str | None = None):
        self.python_executable = python_executable or sys.executable
        self._last_probe: DemucsProbeResult | None = None
        self._last_probe_at = 0.0
        self._probe_lock = threading.Lock()

    def _candidate_pythons(self) -> list[str]:
        prepare_portable_venv(".venv_demucs")
        roots = []
        try:
            roots.append(Path.cwd())
        except Exception:
            pass
        roots.append(Path(APP_RUNTIME_PATH))
        roots.append(Path(APP_BASE_PATH))
        try:
            roots.append(Path(__file__).resolve().parents[3])
        except Exception:
            pass
        candidates = []
        for root in roots:
            for rel in (
                Path(".venv_demucs") / "Scripts" / "python.exe",
                Path("venv_demucs") / "Scripts" / "python.exe",
                Path(".venv_demucs") / "bin" / "python",
                Path("venv_demucs") / "bin" / "python",
            ):
                p = root / rel
                if p.exists():
                    candidates.append(str(p))
        candidates.append(self.python_executable)
        exe = shutil.which("demucs")
        if exe:
            candidates.append(exe)
        seen = set()
        out = []
        for c in candidates:
            k = str(c).lower()
            if k not in seen:
                seen.add(k)
                out.append(str(c))
        return out

    def probe(self, *, force: bool = False) -> DemucsProbeResult:
        if (
            not force
            and self._last_probe is not None
            and time.monotonic() - self._last_probe_at < self.PROBE_CACHE_SECONDS
        ):
            return self._last_probe

        with self._probe_lock:
            if (
                not force
                and self._last_probe is not None
                and time.monotonic() - self._last_probe_at < self.PROBE_CACHE_SECONDS
            ):
                return self._last_probe

            results = []
            for candidate in self._candidate_pythons():
                r = self._probe_candidate(candidate)
                results.append(r)
                if r.available and r.torch_available and self._probe_can_save(r):
                    self._last_probe = r
                    break
            else:
                self._last_probe = next(
                    (r for r in results if r.available),
                    results[0]
                    if results
                    else self._probe_candidate(self.python_executable),
                )
            self._last_probe_at = time.monotonic()

        r = self._last_probe
        log_to_file(
            f"[DEMUCS] selected python={r.python_executable} available={r.available} torch={r.torch_available} torch_ver={r.torch_version} torchaudio={r.torchaudio_version} cuda={r.cuda_available} torchcodec_required={r.torchcodec_required} torchcodec={r.torchcodec_available} encoder={r.torchcodec_encoder_available} error={r.error}"
        )
        return r

    def _probe_candidate(self, candidate: str) -> DemucsProbeResult:
        demucs_module = False
        torch_available = False
        cuda_available = False
        torch_version = None
        torchaudio_version = None
        torchcodec_available = False
        torchcodec_encoder_available = False
        error = None
        demucs_executable = None
        is_exe_demucs = Path(candidate).name.lower() in ("demucs.exe", "demucs")
        try:
            if is_exe_demucs:
                completed = subprocess.run(
                    [candidate, "--help"],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    creationflags=get_subprocess_creationflags(),
                    startupinfo=get_subprocess_startupinfo(),
                )
                demucs_module = completed.returncode == 0
                demucs_executable = candidate
                output = (completed.stdout or "") + "\n" + (completed.stderr or "")
                error = None if completed.returncode == 0 else output.strip()
            else:
                code = (
                    "import importlib.util\n"
                    "print('demucs=' + str(importlib.util.find_spec('demucs') is not None))\n"
                    "try:\n import torch\n print('torch=True')\n print('torch_version=' + str(torch.__version__))\n print('cuda=' + str(torch.cuda.is_available()))\n print('cuda_devices=' + str(torch.cuda.device_count() if torch.cuda.is_available() else 0))\n print('cuda_name=' + str(torch.cuda.get_device_name(0) if torch.cuda.is_available() and torch.cuda.device_count() > 0 else '-'))\nexcept Exception as e:\n print('torch=False')\n print('cuda=False')\n print('torch_error=' + str(e))\n"
                    "try:\n import torchaudio\n print('torchaudio_version=' + str(torchaudio.__version__))\nexcept Exception as e:\n print('torchaudio_version=')\n print('torchaudio_error=' + str(e))\n"
                    "print('torchcodec=' + str(importlib.util.find_spec('torchcodec') is not None))\n"
                    "try:\n from torchcodec.encoders import AudioEncoder\n print('torchcodec_encoder=True')\nexcept Exception as e:\n print('torchcodec_encoder=False')\n print('torchcodec_error=' + str(e))\n"
                )
                completed = subprocess.run(
                    [candidate, "-c", code],
                    capture_output=True,
                    text=True,
                    timeout=90,
                    creationflags=get_subprocess_creationflags(),
                    startupinfo=get_subprocess_startupinfo(),
                )
                output = (completed.stdout or "") + "\n" + (completed.stderr or "")
                demucs_module = "demucs=True" in output
                torch_available = "torch=True" in output
                cuda_line = False
                cuda_devices = 0
                torchcodec_available = "torchcodec=True" in output
                torchcodec_encoder_available = "torchcodec_encoder=True" in output
                for line in output.splitlines():
                    if line.strip() == "cuda=True":
                        cuda_line = True
                    elif line.startswith("cuda_devices="):
                        try:
                            cuda_devices = int(line.split("=", 1)[1].strip() or "0")
                        except Exception:
                            cuda_devices = 0
                    elif line.startswith("torch_version="):
                        torch_version = line.split("=", 1)[1].strip() or None
                    elif line.startswith("torchaudio_version="):
                        torchaudio_version = line.split("=", 1)[1].strip() or None
                    elif line.startswith("torch_error=") and not torch_available:
                        error = line.split("=", 1)[1].strip() or error
                    elif (
                        line.startswith("torchcodec_error=")
                        and not torchcodec_encoder_available
                        and not error
                    ):
                        error = line.split("=", 1)[1].strip() or error
                cuda_available = cuda_line and cuda_devices > 0
                if completed.returncode != 0:
                    error = output.strip() or f"probe returncode={completed.returncode}"
        except Exception as exc:
            error = str(exc)
        required = self._torchcodec_required_for_torchaudio(torchaudio_version)
        return DemucsProbeResult(
            demucs_module or bool(demucs_executable),
            candidate,
            demucs_module,
            demucs_executable,
            torch_available or is_exe_demucs,
            cuda_available,
            torch_version,
            torchaudio_version,
            torchcodec_available,
            torchcodec_encoder_available,
            required,
            error,
        )

    @staticmethod
    def _torchcodec_required_for_torchaudio(version: str | None) -> bool:
        if not version:
            return False
        clean = version.split("+", 1)[0]
        parts = clean.split(".")
        try:
            major = int(parts[0])
            minor = int(parts[1])
        except Exception:
            return False
        return (major, minor) >= (2, 8)

    def _probe_can_save(self, probe: DemucsProbeResult) -> bool:
        if not probe.available or not probe.torch_available:
            return False
        if probe.torchcodec_required and not probe.torchcodec_encoder_available:
            return False
        return True

    def probe_cuda_quick(self, *, force: bool = False) -> bool:
        """Comprueba CUDA para Demucs sin importar Demucs/torchaudio."""
        if (
            not force
            and self._last_probe is not None
            and time.monotonic() - self._last_probe_at < self.PROBE_CACHE_SECONDS
        ):
            return bool(self._last_probe.cuda_available)

        code = (
            "try:\n"
            " import torch\n"
            " cuda_ready = bool(torch.cuda.is_available())\n"
            " device_count = int(torch.cuda.device_count()) if cuda_ready else 0\n"
            " ok = cuda_ready and device_count > 0\n"
            " name = torch.cuda.get_device_name(0) if ok else '-'\n"
            " print('cuda=' + str(ok))\n"
            " print('cuda_devices=' + str(device_count))\n"
            " print('cuda_name=' + str(name))\n"
            "except Exception as e:\n"
            " print('cuda=False')\n"
            " print('cuda_error=' + str(e))\n"
        )
        for candidate in self._candidate_pythons():
            if Path(candidate).name.lower() in ("demucs.exe", "demucs"):
                continue
            try:
                completed = subprocess.run(
                    [candidate, "-c", code],
                    capture_output=True,
                    text=True,
                    timeout=45,
                    creationflags=get_subprocess_creationflags(),
                    startupinfo=get_subprocess_startupinfo(),
                )
                output = (completed.stdout or "") + "\n" + (completed.stderr or "")
                ok = completed.returncode == 0 and "cuda=True" in output
                log_to_file(
                    f"[DEMUCS] quick cuda python={candidate} ok={ok} output={output.strip()}"
                )
                if ok:
                    return True
            except Exception as exc:
                log_to_file(f"[DEMUCS] quick cuda error python={candidate}: {exc}")
        return False

    def build_command(
        self,
        *,
        audio_path: str,
        output_dir: str,
        model_name: str | None = None,
        device: str | None = None,
        mode: StemMode = StemMode.FOUR_STEMS,
        options: dict | None = None,
    ) -> DemucsCommandPlan:
        options = options or {}
        model = model_name or self.DEFAULT_MODEL
        probe = self._last_probe or self.probe()
        use_gpu = bool(options.get("gpu"))
        selected_device = device or (
            "cuda" if use_gpu and probe.cuda_available else "cpu"
        )
        base = [
            "-n",
            model,
            "-o",
            output_dir,
            "-d",
            selected_device,
            "--filename",
            "{stem}.{ext}",
        ]
        segment = options.get("segment")
        if segment:
            base += ["--segment", str(segment)]
        stem_choice = str(
            options.get("demucs_stem")
            or ("vocals" if mode == StemMode.VOCAL_INSTRUMENTAL else "all")
        ).lower()
        if mode == StemMode.VOCAL_INSTRUMENTAL:
            stem_choice = "vocals"
        if stem_choice != "all":
            base += ["--two-stems", stem_choice]
        base.append(audio_path)
        command = (
            [probe.demucs_executable, *base]
            if probe.demucs_executable
            else [probe.python_executable, "-m", "demucs", *base]
        )
        return DemucsCommandPlan(command, output_dir, model, selected_device)

    def separate(self, job: TaskJob, request: StemJobRequestProtocol):
        probe = self.probe()
        if not probe.available:
            raise RuntimeError(
                "Demucs no está instalado. Crea .venv_demucs o instala Demucs en el entorno actual."
            )
        if not probe.torch_available:
            raise RuntimeError("PyTorch no está disponible en el entorno Demucs.")
        if probe.torchcodec_required and not probe.torchcodec_encoder_available:
            raise RuntimeError(
                "Este entorno usa torchaudio moderno y necesita TorchCodec funcional para guardar WAV. Recomendado: crear .venv_demucs con Python 3.11 + torch/torchaudio 2.1.2."
            )
        options = request.options or {}
        input_audio = self._prepare_input_audio(request.audio_path, options)
        output_dir = build_stem_engine_output_dir(
            request.output_root, request.audio_path, "Demucs"
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        plan = self.build_command(
            audio_path=input_audio,
            output_dir=str(output_dir),
            model_name=self.DEFAULT_MODEL,
            mode=request.mode,
            options=options,
        )
        log_to_file(
            "[DEMUCS] command="
            + " ".join(f'"{p}"' if " " in p else p for p in plan.command)
        )
        job.set_progress(3, "Lanzando Demucs")
        start = time.perf_counter()
        env = self._subprocess_env()
        process = subprocess.Popen(
            plan.command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            creationflags=get_subprocess_creationflags(),
            startupinfo=get_subprocess_startupinfo(),
            env=env,
        )
        last_progress = 3.0
        last_bump = time.perf_counter()
        try:
            assert process.stdout is not None
            for raw_line in process.stdout:
                line = raw_line.strip()
                if line:
                    log_to_file(f"[DEMUCS] {line}")
                    match = re.search(r"(\d{1,3})%\|", line)
                    if match:
                        demucs_percent = max(0, min(100, int(match.group(1))))
                        mapped_progress = min(94.0, 4.0 + demucs_percent * 0.90)
                        if mapped_progress > last_progress:
                            last_progress = mapped_progress
                            job.set_progress(last_progress, "Separando stems con Demucs")
                if job.should_cancel():
                    try:
                        process.terminate()
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        try:
                            process.kill()
                            process.wait(timeout=5)
                        except Exception:
                            pass
                    except Exception:
                        pass
                    raise RuntimeError("Separación cancelada")
                now = time.perf_counter()
                if now - last_bump > 2.5 and last_progress < 88:
                    last_progress = min(88.0, last_progress + 1.0)
                    job.set_progress(last_progress, "Separando stems con Demucs")
                    last_bump = now
            return_code = process.wait()
        finally:
            try:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            except Exception:
                pass
        if return_code != 0:
            raise RuntimeError(f"Demucs terminó con error. Código: {return_code}")
        job.set_progress(95, "Demucs finalizado. Preparando stems")
        job.set_progress(96, "Localizando stems generados")
        stems = self._normalize_outputs(output_dir, request.mode, options)
        if not stems:
            raise RuntimeError(
                "Demucs terminó, pero no se encontraron stems WAV en la carpeta de salida."
            )
        job.set_progress(99, "Preparando resultado")
        from ..stem_service import StemService

        result = StemService.write_manifest(request, stems, output_dir=output_dir)
        elapsed = time.perf_counter() - start
        log_to_file(
            f"[DEMUCS] done elapsed={elapsed:.2f}s output={output_dir} stems={','.join(stems)}"
        )
        return result

    def _prepare_input_audio(self, audio_path: str, options: dict) -> str:
        if not options.get("sample_mode"):
            return audio_path
        sample_dir = Path(APP_RUNTIME_PATH) / "temp" / "stem_samples"
        sample_dir.mkdir(parents=True, exist_ok=True)
        target = sample_dir / f"{Path(audio_path).stem}_demucs_30s.wav"
        cmd = [
            get_ffmpeg_executable(),
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            audio_path,
            "-t",
            "30",
            "-vn",
            "-acodec",
            "pcm_s16le",
            str(target),
        ]
        completed = run_subprocess_hidden(cmd, timeout=120)
        if completed.returncode == 0 and target.exists():
            return str(target)
        return audio_path

    def _subprocess_env(self) -> dict[str, str]:
        env = _build_demucs_subprocess_env()
        for root in (Path(APP_RUNTIME_PATH), Path(APP_BASE_PATH)):
            torch_home = root / "models" / "demucs"
            checkpoints = torch_home / "hub" / "checkpoints"
            if checkpoints.exists():
                env["TORCH_HOME"] = str(torch_home)
                log_to_file(f"[DEMUCS] TORCH_HOME={torch_home}")
                break
        return env

    def _normalize_outputs(
        self,
        output_dir: Path,
        mode: StemMode = StemMode.FOUR_STEMS,
        options: dict | None = None,
    ) -> list[str]:
        options = options or {}
        stem_choice = str(
            options.get("demucs_stem")
            or ("vocals" if mode == StemMode.VOCAL_INSTRUMENTAL else "all")
        ).lower()
        only = str(options.get("demucs_output") or "both").lower()
        if mode == StemMode.VOCAL_INSTRUMENTAL or stem_choice == "vocals":
            expected = ("vocals", "instrumental")
            aliases = {
                "vocals": ("vocals",),
                "instrumental": (
                    "instrumental",
                    "no_vocals",
                    "no-vocals",
                    "accompaniment",
                ),
            }
        else:
            if stem_choice == "all":
                expected = self.EXPECTED_FOUR_STEMS
                aliases = {stem: (stem,) for stem in expected}
            else:
                secondary = f"no_{stem_choice}"
                expected = (stem_choice, secondary)
                aliases = {
                    stem_choice: (stem_choice,),
                    secondary: (secondary, f"no-{stem_choice}"),
                }

        if only == "primary":
            expected = (stem_choice if stem_choice != "all" else "vocals",)
        elif only == "secondary":
            if stem_choice == "vocals":
                expected = ("instrumental",)
            elif stem_choice != "all":
                expected = (f"no_{stem_choice}",)

        found: dict[str, Path] = {}
        for stem in expected:
            for alias in aliases.get(stem, (stem,)):
                candidates = sorted(
                    output_dir.rglob(f"{alias}.wav"), key=lambda p: len(str(p))
                )
                if candidates:
                    found[stem] = candidates[0]
                    break

        normalized: list[str] = []
        for stem, source in found.items():
            target = output_dir / f"{stem}.wav"
            try:
                if source.resolve() != target.resolve():
                    shutil.copy2(source, target)
            except Exception:
                if str(source) != str(target):
                    shutil.copy2(source, target)
            if target.exists() and target.stat().st_size > 44:
                normalized.append(stem)
        return normalized
