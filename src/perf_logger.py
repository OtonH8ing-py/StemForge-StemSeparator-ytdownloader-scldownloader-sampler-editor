import queue
import threading
import time
from contextlib import contextmanager

from .app_logger import log_to_file
from .config import ENABLE_PERF_LOGS


_perf_queue = queue.SimpleQueue()
_perf_worker_started = False


def now_perf() -> float:
    return time.perf_counter()


def _start_perf_worker():
    global _perf_worker_started
    if _perf_worker_started:
        return
    _perf_worker_started = True

    def worker():
        while True:
            try:
                line = _perf_queue.get()
                if line is None:
                    break
                log_to_file(line)
            except Exception:
                # Nunca dejamos que el logger de rendimiento rompa o frene la app.
                pass

    thread = threading.Thread(
        target=worker,
        name="StemForgePerfLogger",
        daemon=True
    )
    thread.start()


def perf_log(label: str, start: float | None = None, **data):
    if not ENABLE_PERF_LOGS:
        return

    """
    Logger de rendimiento NO bloqueante.

    Importante:
    En v35.2/v35.3 los logs síncronos estaban metiendo delay artificial
    en play/seek/pause. Ahora solo encolamos el texto y escribe un hilo daemon.
    """
    try:
        _start_perf_worker()

        parts = [f"[PERF] {label}"]

        if start is not None:
            parts.append(f"elapsed={time.perf_counter() - start:.4f}s")

        for key, value in data.items():
            try:
                if isinstance(value, float):
                    parts.append(f"{key}={value:.4f}")
                else:
                    parts.append(f"{key}={value}")
            except Exception:
                parts.append(f"{key}=<unrepr>")

        _perf_queue.put(" ".join(parts))
    except Exception:
        pass


@contextmanager
def perf_block(label: str, **data):
    start = time.perf_counter()
    try:
        yield
    finally:
        perf_log(label, start=start, **data)
