import customtkinter as ctk

from ..theme import COLORS, FONTS, SIZES
from ..i18n import t
from .icon_loader import IconStore
from ..app_logger import log_to_file


class CollapsibleLog(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(
            parent,
            fg_color=COLORS["card"],
            corner_radius=SIZES["radius"],
            border_width=1,
            border_color=COLORS["border"],
        )

        self.is_open = False
        self.icons = IconStore()

        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(fill="x", padx=18, pady=14)

        self.title_icon = ctk.CTkLabel(
            self.header,
            text="",
            image=self.icons.get("log", size=(20, 20), variant="cyan"),
            width=28,
            height=28,
            fg_color="transparent",
        )
        self.title_icon.pack(side="left", padx=(0, 8))

        self.title = ctk.CTkLabel(
            self.header,
            text=t("log.title"),
            font=FONTS["section"],
            text_color=COLORS["text"],
        )
        self.title.pack(side="left")

        self.toggle_button = ctk.CTkButton(
            self.header,
            text=t("common.show"),
            command=self.toggle,
            width=115,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            font=FONTS["body"],
            corner_radius=12,
        )
        self.toggle_button.pack(side="right", padx=(8, 0))

        self.clear_button = ctk.CTkButton(
            self.header,
            text=t("log.clear"),
            command=self.clear,
            width=95,
            height=34,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["danger"],
            text_color=COLORS["text"],
            font=FONTS["body"],
            corner_radius=12,
        )
        self.clear_button.pack(side="right")

        self.body = ctk.CTkFrame(self, fg_color="transparent")

        self.textbox = ctk.CTkTextbox(
            self.body,
            width=SIZES["bar_width"],
            height=210,
            fg_color=COLORS["input"],
            text_color=COLORS["text"],
            border_width=1,
            border_color=COLORS["border"],
            corner_radius=14,
        )
        self.textbox.pack(padx=18, pady=(0, 18), fill="x")

    def toggle(self):
        if self.is_open:
            self.body.pack_forget()
            self.toggle_button.configure(text=t("common.show"))
            self.is_open = False
        else:
            self.body.pack(fill="x")
            self.toggle_button.configure(text=t("common.hide"))
            self.is_open = True

    def write(self, text: str):
        log_to_file(text)
        self.textbox.insert("end", text + "\n")
        self.textbox.see("end")

    def clear(self):
        self.textbox.delete("1.0", "end")
