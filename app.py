# StemForge
# Desarrollado por OtonH8ing-py
# Copyright 2026 OtonH8ing-py. MIT License.
import sys
import customtkinter as ctk
from src.app_logger import install_global_exception_hook, log_startup_environment
from src.main_window import DownloaderApp


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--analyze-audio-worker":
        from src.safe_analyzer_worker import main as analyzer_worker_main
        raise SystemExit(analyzer_worker_main(sys.argv[2]))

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
