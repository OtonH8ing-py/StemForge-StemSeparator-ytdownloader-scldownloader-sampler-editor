from __future__ import annotations

from dataclasses import dataclass
import time

from ..app_logger import log_to_file
from ..app_cache import (
    ensure_preview_wav,
    get_audio_duration_fast,
    load_waveform_cache,
    save_waveform_cache,
)
from .waveform_service import build_waveform_values


@dataclass(slots=True)
class EditorLoadResult:
    file_path: str
    preview_wav: str
    duration: float
    waveform_values: list[float]
    elapsed: float
    generated_preview: bool
    waveform_generated: bool


class EditorLoadService:
    """
    Servicio de carga del editor.

    Responsabilidades:
    - generar/recuperar preview WAV;
    - calcular duración rápida;
    - cargar/generar cache de waveform;
    - devolver un resultado limpio a la UI.

    No toca Tkinter, CustomTkinter ni pygame.
    """

    def load(self, file_path: str) -> EditorLoadResult:
        start = time.perf_counter()
        log_to_file(f"[EDITOR] preparing preview file={file_path}")

        preview_wav, generated_preview = ensure_preview_wav(file_path)
        duration = get_audio_duration_fast(preview_wav)

        waveform_start = time.perf_counter()
        waveform_values = load_waveform_cache(file_path)
        waveform_generated = False

        if waveform_values is None:
            waveform_values = build_waveform_values(preview_wav)
            save_waveform_cache(file_path, waveform_values)
            waveform_generated = True
            log_to_file(
                f"[EDITOR] waveform generated in {time.perf_counter() - waveform_start:.2f}s"
            )
        else:
            log_to_file(
                f"[EDITOR] waveform cache hit in {time.perf_counter() - waveform_start:.2f}s"
            )

        return EditorLoadResult(
            file_path=file_path,
            preview_wav=preview_wav,
            duration=duration,
            waveform_values=waveform_values or [],
            elapsed=time.perf_counter() - start,
            generated_preview=generated_preview,
            waveform_generated=waveform_generated,
        )
