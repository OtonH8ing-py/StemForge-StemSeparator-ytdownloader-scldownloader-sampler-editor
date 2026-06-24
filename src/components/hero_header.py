from pathlib import Path

import customtkinter as ctk
from PIL import Image

from ..config import APP_VERSION, APP_BASE_PATH, APP_NAME, APP_SHORT_NAME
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

        self.wordmark_image = None
        self.mark_image = None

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
        self.kicker.pack(anchor="w", pady=(0, 6))

        wordmark_path = Path(APP_BASE_PATH) / "assets" / "branding" / "fsdle_wordmark.png"
        if wordmark_path.exists():
            img = Image.open(wordmark_path)
            self.wordmark_image = ctk.CTkImage(light_image=img, dark_image=img, size=(560, 186))
            self.title = ctk.CTkLabel(self.left, text="", image=self.wordmark_image)
        else:
            self.title = ctk.CTkLabel(
                self.left,
                text=APP_NAME,
                font=FONTS["hero"],
                text_color=COLORS["text_strong"],
            )
        self.title.pack(anchor="w")

        self.subtitle = ctk.CTkLabel(
            self.left,
            text="Descarga, convierte, analiza, edita y reproduce audio en local.",
            font=FONTS["subtitle"],
            text_color=COLORS["muted"],
        )
        self.subtitle.pack(anchor="w", pady=(6, 0))

        self.right = ctk.CTkFrame(
            self,
            fg_color=COLORS["accent_soft"],
            corner_radius=18,
            width=150,
            height=118
        )
        self.right.grid(row=0, column=1, padx=(0, 22), pady=20, sticky="e")
        self.right.grid_propagate(False)

        mark_path = Path(APP_BASE_PATH) / "assets" / "branding" / "fsdle_logo_mark.png"
        if mark_path.exists():
            img = Image.open(mark_path)
            self.mark_image = ctk.CTkImage(light_image=img, dark_image=img, size=(62, 62))
            self.logo_mark = ctk.CTkLabel(self.right, text="", image=self.mark_image)
        else:
            self.logo_mark = ctk.CTkLabel(
                self.right,
                text="⬇",
                font=("Arial", 38, "bold"),
                text_color=COLORS["accent"],
            )
        self.logo_mark.pack(pady=(14, 4))

        self.brand_short = ctk.CTkLabel(
            self.right,
            text=APP_SHORT_NAME,
            font=("Arial", 15, "bold"),
            text_color=COLORS["text_strong"],
        )
        self.brand_short.pack()

        self.version = ctk.CTkLabel(
            self.right,
            text=f"v{APP_VERSION}",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.version.pack(pady=(2, 0))
