from __future__ import annotations

import tkinter as tk

from ..theme import COLORS
from ..utils import format_time


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


class EditorCanvasLayers:
    """
    Dibujo del canvas del editor separado de TrackEditor.

    Mantiene la UI en Tkinter, pero concentra aquí:
    - fondo vacío;
    - waveform base;
    - zona seleccionada;
    - máscaras fuera del recorte;
    - tiradores IN/OUT;
    - cabezal;
    - tooltip.

    TrackEditor conserva los eventos y el estado; esta clase solo dibuja.
    """

    def __init__(self, owner):
        self.owner = owner

    def draw_empty(self):
        o = self.owner
        canvas = o.canvas
        canvas.delete("all")
        canvas.create_line(
            o.bar_left,
            o.bar_y,
            o.bar_right,
            o.bar_y,
            fill=COLORS["bar_bg"],
            width=8,
            capstyle=tk.ROUND,
        )
        canvas.create_text(
            o.canvas_width / 2,
            o.canvas_height / 2,
            text="Abre la herramienta para cargar la canción actual",
            fill=COLORS["muted"],
            font=("Arial", 10),
        )

    def draw(self):
        o = self.owner
        canvas = o.canvas
        canvas.delete("all")

        if not o.is_loaded or o.duration <= 0:
            self.draw_empty()
            return

        start_x = o.time_to_x(o.start_time)
        end_x = o.time_to_x(o.end_time)
        pos_x = o.time_to_x(o.position)

        self.draw_waveform_segment(o.bar_left, o.bar_right, selected=False)

        canvas.create_rectangle(
            o.bar_left,
            o.wave_top,
            start_x,
            o.wave_bottom,
            fill="#07111F",
            outline="",
        )
        canvas.create_rectangle(
            end_x,
            o.wave_top,
            o.bar_right,
            o.wave_bottom,
            fill="#07111F",
            outline="",
        )

        self.draw_waveform_segment(start_x, end_x, selected=True)

        canvas.create_line(
            o.bar_left,
            o.bar_y,
            o.bar_right,
            o.bar_y,
            fill=COLORS["bar_bg"],
            width=2,
            capstyle=tk.ROUND,
        )

        self.draw_handle(start_x, "IN")
        self.draw_handle(end_x, "OUT")
        self.draw_playhead(pos_x)
        self.draw_time_labels()

        if o.hover_x is not None and o.bar_left <= o.hover_x <= o.bar_right:
            self.draw_hover_tooltip(o.hover_x, o.hover_seconds)

    def draw_waveform_segment(self, x1: float, x2: float, selected=False):
        o = self.owner
        canvas = o.canvas

        if not o.waveform_values:
            canvas.create_line(
                x1,
                o.bar_y,
                x2,
                o.bar_y,
                fill=COLORS["accent"] if selected else COLORS["bar_bg"],
                width=6,
                capstyle=tk.ROUND,
            )
            return

        x1 = clamp(x1, o.bar_left, o.bar_right)
        x2 = clamp(x2, o.bar_left, o.bar_right)

        if x2 <= x1:
            return

        total_width = o.bar_right - o.bar_left
        bars = len(o.waveform_values)
        bar_gap = 2
        bar_w = max(1, total_width / bars - bar_gap)
        color = COLORS["accent"] if selected else COLORS["bar_bg"]

        mid = o.bar_y
        max_h = (o.wave_bottom - o.wave_top) / 2

        step = total_width / bars

        for i, value in enumerate(o.waveform_values):
            bx = o.bar_left + i * step

            if bx < x1 or bx > x2:
                continue

            h = max(2, value * max_h)
            canvas.create_rectangle(
                bx,
                mid - h,
                bx + bar_w,
                mid + h,
                fill=color,
                outline="",
            )

    def draw_handle(self, x: float, label: str):
        o = self.owner
        canvas = o.canvas

        canvas.create_rectangle(
            x - 3,
            o.wave_top - 8,
            x + 3,
            o.wave_bottom + 8,
            fill=COLORS["text_strong"],
            outline="",
        )
        canvas.create_oval(
            x - 10,
            o.wave_top - 18,
            x + 10,
            o.wave_top + 2,
            fill=COLORS["text_strong"],
            outline="",
        )
        canvas.create_text(
            x,
            o.wave_top - 8,
            text=label,
            fill=COLORS["bg"],
            font=("Arial", 7, "bold"),
        )

    def draw_playhead(self, x: float):
        o = self.owner
        canvas = o.canvas

        canvas.create_line(
            x,
            o.wave_top - 8,
            x,
            o.wave_bottom + 8,
            fill=COLORS["text_strong"],
            width=2,
        )
        canvas.create_oval(
            x - 6,
            o.bar_y - 6,
            x + 6,
            o.bar_y + 6,
            fill=COLORS["text_strong"],
            outline="",
        )

    def draw_time_labels(self):
        o = self.owner
        canvas = o.canvas

        canvas.create_text(
            o.bar_left,
            o.canvas_height - 13,
            text=format_time(o.start_time),
            fill=COLORS["muted"],
            font=("Arial", 9),
            anchor="w",
        )
        canvas.create_text(
            o.bar_right,
            o.canvas_height - 13,
            text=format_time(o.end_time),
            fill=COLORS["muted"],
            font=("Arial", 9),
            anchor="e",
        )
        canvas.create_text(
            o.time_to_x(o.position),
            o.wave_top - 26,
            text=format_time(o.position),
            fill=COLORS["text_strong"],
            font=("Arial", 9, "bold"),
        )

    def draw_hover_tooltip(self, x: float, seconds: float):
        o = self.owner
        canvas = o.canvas

        text = format_time(seconds)
        tooltip_width = 48
        tooltip_height = 22
        x = clamp(x, o.bar_left + tooltip_width / 2, o.bar_right - tooltip_width / 2)
        y = o.wave_bottom + 19

        canvas.create_rectangle(
            x - tooltip_width / 2,
            y - tooltip_height / 2,
            x + tooltip_width / 2,
            y + tooltip_height / 2,
            fill=COLORS["input"],
            outline=COLORS["border"],
        )
        canvas.create_text(
            x,
            y,
            text=text,
            fill=COLORS["text"],
            font=("Arial", 8, "bold"),
        )
