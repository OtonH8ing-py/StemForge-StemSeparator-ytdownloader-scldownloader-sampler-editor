import customtkinter as ctk
import tkinter as tk

from ..theme import COLORS, FONTS


class CircularProgress(ctk.CTkFrame):
    def __init__(self, parent, size=130, stroke=12, title=""):
        super().__init__(parent, fg_color="transparent")

        self.size = size
        self.stroke = stroke
        self.value = 0.0

        if title:
            self.title = ctk.CTkLabel(
                self,
                text=title,
                font=FONTS["small"],
                text_color=COLORS["muted"]
            )
            self.title.pack(pady=(0, 6))

        self.canvas = tk.Canvas(
            self,
            width=size,
            height=size,
            bg=COLORS["input"],
            highlightthickness=0
        )
        self.canvas.pack()

        self.draw()

    def set(self, value: float, text: str | None = None):
        self.value = max(0.0, min(1.0, value))
        self.draw(text=text)
        self.canvas.update_idletasks()

    def reset(self):
        self.value = 0.0
        self.draw()

    def draw(self, text: str | None = None):
        self.canvas.delete("all")

        pad = self.stroke + 4
        size = self.size

        self.canvas.create_oval(
            pad,
            pad,
            size - pad,
            size - pad,
            outline=COLORS["bar_bg"],
            width=self.stroke
        )

        if self.value >= 0.999:
            self.canvas.create_oval(
                pad,
                pad,
                size - pad,
                size - pad,
                outline=COLORS["accent"],
                width=self.stroke
            )
        elif self.value > 0:
            extent = -360 * self.value
            self.canvas.create_arc(
                pad,
                pad,
                size - pad,
                size - pad,
                start=90,
                extent=extent,
                outline=COLORS["accent"],
                width=self.stroke,
                style="arc"
            )

        percent = int(self.value * 100)
        center_text = text if text is not None else f"{percent}%"

        self.canvas.create_text(
            size / 2,
            size / 2 - 4,
            text=center_text,
            fill=COLORS["text_strong"],
            font=("Arial", max(14, size // 8), "bold")
        )


class TinySpinner(ctk.CTkFrame):
    def __init__(self, parent, size=28, stroke=4):
        super().__init__(parent, fg_color="transparent")

        self.size = size
        self.stroke = stroke
        self.angle = 0
        self.running = False

        self.canvas = tk.Canvas(
            self,
            width=size,
            height=size,
            bg=COLORS["card"],
            highlightthickness=0
        )
        self.canvas.pack()

    def start(self):
        if self.running:
            return
        self.running = True
        self.pack(side="left", padx=(8, 0))
        self.animate()

    def stop(self):
        self.running = False
        self.pack_forget()

    def animate(self):
        if not self.running:
            return

        self.canvas.delete("all")
        pad = self.stroke + 2

        self.canvas.create_oval(
            pad,
            pad,
            self.size - pad,
            self.size - pad,
            outline=COLORS["bar_bg"],
            width=self.stroke
        )

        self.canvas.create_arc(
            pad,
            pad,
            self.size - pad,
            self.size - pad,
            start=self.angle,
            extent=105,
            outline=COLORS["accent"],
            width=self.stroke,
            style="arc"
        )

        self.angle = (self.angle - 14) % 360
        self.after(35, self.animate)
