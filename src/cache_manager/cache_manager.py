from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import time

from ..app_logger import log_to_file
from ..perf_logger import perf_log
from .cache_paths import CachePaths
from .cache_policy import CachePolicy


@dataclass(slots=True)
class CacheStats:
    total_bytes: int = 0
    preview_bytes: int = 0
    analysis_bytes: int = 0
    waveform_bytes: int = 0
    stems_bytes: int = 0
    temp_bytes: int = 0
    file_count: int = 0


@dataclass(frozen=True, slots=True)
class CacheItem:
    path: Path
    size: int
    modified_at: float


@dataclass(slots=True)
class CacheCleanupPlan:
    category: str
    target_bytes: int
    removable_bytes: int
    file_count: int
    dry_run: bool = True


class CacheManager:
    """
    Capa central para inspeccionar y preparar la caché.

    v35.16:
    - Mantiene limpieza automática agresiva desactivada.
    - Limpia temporales de forma segura si está activado.
    - Permite planificar limpieza manual por categoría usando archivos más antiguos.
    - No toca descargas del usuario, solo carpetas internas de AppData/cache.
    """

    SAFE_CATEGORIES = {
        "previews",
        "analysis_audio",
        "waveforms",
        "stems",
        "tmp",
    }

    def __init__(self, paths: CachePaths, policy: CachePolicy | None = None):
        self.paths = paths
        self.policy = policy or CachePolicy()

    def ensure_structure(self):
        for path in (
            self.paths.root,
            self.paths.previews,
            self.paths.analysis_audio,
            self.paths.waveforms,
            self.paths.stems,
            self.paths.temp,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def startup_maintenance(self) -> int:
        """
        Mantenimiento seguro de arranque.

        Solo borra temporales propios en cache/tmp si la política lo permite.
        No borra previews, análisis, waveforms ni stems automáticamente.
        """
        self.ensure_structure()
        removed = 0
        if self.policy.auto_temp_cleanup_enabled:
            removed = self.cleanup_temp()

        if self.needs_cleanup():
            log_to_file(
                "[CACHE_MANAGER] cleanup recommended: cache policy exceeded "
                "but aggressive auto cleanup is disabled"
            )

        return removed

    def scan(self) -> CacheStats:
        start = time.perf_counter()
        self.ensure_structure()

        stats = CacheStats()
        stats.preview_bytes, preview_count = self._folder_size(self.paths.previews)
        stats.analysis_bytes, analysis_count = self._folder_size(self.paths.analysis_audio)
        stats.waveform_bytes, waveform_count = self._folder_size(self.paths.waveforms)
        stats.stems_bytes, stems_count = self._folder_size(self.paths.stems)
        stats.temp_bytes, temp_count = self._folder_size(self.paths.temp)

        stats.total_bytes = (
            stats.preview_bytes
            + stats.analysis_bytes
            + stats.waveform_bytes
            + stats.stems_bytes
            + stats.temp_bytes
        )
        stats.file_count = preview_count + analysis_count + waveform_count + stems_count + temp_count

        perf_log(
            "cache.scan",
            elapsed=time.perf_counter() - start,
            total=stats.total_bytes,
            files=stats.file_count,
        )
        return stats

    def format_size(self, size_bytes: int) -> str:
        value = float(size_bytes)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                if unit == "B":
                    return f"{int(value)} {unit}"
                return f"{value:.1f} {unit}"
            value /= 1024
        return f"{size_bytes} B"

    def summary_line(self) -> str:
        stats = self.scan()
        return (
            f"Caché actual: {self.format_size(stats.total_bytes)} "
            f"(previews {self.format_size(stats.preview_bytes)}, "
            f"análisis {self.format_size(stats.analysis_bytes)}, "
            f"waveforms {self.format_size(stats.waveform_bytes)}, "
            f"stems {self.format_size(stats.stems_bytes)})"
        )

    def cleanup_temp(self) -> int:
        """
        Limpieza segura: solo borra temporales propios.
        No toca previews/análisis/waveforms/stems.
        """
        self.ensure_structure()
        removed = 0
        for path in sorted(self.paths.temp.rglob("*"), reverse=True):
            if path.is_file():
                try:
                    size = path.stat().st_size
                    path.unlink()
                    removed += size
                except Exception:
                    pass
            elif path.is_dir():
                try:
                    path.rmdir()
                except Exception:
                    pass

        log_to_file(f"[CACHE_MANAGER] temp cleanup removed={removed}")
        perf_log("cache.temp_cleanup", removed=removed)
        return removed

    def plan_cleanup(self, category: str, target_bytes: int | None = None) -> CacheCleanupPlan:
        """
        Devuelve un plan de limpieza, sin borrar.

        category: previews, analysis_audio, waveforms, stems o tmp.
        target_bytes: cuánto se intentaría liberar como máximo.
        """
        target = target_bytes or self.policy.max_cleanup_batch_bytes
        items = self.list_items(category)
        removable = 0
        count = 0

        for item in items:
            if removable >= target:
                break
            removable += item.size
            count += 1

        return CacheCleanupPlan(
            category=category,
            target_bytes=target,
            removable_bytes=removable,
            file_count=count,
            dry_run=True,
        )

    def cleanup_oldest(self, category: str, target_bytes: int | None = None, dry_run: bool = True) -> CacheCleanupPlan:
        """
        Limpieza manual segura por categoría.

        Borra los archivos más antiguos hasta alcanzar target_bytes.
        Por defecto dry_run=True para que sea seguro.
        """
        target = target_bytes or self.policy.max_cleanup_batch_bytes
        items = self.list_items(category)

        removable = 0
        count = 0

        for item in items:
            if removable >= target:
                break

            removable += item.size
            count += 1

            if not dry_run:
                try:
                    item.path.unlink()
                except Exception:
                    pass

        plan = CacheCleanupPlan(
            category=category,
            target_bytes=target,
            removable_bytes=removable,
            file_count=count,
            dry_run=dry_run,
        )

        log_to_file(
            f"[CACHE_MANAGER] cleanup_oldest category={category} dry_run={dry_run} "
            f"files={count} bytes={removable}"
        )
        perf_log("cache.cleanup_oldest", category=category, dry_run=dry_run, files=count, bytes=removable)
        return plan

    def list_items(self, category: str) -> list[CacheItem]:
        folder = self._category_folder(category)
        items: list[CacheItem] = []

        if not folder.exists():
            return items

        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            try:
                stat = path.stat()
                items.append(CacheItem(path=path, size=stat.st_size, modified_at=stat.st_mtime))
            except OSError:
                continue

        return sorted(items, key=lambda item: item.modified_at)

    def free_disk_bytes(self) -> int:
        usage = shutil.disk_usage(self.paths.root)
        return int(usage.free)

    def needs_cleanup(self) -> bool:
        stats = self.scan()
        if stats.total_bytes > self.policy.max_total_bytes:
            return True
        if stats.preview_bytes > self.policy.max_preview_bytes:
            return True
        if stats.analysis_bytes > self.policy.max_analysis_bytes:
            return True
        if stats.waveform_bytes > self.policy.max_waveform_bytes:
            return True
        if stats.stems_bytes > self.policy.max_stems_bytes:
            return True
        if self.free_disk_bytes() < self.policy.min_free_disk_bytes:
            return True
        return False

    def _category_folder(self, category: str) -> Path:
        normalized = category.strip().lower()
        if normalized not in self.SAFE_CATEGORIES:
            raise ValueError(f"Categoría de caché no permitida: {category}")

        if normalized == "previews":
            return self.paths.previews
        if normalized == "analysis_audio":
            return self.paths.analysis_audio
        if normalized == "waveforms":
            return self.paths.waveforms
        if normalized == "stems":
            return self.paths.stems
        if normalized == "tmp":
            return self.paths.temp

        raise ValueError(f"Categoría de caché no soportada: {category}")

    def _folder_size(self, folder: Path) -> tuple[int, int]:
        total = 0
        count = 0
        if not folder.exists():
            return 0, 0

        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            try:
                total += path.stat().st_size
                count += 1
            except OSError:
                continue
        return total, count
