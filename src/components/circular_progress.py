import math
import tkinter as tk

import customtkinter as ctk

from ..theme import COLORS


class CircularProgress(ctk.CTkFrame):
    def __init__(self, parent, size=130, stroke=8, title="", command=None):
        super().__init__(parent, fg_color="transparent")

        self.size = size
        self.stroke = stroke
        self.value = 0.0
        self._last_text = None
        self.command = command
        self.enabled = True
        self.busy = False

        if title:
            self.title = ctk.CTkLabel(
                self,
                text=title,
                font=("Arial", 12, "bold"),
                text_color=COLORS["muted"],
                cursor="hand2",
            )
            self.title.pack(pady=(0, 5))
            self.title.bind("<Button-1>", self._on_click)

        self.canvas = tk.Canvas(
            self,
            width=size,
            height=size,
            bg=COLORS["card"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_click)
        self.bind("<Button-1>", self._on_click)

        self.draw()

    def configure(self, **kwargs):
        state = kwargs.pop("state", None)
        kwargs.pop("text", None)
        if state is not None:
            self.enabled = state != "disabled"
            self.busy = state == "disabled"
            cursor = "hand2" if self.enabled else "arrow"
            try:
                self.canvas.configure(cursor=cursor)
                if hasattr(self, "title"):
                    self.title.configure(cursor=cursor)
            except Exception:
                pass
        if kwargs:
            super().configure(**kwargs)
        self._last_text = None
        self.draw()

    config = configure

    def _on_click(self, _event=None):
        if not self.enabled or self.busy:
            return
        if callable(self.command):
            self.command()

    def set(self, value: float, text: str | None = None):
        new_value = max(0.0, min(1.0, value))
        if abs(new_value - self.value) < 0.001 and text == self._last_text:
            return
        self.value = new_value
        self._last_text = text
        self.draw(text=text)

    def reset(self):
        self.value = 0.0
        self._last_text = None
        self.draw()

    def draw(self, text: str | None = None):
        self.canvas.delete("all")

        size = self.size
        center = size / 2
        pad = self.stroke + 9
        radius = (size - pad * 2) / 2
        bbox = (pad, pad, size - pad, size - pad)

        self.canvas.create_oval(
            center - radius + 8,
            center - radius + 8,
            center + radius - 8,
            center + radius - 8,
            fill=COLORS["bg_2"],
            outline="",
        )

        self.canvas.create_oval(
            *bbox,
            outline=COLORS["bar_bg"],
            width=self.stroke,
        )

        self.canvas.create_oval(
            pad + self.stroke + 5,
            pad + self.stroke + 5,
            size - pad - self.stroke - 5,
            size - pad - self.stroke - 5,
            outline=COLORS["border"],
            width=1,
        )

        if self.value >= 0.999:
            self.canvas.create_oval(
                *bbox,
                outline=COLORS["accent"],
                width=self.stroke,
            )
        elif self.value > 0:
            extent = -360 * self.value
            self.canvas.create_arc(
                *bbox,
                start=90,
                extent=extent,
                outline=COLORS["accent"],
                width=self.stroke,
                style="arc",
            )
            angle = math.radians(90 + extent)
            cap_x = center + radius * math.cos(angle)
            cap_y = center - radius * math.sin(angle)
            cap_r = max(3, self.stroke / 2)
            self.canvas.create_oval(
                cap_x - cap_r,
                cap_y - cap_r,
                cap_x + cap_r,
                cap_y + cap_r,
                fill=COLORS["accent_hover"],
                outline="",
            )

        if self.value <= 0 and not self.busy:
            self.canvas.create_line(
                center,
                center - 20,
                center,
                center + 10,
                fill=COLORS["accent"],
                width=4,
                arrow=tk.LAST,
                arrowshape=(12, 14, 5),
            )
            self.canvas.create_line(
                center - 17,
                center + 21,
                center + 17,
                center + 21,
                fill=COLORS["accent_hover"],
                width=4,
                capstyle="round",
            )
            return

        percent = int(self.value * 100)
        center_text = text if text is not None else f"{percent}%"
        self.canvas.create_text(
            center,
            center,
            text=center_text,
            fill=COLORS["text_strong"],
            font=("Arial", max(18, size // 6), "bold"),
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
            highlightthickness=0,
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
            width=self.stroke,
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
            style="arc",
        )

        self.angle = (self.angle - 14) % 360
        self.after(35, self.animate)
