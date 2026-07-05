from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from ..config import APP_NAME, APP_TAGLINE, APP_VERSION, APP_BASE_PATH
from ..config import APP_AUTHOR, APP_CONTACT, APP_COPYRIGHT
from ..i18n import get_language, set_language as set_app_language, t
from ..settings import set_language as save_language
from ..theme import COLORS, FONTS, SIZES
from .icon_loader import IconStore


class AboutPanel(ctk.CTkFrame):
    def __init__(self, parent, start_open: bool = True):
        super().__init__(
            parent,
            fg_color=COLORS["card"],
            corner_radius=SIZES["radius"],
            border_width=1,
            border_color=COLORS["border"],
        )

        self.is_open = False
        self.logo_image = None
        self.icons = IconStore()

        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(fill="x", padx=18, pady=14)

        self.title_icon = ctk.CTkLabel(
            self.header,
            text="",
            image=self.icons.get("info", size=(20, 20), variant="cyan"),
            width=28,
            height=28,
            fg_color="transparent",
        )
        self.title_icon.pack(side="left", padx=(0, 8))

        self.title = ctk.CTkLabel(
            self.header,
            text=t("app.about.title"),
            font=FONTS["section"],
            text_color=COLORS["text"],
        )
        self.title.pack(side="left")

        self.toggle_button = ctk.CTkButton(
            self.header,
            text=t("app.about.show"),
            command=self.toggle,
            width=115,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=FONTS["body"],
            corner_radius=12,
        )
        self.toggle_button.pack(side="right")

        self.body = ctk.CTkFrame(self, fg_color="transparent")

        logo_path = Path(APP_BASE_PATH) / "assets" / "branding" / "stemforge_logo_full.png"
        if logo_path.exists():
            img = Image.open(logo_path)
            self.logo_image = ctk.CTkImage(
                light_image=img,
                dark_image=img,
                size=(760, 172)
            )
            self.logo_label = ctk.CTkLabel(
                self.body,
                text="",
                image=self.logo_image
            )
            self.logo_label.pack(pady=(0, 10))
        else:
            self.logo_placeholder = ctk.CTkLabel(
                self.body,
                text="⬇",
                width=90,
                height=90,
                fg_color=COLORS["accent_soft"],
                corner_radius=24,
                font=("Arial", 42, "bold"),
                text_color=COLORS["accent"],
            )
            self.logo_placeholder.pack(pady=(0, 8))

        self.app_label = ctk.CTkLabel(
            self.body,
            text=f"{APP_NAME} v{APP_VERSION}",
            font=FONTS["section"],
            text_color=COLORS["text"],
        )
        self.app_label.pack(pady=(0, 4))

        self.note_label = ctk.CTkLabel(
            self.body,
            text=(
                t("app.about.legal_note")
                + f"\n\n{APP_NAME}"
                + f"\n{APP_TAGLINE}"
                + f"\n{t('app.about.developed_by', author=APP_AUTHOR)}"
                + f"\n{t('app.about.contact', contact=APP_CONTACT)}"
                + f"\n{APP_COPYRIGHT}"
            ),
            font=FONTS["small"],
            text_color=COLORS["muted"],
            wraplength=760,
            justify="center"
        )
        self.note_label.pack(pady=(0, 18))

        self.language_row = ctk.CTkFrame(self.body, fg_color="transparent")
        self.language_row.pack(pady=(0, 18))

        ctk.CTkLabel(
            self.language_row,
            text=t("app.language.label"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(side="left", padx=(0, 10))

        self.language_values = {
            t("app.language.spanish"): "es",
            t("app.language.english"): "en",
        }
        current_label = next(
            (label for label, code in self.language_values.items() if code == get_language()),
            t("app.language.spanish"),
        )
        self.language_var = ctk.StringVar(value=current_label)
        self.language_menu = ctk.CTkOptionMenu(
            self.language_row,
            values=list(self.language_values.keys()),
            variable=self.language_var,
            command=self.on_language_change,
            width=150,
            height=30,
            fg_color=COLORS["card_2"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            font=FONTS["small"],
        )
        self.language_menu.pack(side="left")

        if start_open:
            self.body.pack(fill="x", padx=18)
            self.toggle_button.configure(text=t("app.about.hide"))
            self.is_open = True

    def on_language_change(self, label: str):
        language = self.language_values.get(label, "es")
        save_language(language)
        set_app_language(language)
        messagebox.showinfo(t("app.language.restart_title"), t("app.language.restart_message"))

    def toggle(self):
        if self.is_open:
            self.body.pack_forget()
            self.toggle_button.configure(text=t("app.about.show"))
            self.is_open = False
        else:
            self.body.pack(fill="x", padx=18)
            self.toggle_button.configure(text=t("app.about.hide"))
            self.is_open = True
