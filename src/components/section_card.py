import customtkinter as ctk

from ..theme import COLORS, FONTS, SIZES
from ..i18n import t
from .icon_loader import IconStore


class SectionCard(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        title: str,
        icon: str = "•",
        subtitle: str | None = None,
        start_expanded: bool = True,
        on_expand=None,
        on_collapse=None
    ):
        super().__init__(
            parent,
            fg_color=COLORS["card"],
            corner_radius=SIZES["radius"],
            border_width=1,
            border_color=COLORS["border"],
        )

        self.is_expanded = start_expanded
        self.on_expand = on_expand
        self.on_collapse = on_collapse
        self.icons = IconStore()

        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(fill="x", padx=18, pady=(16, 10))

        icon_image = None
        icon_text = icon

        if isinstance(icon, str) and icon.startswith("icon:"):
            icon_name = icon.split(":", 1)[1]
            icon_image = self.icons.get(icon_name, size=(20, 20), variant="cyan")
            icon_text = ""

        self.badge = ctk.CTkLabel(
            self.header,
            text=icon_text,
            image=icon_image,
            width=36,
            height=36,
            fg_color=COLORS["accent_soft"],
            corner_radius=12,
            font=("Arial", 17, "bold"),
            text_color=COLORS["accent"],
        )
        self.badge.pack(side="left", padx=(0, 10))

        self.title_block = ctk.CTkFrame(self.header, fg_color="transparent")
        self.title_block.pack(side="left", fill="x", expand=True)

        self.title_label = ctk.CTkLabel(
            self.title_block,
            text=title,
            font=FONTS["section"],
            text_color=COLORS["text_strong"],
        )
        self.title_label.pack(anchor="w")

        if subtitle:
            self.subtitle_label = ctk.CTkLabel(
                self.title_block,
                text=subtitle,
                font=FONTS["small"],
                text_color=COLORS["muted"],
            )
            self.subtitle_label.pack(anchor="w", pady=(2, 0))

        self.toggle_button = ctk.CTkButton(
            self.header,
            text=t("common.hide") if start_expanded else t("common.show"),
            width=116,
            height=34,
            command=self.toggle,
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
            corner_radius=12,
            font=FONTS["body"],
        )
        self.toggle_button.pack(side="right")

        self.body = ctk.CTkFrame(self, fg_color="transparent")

        if start_expanded:
            self.body.pack(fill="x", padx=18, pady=(0, 18))

    def toggle(self):
        if self.is_expanded:
            self.body.pack_forget()
            self.toggle_button.configure(text=t("common.show"))
            self.is_expanded = False

            if self.on_collapse:
                self.on_collapse()
        else:
            self.body.pack(fill="x", padx=18, pady=(0, 18))
            self.toggle_button.configure(text=t("common.hide"))
            self.is_expanded = True

            if self.on_expand:
                self.on_expand()
