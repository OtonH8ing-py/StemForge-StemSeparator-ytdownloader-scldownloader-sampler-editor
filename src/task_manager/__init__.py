"""
Task Manager.

Base para ejecutar trabajos pesados sin bloquear la interfaz:
- análisis musical;
- generación de previews/cache;
- separación de stems;
- exportaciones futuras.

v35.14 no cambia todavía el flujo existente; deja preparada la arquitectura.
"""
from .task_status import TaskStatus
from .task_job import TaskJob, TaskResult
from .task_manager import TaskManager

__all__ = ["TaskStatus", "TaskJob", "TaskResult", "TaskManager"]
