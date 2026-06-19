import customtkinter as ctk
import tkinter as tk

from ..theme import COLORS, FONTS, SIZES


class ModernProgress(ctk.CTkFrame):
    def __init__(self, parent, width=None):
        super().__init__(
            parent,
            fg_color=COLORS["card"],
            corner_radius=SIZES["radius"],
            border_width=1,
            border_color=COLORS["border"],
        )

        self.width = width or SIZES["bar_width"]
        self.value = 0.0
        self.text = "Progreso: esperando descarga"

        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(fill="x", padx=18, pady=(15, 8))

        self.title = ctk.CTkLabel(
            self.header,
            text="⚡ Progreso",
            font=FONTS["section"],
            text_color=COLORS["text_strong"]
        )
        self.title.pack(side="left")

        self.percent_label = ctk.CTkLabel(
            self.header,
            text="0%",
            font=FONTS["body"],
            text_color=COLORS["accent"]
        )
        self.percent_label.pack(side="right")

        self.label = ctk.CTkLabel(
            self,
            text=self.text,
            font=FONTS["small"],
            text_color=COLORS["muted"]
        )
        self.label.pack(anchor="w", padx=18, pady=(0, 7))

        self.canvas = tk.Canvas(
            self,
            width=self.width,
            height=24,
            bg=COLORS["card"],
            highlightthickness=0
        )
        self.canvas.pack(pady=(0, 16))
        self.draw()

    def set(self, value: float, text: str | None = None):
        self.value = max(0, min(1, value))
        if text is not None:
            self.text = text
            self.label.configure(text=text)
        self.percent_label.configure(text=f"{int(self.value * 100)}%")
        self.draw()

    def draw(self):
        self.canvas.delete("all")
        w = self.width
        h = 24
        radius = 11
        fill_w = max(0, min(w, w * self.value))

        self.canvas.create_rectangle(radius, 6, w - radius, h - 6, fill=COLORS["bar_bg"], outline="")
        self.canvas.create_oval(0, 6, radius * 2, h - 6, fill=COLORS["bar_bg"], outline="")
        self.canvas.create_oval(w - radius * 2, 6, w, h - 6, fill=COLORS["bar_bg"], outline="")

        if fill_w > 0:
            self.canvas.create_rectangle(radius, 6, max(radius, fill_w - radius), h - 6, fill=COLORS["accent"], outline="")
            self.canvas.create_oval(0, 6, radius * 2, h - 6, fill=COLORS["accent"], outline="")
            self.canvas.create_oval(max(0, fill_w - radius * 2), 6, fill_w, h - 6, fill=COLORS["accent"], outline="")
            self.canvas.create_oval(fill_w - 7, 7, fill_w + 7, h - 7, fill=COLORS["text_strong"], outline="")
