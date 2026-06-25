from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
import time
import uuid

from .task_status import TaskStatus


@dataclass(slots=True)
class TaskResult:
    ok: bool
    value: Any = None
    error: str | None = None


@dataclass(slots=True)
class TaskJob:
    """
    Trabajo ligero para tareas en segundo plano.

    El callable recibe el propio job como primer argumento para poder consultar
    cancelación o actualizar progreso.
    """

    name: str
    func: Callable[["TaskJob"], Any]
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: TaskStatus = TaskStatus.PENDING
    progress: float = 0.0
    message: str = ""
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    result: TaskResult | None = None
    cancel_requested: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def set_progress(self, progress: float, message: str = ""):
        self.progress = max(0.0, min(100.0, float(progress)))
        if message:
            self.message = message

    def request_cancel(self):
        self.cancel_requested = True
        self.message = "Cancelación solicitada"

    def should_cancel(self) -> bool:
        return self.cancel_requested
