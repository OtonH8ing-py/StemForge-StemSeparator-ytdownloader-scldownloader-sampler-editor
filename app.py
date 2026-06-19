# DescargadorLocal
# Desarrollado por Adrian Oton
# © 2026 Adrian Oton. Todos los derechos reservados.
import customtkinter as ctk
from src.app_logger import install_global_exception_hook, log_startup_environment
from src.main_window import DownloaderApp


def main():
    install_global_exception_hook()
    log_startup_environment()

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = DownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
