from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CachePolicy:
    """
    Política base de caché.

    v35.16:
    - La limpieza automática agresiva sigue desactivada por defecto.
    - Solo se permite limpieza segura de temporales al arrancar.
    - Se dejan límites preparados para previews/análisis/waveforms/stems.
    """

    max_total_bytes: int = 8 * 1024 * 1024 * 1024       # 8 GB
    max_preview_bytes: int = 3 * 1024 * 1024 * 1024     # 3 GB
    max_analysis_bytes: int = 1 * 1024 * 1024 * 1024    # 1 GB
    max_waveform_bytes: int = 512 * 1024 * 1024         # 512 MB
    max_stems_bytes: int = 4 * 1024 * 1024 * 1024       # 4 GB futuro
    min_free_disk_bytes: int = 2 * 1024 * 1024 * 1024   # 2 GB libres mínimos

    # Seguridad:
    # - aggressive auto cleanup queda apagado.
    # - tmp cleanup sí es seguro porque solo borra temporales propios.
    auto_cleanup_enabled: bool = False
    auto_temp_cleanup_enabled: bool = True

    # Límite para limpieza manual por categoría en una sola pasada.
    max_cleanup_batch_bytes: int = 512 * 1024 * 1024    # 512 MB
