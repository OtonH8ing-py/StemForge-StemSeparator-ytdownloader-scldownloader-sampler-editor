import customtkinter as ctk

from ..config import APP_VERSION
from ..theme import COLORS, FONTS, SIZES


class HeroHeader(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(
            parent,
            fg_color=COLORS["card"],
            corner_radius=SIZES["radius"],
            border_width=1,
            border_color=COLORS["border"],
        )

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)

        self.left = ctk.CTkFrame(self, fg_color="transparent")
        self.left.grid(row=0, column=0, sticky="ew", padx=22, pady=20)

        self.kicker = ctk.CTkLabel(
            self.left,
            text="PORTABLE • LOCAL • AUDIO/VÍDEO",
            font=("Arial", 11, "bold"),
            text_color=COLORS["accent"],
        )
        self.kicker.pack(anchor="w", pady=(0, 4))

        self.title = ctk.CTkLabel(
            self.left,
            text="Descargador Local",
            font=FONTS["hero"],
            text_color=COLORS["text_strong"],
        )
        self.title.pack(anchor="w")

        self.subtitle = ctk.CTkLabel(
            self.left,
            text="Descarga, convierte, analiza y reproduce sin depender de una web.",
            font=FONTS["subtitle"],
            text_color=COLORS["muted"],
        )
        self.subtitle.pack(anchor="w", pady=(6, 0))

        self.right = ctk.CTkFrame(
            self,
            fg_color=COLORS["accent_soft"],
            corner_radius=18,
            width=150,
            height=100
        )
        self.right.grid(row=0, column=1, padx=(0, 22), pady=20, sticky="e")
        self.right.grid_propagate(False)

        self.logo_mark = ctk.CTkLabel(
            self.right,
            text="⬇",
            font=("Arial", 38, "bold"),
            text_color=COLORS["accent"],
        )
        self.logo_mark.pack(pady=(14, 0))

        self.version = ctk.CTkLabel(
            self.right,
            text=f"v{APP_VERSION}",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.version.pack()
