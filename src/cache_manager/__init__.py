"""
Cache Manager.

Base profesional para organizar y controlar la caché de la aplicación:
- previews;
- analysis_audio;
- waveforms;
- stems futuro.

v35.16 añade mantenimiento seguro y planes de limpieza.
"""
from .cache_paths import CachePaths, build_cache_paths
from .cache_policy import CachePolicy
from .cache_manager import CacheManager, CacheStats, CacheItem, CacheCleanupPlan

__all__ = [
    "CachePaths",
    "build_cache_paths",
    "CachePolicy",
    "CacheManager",
    "CacheStats",
    "CacheItem",
    "CacheCleanupPlan",
]
