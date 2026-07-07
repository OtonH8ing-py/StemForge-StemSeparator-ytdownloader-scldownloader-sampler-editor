# StemForge
# Desarrollado por OtonH8ing-py
# Copyright 2026 OtonH8ing-py. MIT License.
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

_SINGLE_INSTANCE_MUTEX = None


def _is_worker_mode(argv: list[str]) -> bool:
    return len(argv) >= 2 and argv[1] == "--analyze-audio-worker"


def _acquire_single_instance_lock() -> bool:
    """
    Evita que el exe portable/instalado abra múltiples ventanas de StemForge.

    Importante:
    - No se aplica al worker de análisis (--analyze-audio-worker).
    - En Windows usa un named mutex, que el sistema libera al cerrar el proceso.
    - En otros sistemas usa un lock file simple como fallback.
    """
    global _SINGLE_INSTANCE_MUTEX

    if os.name == "nt":
        kernel32 = ctypes.windll.kernel32
        mutex_name = "Local\\StemForge.Gui.SingleInstance"
        handle = kernel32.CreateMutexW(None, False, mutex_name)
        if not handle:
            return True

        already_exists = kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS
        _SINGLE_INSTANCE_MUTEX = handle
        return not already_exists

    lock_dir = Path(os.getenv("TMPDIR", "/tmp"))
    lock_path = lock_dir / "stemforge_gui.lock"
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
        os.write(fd, str(os.getpid()).encode("utf-8"))
        _SINGLE_INSTANCE_MUTEX = fd
        return True
    except FileExistsError:
        return False
    except Exception:
        return True


def _run_analyzer_worker() -> int:
    from src.safe_analyzer_worker import main as analyzer_worker_main

    file_path = sys.argv[2] if len(sys.argv) >= 3 else None
    return analyzer_worker_main(file_path)


def main():
    # En PyInstaller, los subprocess de análisis se lanzan con:
    #   StemForge.exe --analyze-audio-worker "archivo"
    # Hay que resolver esto ANTES de importar CustomTkinter/main_window,
    # para que un worker no cargue recursos de GUI/Tcl ni pueda abrir ventanas.
    if _is_worker_mode(sys.argv):
        raise SystemExit(_run_analyzer_worker())

    if not _acquire_single_instance_lock():
        # Ya hay una ventana abierta. Salimos silenciosamente para evitar bucles.
        return

    import customtkinter as ctk

    from src.app_logger import install_global_exception_hook, log_startup_environment
    from src.main_window import DownloaderApp

    install_global_exception_hook()
    log_startup_environment()

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = DownloaderApp()
    try:
        import pyi_splash

        pyi_splash.close()
    except Exception:
        pass
    app.mainloop()


if __name__ == "__main__":
    main()
