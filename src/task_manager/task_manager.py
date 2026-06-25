from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable

from ..app_logger import log_to_file, log_exception
from ..perf_logger import perf_log
from .task_job import TaskJob, TaskResult
from .task_status import TaskStatus


class TaskManager:
    """
    Cola básica de tareas en segundo plano.

    Diseñada para que stems/análisis/exportaciones pesadas no bloqueen Tkinter.
    v35.14 es base: segura, simple y sin tocar flujos existentes.
    """

    def __init__(self, max_workers: int = 1):
        self.max_workers = max(1, int(max_workers))
        self._queue: deque[TaskJob] = deque()
        self._jobs: dict[str, TaskJob] = {}
        self._active: dict[str, threading.Thread] = {}
        self._lock = threading.RLock()

    def submit(self, name: str, func: Callable[[TaskJob], object], metadata: dict | None = None) -> TaskJob:
        job = TaskJob(name=name, func=func)
        if metadata:
            job.metadata.update(metadata)

        with self._lock:
            self._jobs[job.task_id] = job
            self._queue.append(job)

        log_to_file(f"[TASK] queued id={job.task_id} name={job.name}")
        perf_log("task.queued", task_id=job.task_id, name=job.name)
        self._pump()
        return job

    def get(self, task_id: str) -> TaskJob | None:
        with self._lock:
            return self._jobs.get(task_id)

    def list_jobs(self) -> list[TaskJob]:
        with self._lock:
            return list(self._jobs.values())

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(task_id)
            if not job:
                return False
            job.request_cancel()
            if job.status == TaskStatus.PENDING:
                job.status = TaskStatus.CANCELLED
                job.finished_at = time.time()
                try:
                    self._queue.remove(job)
                except ValueError:
                    pass
                log_to_file(f"[TASK] cancelled pending id={job.task_id} name={job.name}")
                perf_log("task.cancelled", task_id=job.task_id, name=job.name)
                return True
            return True

    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    def pending_count(self) -> int:
        with self._lock:
            return sum(1 for job in self._queue if job.status == TaskStatus.PENDING)

    def _pump(self):
        with self._lock:
            while len(self._active) < self.max_workers and self._queue:
                job = self._queue.popleft()
                if job.status != TaskStatus.PENDING:
                    continue
                thread = threading.Thread(target=self._run_job, args=(job,), daemon=True)
                self._active[job.task_id] = thread
                thread.start()

    def _run_job(self, job: TaskJob):
        job.status = TaskStatus.RUNNING
        job.started_at = time.time()
        log_to_file(f"[TASK] started id={job.task_id} name={job.name}")
        perf_log("task.started", task_id=job.task_id, name=job.name)

        try:
            if job.should_cancel():
                job.status = TaskStatus.CANCELLED
                job.result = TaskResult(ok=False, error="cancelled")
                return

            value = job.func(job)

            if job.should_cancel():
                job.status = TaskStatus.CANCELLED
                job.result = TaskResult(ok=False, error="cancelled")
            else:
                job.status = TaskStatus.COMPLETED
                job.progress = 100.0
                job.result = TaskResult(ok=True, value=value)

            perf_log("task.finished", task_id=job.task_id, name=job.name, status=job.status.value)

        except Exception as e:
            job.status = TaskStatus.FAILED
            job.result = TaskResult(ok=False, error=str(e))
            log_exception(f"[TASK] failed id={job.task_id} name={job.name}", e)
            perf_log("task.failed", task_id=job.task_id, name=job.name, error=str(e))

        finally:
            job.finished_at = time.time()
            with self._lock:
                self._active.pop(job.task_id, None)
            log_to_file(
                f"[TASK] done id={job.task_id} name={job.name} "
                f"status={job.status.value} progress={job.progress:.1f}"
            )
            self._pump()
