"""
Backend MDXNet mediante audio-separator.

Este módulo mantiene aislada la integración con el entorno MDX: localiza modelos,
comprueba ONNX Runtime/CUDA, prepara opciones de separación y ejecuta el proceso
en un subproceso oculto para que la interfaz no se bloquee.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import threading
import time

from ...app_logger import (
    get_subprocess_creationflags,
    get_subprocess_startupinfo,
    log_to_file,
    run_subprocess_hidden,
)
from ...config import APP_BASE_PATH, APP_RUNTIME_PATH, get_ffmpeg_executable, get_mdx_models_dir
from ...portable_runtime import prepare_portable_venv
from ...task_manager import TaskJob
from ..stem_paths import build_stem_engine_output_dir
from ..stem_service_types import StemJobRequestProtocol


SUPPORTED_MODEL_EXTENSIONS = (".onnx", ".ckpt", ".pth", ".safetensors")

# Small MDX model-data subset. With audio-separator we cannot apply every
# internal value, but it is still useful for model recognition, logs and
# future parity work.
MDX_MODEL_PROFILES = {
    "77d07b2667ddf05b9e3175941b4454a0": {
        "name": "MDX compatible vocals model",
        "compensate": 1.021,
        "mdx_dim_f_set": 3072,
        "mdx_dim_t_set": 8,
        "mdx_n_fft_scale_set": 7680,
        "primary_stem": "Vocals",
    },
}



def _build_mdx_subprocess_env() -> dict[str, str]:
    """Prepara PATH para que audio-separator encuentre FFmpeg/FFprobe incluidos con StemForge."""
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
class MDXProbeResult:
    available: bool
    separator_executable: str | None
    models_dir: str
    model_files: list[str]
    selected_model: str | None
    device: str
    cuda_available: bool = False
    onnx_providers: tuple[str, ...] = ()
    error: str | None = None


class MDXBackend:
    """
    Adaptador entre StemService y la separación vocal/instrumental MDX.

    GPU real:
    - PyTorch debe detectar CUDA.
    - onnxruntime-gpu debe exponer CUDAExecutionProvider.
    - Si el usuario no marca GPU, ocultamos CUDA al subprocess para forzar CPU.

    La UI no necesita conocer estos detalles; solo consulta si el backend está
    listo, qué modelos hay y si GPU está disponible.
    """

    EXPECTED_STEMS = ("vocals", "instrumental")
    PROBE_CACHE_SECONDS = 300

    def __init__(self, models_dir: str | None = None):
        self.models_dir = Path(models_dir or get_mdx_models_dir())
        self._last_probe: MDXProbeResult | None = None
        self._last_probe_at = 0.0
        self._probe_lock = threading.Lock()

    def _candidate_separator_executables(self) -> list[Path]:
        prepare_portable_venv(".venv_mdx")
        roots: list[Path] = []
        try:
            roots.append(Path.cwd())
        except Exception:
            pass
        roots.extend([Path(APP_RUNTIME_PATH), Path(APP_BASE_PATH)])
        try:
            roots.append(Path(__file__).resolve().parents[3])
        except Exception:
            pass

        candidates: list[Path] = []
        for root in roots:
            candidates.extend(
                [
                    root / ".venv_mdx" / "Scripts" / "python.exe",
                    root / "venv_mdx" / "Scripts" / "python.exe",
                    root / ".venv_mdx" / "Scripts" / "audio-separator.exe",
                    root / "venv_mdx" / "Scripts" / "audio-separator.exe",
                    root / ".venv_mdx" / "bin" / "python",
                    root / "venv_mdx" / "bin" / "python",
                    root / ".venv_mdx" / "bin" / "audio-separator",
                    root / "venv_mdx" / "bin" / "audio-separator",
                ]
            )

        exe = shutil.which("audio-separator")
        if exe:
            candidates.append(Path(exe))

        seen: set[str] = set()
        out: list[Path] = []
        for candidate in candidates:
            key = str(candidate).lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(candidate)
        return out

    def _separator_executable(self) -> str | None:
        for candidate in self._candidate_separator_executables():
            if candidate.exists():
                return str(candidate)
        return None

    def _probe_separator_environment(self, separator_executable: str | None) -> tuple[bool, str | None, bool, tuple[str, ...]]:
        if not separator_executable:
            return False, "No se encontro el entorno .venv_mdx", False, ()

        executable_path = Path(separator_executable)
        executable_name = executable_path.name.lower()
        is_python_launcher = executable_name.startswith("python")
        python_name = "python.exe" if os.name == "nt" else "python"
        python = executable_path if is_python_launcher else executable_path.with_name(python_name)
        if not python.exists():
            return True, None, False, ()

        code = (
            "import importlib.util\n"
            "print('audio_separator=' + str(importlib.util.find_spec('audio_separator') is not None))\n"
            "try:\n"
            " import onnxruntime as ort\n"
            " print('onnxruntime=True')\n"
            " print('onnx_providers=' + '|'.join(ort.get_available_providers()))\n"
            "except Exception as e:\n"
            " print('onnxruntime=False')\n"
            " print('onnx_error=' + str(e))\n"
            "try:\n"
            " import torch\n"
            " cuda=bool(torch.cuda.is_available())\n"
            " print('torch_cuda=' + str(cuda))\n"
            " print('torch_device=' + (torch.cuda.get_device_name(0) if cuda else '-'))\n"
            "except Exception as e:\n"
            " print('torch_cuda=False')\n"
            " print('torch_error=' + str(e))\n"
        )
        try:
            completed = subprocess.run(
                [str(python), "-c", code],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=90,
                creationflags=get_subprocess_creationflags(),
                startupinfo=get_subprocess_startupinfo(),
            )
            output = (completed.stdout or "") + "\n" + (completed.stderr or "")
            if "audio_separator=True" not in output:
                return False, "audio-separator no esta importable en .venv_mdx", False, ()
            if "onnxruntime=True" not in output:
                return False, "onnxruntime/onnxruntime-gpu no esta instalado en .venv_mdx", False, ()

            providers: tuple[str, ...] = ()
            for line in output.splitlines():
                if line.startswith("onnx_providers="):
                    providers = tuple(part for part in line.split("=", 1)[1].split("|") if part)
                    break
            cuda_available = "CUDAExecutionProvider" in providers
            return True, None, cuda_available, providers
        except Exception as exc:
            return False, f"No se pudo comprobar .venv_mdx: {exc}", False, ()

    def _list_model_files(self) -> list[str]:
        if not self.models_dir.exists():
            return []
        files: list[Path] = []
        for ext in SUPPORTED_MODEL_EXTENSIONS:
            files.extend(self.models_dir.glob(f"*{ext}"))
        return [str(path) for path in sorted(files, key=lambda p: p.name.lower())]

    @staticmethod
    def _mdx_model_hash(path: Path) -> str | None:
        bytes_to_hash = 10000 * 1024
        try:
            file_size = path.stat().st_size
            with path.open("rb") as handle:
                if file_size >= bytes_to_hash:
                    handle.seek(file_size - bytes_to_hash, os.SEEK_SET)
                return hashlib.md5(handle.read()).hexdigest()
        except Exception:
            return None

    def _profile_for_model(self, model_path: str | None) -> tuple[str | None, dict | None]:
        if not model_path:
            return None, None
        model_hash = self._mdx_model_hash(Path(model_path))
        if not model_hash:
            return None, None
        return model_hash, MDX_MODEL_PROFILES.get(model_hash)

    @staticmethod
    def _display_model_name(_model_path: str | None) -> str:
        """Nombre neutro para UI/logs sin exponer nombres de origen del modelo."""
        return "modelo MDX compatible"

    def probe(self, *, force: bool = False) -> MDXProbeResult:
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

            error = None
            try:
                self.models_dir.mkdir(parents=True, exist_ok=True)
            except Exception as exc:
                error = f"No se pudo crear carpeta de modelos MDX: {exc}"

            separator = self._separator_executable()
            env_ok, env_error, cuda_available, onnx_providers = self._probe_separator_environment(separator)
            models = self._list_model_files()
            selected = models[0] if models else None

            if not separator:
                error = "No se encontro .venv_mdx/Scripts/python.exe"
            elif not env_ok:
                error = env_error
            elif not selected:
                error = f"No hay modelos MDX en {self.models_dir}"

            self._last_probe = MDXProbeResult(
                available=bool(separator and env_ok and selected),
                separator_executable=separator,
                models_dir=str(self.models_dir),
                model_files=models,
                selected_model=selected,
                device="CUDA/audio-separator" if cuda_available else "CPU/audio-separator",
                cuda_available=cuda_available,
                onnx_providers=onnx_providers,
                error=error,
            )
            self._last_probe_at = time.monotonic()

        result = self._last_probe
        log_to_file(
            "[MDX] probe "
            f"available={result.available} "
            f"separator={result.separator_executable or '-'} "
            f"models={len(result.model_files)} "
            f"selected={self._display_model_name(result.selected_model)} "
            f"cuda={result.cuda_available} "
            f"providers={','.join(result.onnx_providers) or '-'} "
            f"error={result.error or '-'}"
        )
        model_hash, mdx_profile = self._profile_for_model(result.selected_model)
        if model_hash:
            log_to_file(
                "[MDX] compatible_profile "
                f"hash={model_hash} "
                f"name={self._display_model_name(result.selected_model)} "
                f"primary={(mdx_profile or {}).get('primary_stem', '-') if mdx_profile else '-'} "
                f"compensate={(mdx_profile or {}).get('compensate', '-') if mdx_profile else '-'}"
            )
        return result

    def status_line(self, *, force: bool = False) -> str:
        probe = self.probe(force=force)
        if probe.available:
            device = "GPU lista" if probe.cuda_available else "CPU"
            return f"MDXNet: listo - {device} - {self._display_model_name(probe.selected_model)}"
        if not probe.separator_executable:
            return "MDXNet: falta entorno .venv_mdx"
        if probe.error and "onnx" in probe.error.lower():
            return "MDXNet: falta onnxruntime-gpu/onnxruntime en .venv_mdx"
        return f"MDXNet: falta modelo - carpeta: {probe.models_dir}"

    def _build_command(self, probe: MDXProbeResult, audio_path: str, output_dir: Path, options: dict | None = None) -> list[str]:
        assert probe.separator_executable
        assert probe.selected_model
        options = options or {}
        executable = Path(probe.separator_executable)
        launcher = (
            [str(executable), "-c", "from audio_separator.utils.cli import main; main()"]
            if executable.name.lower().startswith("python")
            else [str(executable)]
        )
        command = [
            *launcher,
            str(audio_path),
            "--model_file_dir",
            str(self.models_dir),
            "-m",
            Path(probe.selected_model).name,
            "--output_dir",
            str(output_dir),
            "--output_format",
            "WAV",
            "--normalization",
            str(options.get("mdx_normalization") if options.get("mdx_normalization") is not None else "0.9"),
            "--mdx_segment_size",
            str(options.get("mdx_segment_size") or "256"),
            "--mdx_overlap",
            str(options.get("mdx_overlap") or "0.25"),
            "--mdx_batch_size",
            str(options.get("mdx_batch_size") or "1"),
        ]
        single_stem = options.get("mdx_single_stem")
        if single_stem in ("Instrumental", "Vocals"):
            command.extend(["--single_stem", str(single_stem)])
        if options.get("mdx_denoise"):
            command.append("--mdx_enable_denoise")
        if options.get("mdx_invert_spect"):
            command.append("--invert_spect")
        if options.get("gpu"):
            command.append("--use_autocast")
        return command

    def _subprocess_env(self, options: dict) -> dict[str, str]:
        env = _build_mdx_subprocess_env()
        executable = self._separator_executable()
        if executable:
            venv_dir = Path(executable).resolve().parents[1]
            torch_lib = venv_dir / "Lib" / "site-packages" / "torch" / "lib"
            if torch_lib.exists():
                env["PATH"] = str(torch_lib) + os.pathsep + env.get("PATH", "")
        if not options.get("gpu"):
            env["CUDA_VISIBLE_DEVICES"] = "-1"
            env["ORT_DISABLE_TENSORRT"] = "1"
        return env

    @staticmethod
    def _stem_from_name(path: Path) -> str | None:
        name = path.stem.lower()
        if "instrumental" in name or "no_vocals" in name or "no-vocals" in name or "karaoke" in name:
            return "instrumental"
        if "vocal" in name or "voice" in name or "vox" in name:
            return "vocals"
        return None

    def _normalize_outputs(self, output_dir: Path) -> list[str]:
        wavs = sorted(output_dir.rglob("*.wav"), key=lambda p: len(str(p)))
        found: dict[str, Path] = {}
        for wav in wavs:
            stem = self._stem_from_name(wav)
            if stem and stem not in found:
                found[stem] = wav

        normalized: list[str] = []
        for stem in self.EXPECTED_STEMS:
            source = found.get(stem)
            if not source:
                continue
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

    def _prepare_input_audio(self, audio_path: str, options: dict) -> str:
        if not options.get("sample_mode"):
            return audio_path
        sample_dir = Path(APP_RUNTIME_PATH) / "temp" / "stem_samples"
        sample_dir.mkdir(parents=True, exist_ok=True)
        target = sample_dir / f"{Path(audio_path).stem}_mdx_30s.wav"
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

    def separate(self, job: TaskJob, request: StemJobRequestProtocol):
        probe = self.probe()
        if not probe.separator_executable:
            raise RuntimeError("MDXNet necesita el entorno .venv_mdx con audio-separator instalado.")
        if not probe.selected_model:
            raise RuntimeError(f"MDXNet necesita un modelo en: {probe.models_dir}")

        options = request.options or {}
        if options.get("gpu") and not probe.cuda_available:
            raise RuntimeError("GPU conversion activado, pero MDXNet no detecta CUDAExecutionProvider en onnxruntime-gpu.")

        input_audio = self._prepare_input_audio(request.audio_path, options)
        output_dir = build_stem_engine_output_dir(request.output_root, request.audio_path, "MDXNet")
        output_dir.mkdir(parents=True, exist_ok=True)

        command = self._build_command(probe, input_audio, output_dir, options)
        log_to_file("[MDX] command=" + " ".join(f'"{p}"' if " " in str(p) else str(p) for p in command))
        log_to_file(f"[MDX] gpu_requested={bool(options.get('gpu'))} cuda_available={probe.cuda_available}")
        model_hash, mdx_profile = self._profile_for_model(probe.selected_model)
        if mdx_profile:
            log_to_file(
                "[MDX] compatible profile active "
                f"model={mdx_profile.get('name')} "
                f"hash={model_hash} "
                f"primary={mdx_profile.get('primary_stem')} "
                f"compensate_reference={mdx_profile.get('compensate')} "
                f"denoise={bool(options.get('mdx_denoise'))} "
                f"invert_spect={bool(options.get('mdx_invert_spect'))} "
                f"batch={options.get('mdx_batch_size') or 1}"
            )

        job.set_progress(3, "Lanzando MDXNet")
        start = time.perf_counter()
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            creationflags=get_subprocess_creationflags(),
            startupinfo=get_subprocess_startupinfo(),
            env=self._subprocess_env(options),
        )

        last_progress = 8.0
        last_bump = time.perf_counter()
        try:
            assert process.stdout is not None
            for raw_line in process.stdout:
                line = raw_line.strip()
                if line:
                    log_to_file(f"[MDX] {line}")
                if job.should_cancel():
                    try:
                        process.terminate()
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                    raise RuntimeError("Separacion MDXNet cancelada")

                now = time.perf_counter()
                if now - last_bump > 1.0 and last_progress < 95:
                    last_progress = min(95.0, last_progress + 2.0)
                    job.set_progress(last_progress, "Separando voz/instrumental con MDXNet")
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
            raise RuntimeError(f"MDXNet termino con error. Codigo: {return_code}")

        job.set_progress(96, "Localizando stems MDXNet")
        stems = self._normalize_outputs(output_dir)
        if not stems:
            raise RuntimeError("MDXNet termino, pero no se encontraron vocals/instrumental WAV.")

        job.set_progress(99, "Preparando resultado")
        from ..stem_service import StemService

        result = StemService.write_manifest(request, stems, output_dir=output_dir)
        elapsed = time.perf_counter() - start
        log_to_file(f"[MDX] done elapsed={elapsed:.2f}s output={output_dir} stems={','.join(stems)}")
        return result
