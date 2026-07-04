from pathlib import Path

import customtkinter as ctk
from PIL import Image

from ..config import APP_BASE_PATH, APP_NAME, APP_TAGLINE, APP_AUTHOR, APP_CONTACT
from ..theme import COLORS, FONTS
from .icon_loader import IconStore


class WelcomeDialog(ctk.CTkToplevel):
    def __init__(self, parent, *, on_close=None):
        super().__init__(parent)
        self.parent = parent
        self.on_close = on_close or (lambda _dont_show: None)
        self.icons = IconStore()
        self.dont_show_var = ctk.BooleanVar(value=False)
        self.logo_image = None

        self.title(f"Bienvenido a {APP_NAME}")
        self.geometry("780x500")
        self.minsize(740, 480)
        self.configure(fg_color=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent)

        self._build_ui()
        self._center_on_parent()
        self.protocol("WM_DELETE_WINDOW", self._close)

        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _build_ui(self):
        shell = ctk.CTkFrame(
            self,
            fg_color=COLORS["card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=18,
        )
        shell.pack(fill="both", expand=True, padx=14, pady=14)
        shell.grid_columnconfigure(0, weight=1)
        shell.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(shell, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=22, pady=(14, 6))

        logo_path = Path(APP_BASE_PATH) / "assets" / "branding" / "stemforge_wordmark.png"
        if logo_path.exists():
            image = Image.open(logo_path).convert("RGBA")
            self.logo_image = ctk.CTkImage(light_image=image, dark_image=image, size=(500, 113))
            ctk.CTkLabel(header, text="", image=self.logo_image).pack(pady=(0, 4))

        ctk.CTkLabel(
            header,
            text="Tu centro local para descargar, preparar y trabajar audio.",
            font=FONTS["body"],
            text_color=COLORS["text_strong"],
        ).pack(pady=(0, 3))

        ctk.CTkLabel(
            header,
            text=APP_TAGLINE,
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack()

        content = ctk.CTkFrame(shell, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew", padx=26, pady=(0, 4))
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)
        content.grid_rowconfigure(1, weight=1)

        items = [
            ("download", "Descarga y convierte", "Pega un enlace, elige formato y guarda el audio en tu workspace."),
            ("music", "Reproduce y organiza", "Escucha y navega tus canciones desde el reproductor integrado."),
            ("scissors", "Edita recortes", "Marca IN/OUT, ajusta volumen y exporta fragmentos limpios."),
            ("waveform", "Separa stems", "Procesa con Demucs o MDXNet y mezcla voces, bateria, bajo e instrumental."),
        ]
        for index, (icon, title, text) in enumerate(items):
            self._feature_tile(content, icon, title, text, row=index // 2, column=index % 2)

        footer = ctk.CTkFrame(shell, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=26, pady=(4, 12))
        footer.grid_columnconfigure(0, weight=1)
        footer.grid_columnconfigure(1, weight=0)

        ctk.CTkCheckBox(
            footer,
            text="No volver a mostrar al iniciar",
            variable=self.dont_show_var,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            border_color=COLORS["muted_2"],
            text_color=COLORS["muted"],
            font=FONTS["small"],
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            footer,
            text="Empezar",
            image=self.icons.get("success", size=(16, 16), variant="black"),
            compound="left",
            command=self._close,
            width=128,
            height=38,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            corner_radius=14,
            font=FONTS["button"],
        ).grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(
            footer,
            text=f"Desarrollado por {APP_AUTHOR} | {APP_CONTACT}",
            font=FONTS["small"],
            text_color=COLORS["muted_2"],
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

    def _feature_tile(self, parent, icon_name: str, title: str, text: str, *, row: int, column: int):
        tile = ctk.CTkFrame(
            parent,
            fg_color=COLORS["card_2"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=14,
        )
        tile.grid(row=row, column=column, sticky="nsew", padx=8, pady=6)

        icon = ctk.CTkLabel(
            tile,
            text="",
            image=self.icons.get(icon_name, size=(22, 22), variant="cyan"),
            width=34,
            height=34,
            fg_color=COLORS["accent_soft"],
            corner_radius=12,
        )
        icon.pack(anchor="w", padx=14, pady=(10, 4))

        ctk.CTkLabel(
            tile,
            text=title,
            font=FONTS["button"],
            text_color=COLORS["text_strong"],
            anchor="w",
        ).pack(fill="x", padx=14)

        ctk.CTkLabel(
            tile,
            text=text,
            font=FONTS["small"],
            text_color=COLORS["muted"],
            wraplength=285,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(3, 10))

    def _center_on_parent(self):
        try:
            self.update_idletasks()
            parent_x = self.parent.winfo_rootx()
            parent_y = self.parent.winfo_rooty()
            parent_w = self.parent.winfo_width()
            parent_h = self.parent.winfo_height()
            width = self.winfo_width()
            height = self.winfo_height()
            x = parent_x + max(0, (parent_w - width) // 2)
            y = parent_y + max(0, (parent_h - height) // 2)
            self.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            pass

    def _close(self):
        dont_show = bool(self.dont_show_var.get())
        try:
            self.grab_release()
        except Exception:
            pass
        self.on_close(dont_show)
        self.destroy()
