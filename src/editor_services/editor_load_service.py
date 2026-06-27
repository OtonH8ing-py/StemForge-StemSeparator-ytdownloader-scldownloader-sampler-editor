from __future__ import annotations

from dataclasses import dataclass
import time

from ..app_logger import log_to_file
from ..app_cache import (
    ensure_preview_wav,
    get_audio_duration_fast,
    load_waveform_cache,
    save_waveform_cache,
    load_colored_waveform_cache,
    save_colored_waveform_cache,
)
from .waveform_service import build_waveform_values
from .colored_waveform_service import (
    COLORED_WAVEFORM_VERSION,
    build_colored_waveform_values,
)

EDITOR_COLORED_WAVEFORM_BARS = 4096


@dataclass(slots=True)
class EditorLoadResult:
    file_path: str
    preview_wav: str
    duration: float
    waveform_values: list[float]
    colored_waveform_values: list[dict]
    elapsed: float
    generated_preview: bool
    waveform_generated: bool
    colored_waveform_generated: bool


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
        colored_waveform_values = load_colored_waveform_cache(
            file_path,
            bars=EDITOR_COLORED_WAVEFORM_BARS,
            version=COLORED_WAVEFORM_VERSION,
        )
        waveform_generated = False
        colored_waveform_generated = False

        if waveform_values is not None:
            log_to_file(
                f"[EDITOR] waveform cache hit in {time.perf_counter() - waveform_start:.2f}s"
            )

        colored_start = time.perf_counter()
        if colored_waveform_values is None:
            colored_waveform_values = build_colored_waveform_values(
                preview_wav,
                bars=EDITOR_COLORED_WAVEFORM_BARS,
            )
            save_colored_waveform_cache(
                file_path,
                colored_waveform_values,
                bars=EDITOR_COLORED_WAVEFORM_BARS,
                version=COLORED_WAVEFORM_VERSION,
            )
            colored_waveform_generated = True
            log_to_file(
                f"[EDITOR] colored waveform generated in {time.perf_counter() - colored_start:.2f}s"
            )
        else:
            log_to_file(
                f"[EDITOR] colored waveform cache hit in {time.perf_counter() - colored_start:.2f}s"
            )

        if waveform_values is None and not colored_waveform_values:
            waveform_values = build_waveform_values(preview_wav)
            save_waveform_cache(file_path, waveform_values)
            waveform_generated = True
            log_to_file(
                f"[EDITOR] fallback waveform generated in {time.perf_counter() - waveform_start:.2f}s"
            )

        return EditorLoadResult(
            file_path=file_path,
            preview_wav=preview_wav,
            duration=duration,
            waveform_values=waveform_values or [],
            colored_waveform_values=colored_waveform_values or [],
            elapsed=time.perf_counter() - start,
            generated_preview=generated_preview,
            waveform_generated=waveform_generated,
            colored_waveform_generated=colored_waveform_generated,
        )
