from __future__ import annotations

import tkinter as tk
from PIL import ImageTk

from ..theme import COLORS
from ..utils import format_time
from .waveform_image_renderer import WAVEFORM_RENDER_VERSION, render_colored_waveform_image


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
        self._image_cache = {}
        self._image_refs = []

    def clear_image_cache(self):
        self._image_cache.clear()
        self._image_refs.clear()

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

        selection_covers_view = start_x <= o.bar_left and end_x >= o.bar_right

        if selection_covers_view:
            self.draw_waveform_segment(o.bar_left, o.bar_right, selected=True)
        else:
            self.draw_waveform_segment(o.bar_left, o.bar_right, selected=False)

        if not selection_covers_view:
            canvas.create_rectangle(
                o.bar_left,
                o.wave_top,
                clamp(start_x, o.bar_left, o.bar_right),
                o.wave_bottom,
                fill="#07111F",
                outline="",
            )
            canvas.create_rectangle(
                clamp(end_x, o.bar_left, o.bar_right),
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

        if o.bar_left - 16 <= start_x <= o.bar_right + 16:
            self.draw_handle(start_x, "IN")
        if o.bar_left - 16 <= end_x <= o.bar_right + 16:
            self.draw_handle(end_x, "OUT")
        if o.bar_left <= pos_x <= o.bar_right:
            self.draw_playhead(pos_x)
        self.draw_time_labels()

        if o.hover_x is not None and o.bar_left <= o.hover_x <= o.bar_right:
            self.draw_hover_tooltip(o.hover_x, o.hover_seconds)

    def draw_waveform_segment(self, x1: float, x2: float, selected=False):
        o = self.owner
        canvas = o.canvas

        colored_values = getattr(o, "colored_waveform_values", None) or []
        if colored_values:
            self.draw_colored_waveform_segment(x1, x2, selected=selected)
            return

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
        bars = max(80, min(len(o.waveform_values), int(total_width / 3)))
        bar_gap = 2
        bar_w = max(1, total_width / bars - bar_gap)
        color = COLORS["accent"] if selected else COLORS["bar_bg"]

        mid = o.bar_y
        max_h = (o.wave_bottom - o.wave_top) / 2

        step = total_width / bars

        source_len = len(o.waveform_values)
        for i in range(bars):
            bx = o.bar_left + i * step

            if bx < x1 or bx > x2:
                continue

            seconds = o.x_to_time(bx + step / 2)
            source_index = int((seconds / o.duration) * source_len) if o.duration else 0
            source_index = max(0, min(source_len - 1, source_index))
            value = o.waveform_values[source_index]

            h = max(2, value * max_h)
            canvas.create_rectangle(
                bx,
                mid - h,
                bx + bar_w,
                mid + h,
                fill=color,
                outline="",
            )

    def draw_colored_waveform_segment(self, x1: float, x2: float, selected=False):
        o = self.owner
        canvas = o.canvas
        values = getattr(o, "colored_waveform_values", None) or []

        if not values:
            return

        x1 = clamp(x1, o.bar_left, o.bar_right)
        x2 = clamp(x2, o.bar_left, o.bar_right)

        if x2 <= x1:
            return

        width = max(1, int(round(x2 - x1)))
        height = max(1, int(round(o.wave_bottom - o.wave_top)))
        segment_start = o.x_to_time(x1)
        segment_end = o.x_to_time(x2)
        segment_duration = max(0.01, segment_end - segment_start)
        key = (
            WAVEFORM_RENDER_VERSION,
            id(values),
            len(values),
            width,
            height,
            round(o.duration, 3),
            round(segment_start, 3),
            round(segment_duration, 3),
            bool(selected),
            getattr(o, "waveform_color_mode", "rgb"),
        )
        photo = self._image_cache.get(key)
        if photo is None:
            image = render_colored_waveform_image(
                values,
                width=width,
                height=height,
                duration=o.duration,
                view_start=segment_start,
                view_duration=segment_duration,
                selected=selected,
                color_mode=getattr(o, "waveform_color_mode", "rgb"),
            )
            photo = ImageTk.PhotoImage(image)
            if len(self._image_cache) > 18:
                self.clear_image_cache()
            self._image_cache[key] = photo
            self._image_refs.append(photo)
        canvas.create_image(x1, o.wave_top, image=photo, anchor="nw")
        return

        zoom_ratio = (o.duration / o.view_duration) if getattr(o, "view_duration", 0) else 1.0
        source_len = len(values)

        if selected:
            low_color = "#2f80ff"
            mid_color = "#24f2a1"
            high_color = "#ffd166"
            shadow_color = "#133a5c"
        else:
            low_color = "#1d5cff"
            mid_color = "#12b886"
            high_color = "#f59f00"
            shadow_color = "#273344"

        mid_y = o.bar_y
        max_h = (o.wave_bottom - o.wave_top) / 2
        visible_width = max(1.0, x2 - x1)
        point_step = 2.2 if zoom_ratio < 5 else 1.8 if zoom_ratio < 18 else 1.45
        point_count = max(64, min(720, int(visible_width / point_step)))
        step = visible_width / max(1, point_count - 1)

        def sample_item(position: float) -> dict:
            last_index = source_len - 1
            if position <= 0:
                return values[0]
            if position >= last_index:
                return values[last_index]
            left_index = int(position)
            right_index = min(last_index, left_index + 1)
            amount = position - left_index
            left = values[left_index]
            right = values[right_index]
            return {
                "low": float(left.get("low", 0.0)) + (float(right.get("low", 0.0)) - float(left.get("low", 0.0))) * amount,
                "mid": float(left.get("mid", 0.0)) + (float(right.get("mid", 0.0)) - float(left.get("mid", 0.0))) * amount,
                "high": float(left.get("high", 0.0)) + (float(right.get("high", 0.0)) - float(left.get("high", 0.0))) * amount,
                "peak": float(left.get("peak", 0.0)) + (float(right.get("peak", 0.0)) - float(left.get("peak", 0.0))) * amount,
            }

        samples = []
        for i in range(point_count):
            bx = x1 + i * step
            seconds = o.x_to_time(bx)
            source_position = ((seconds / o.duration) * (source_len - 1)) if o.duration else 0
            item = sample_item(source_position)
            samples.append({
                "x": bx,
                "low": max(0.0, min(1.0, float(item.get("low", 0.0)))),
                "mid": max(0.0, min(1.0, float(item.get("mid", 0.0)))),
                "high": max(0.0, min(1.0, float(item.get("high", 0.0)))),
                "peak": max(0.02, min(1.0, float(item.get("peak", 0.0)))),
            })

        smoothed = []
        for i, item in enumerate(samples):
            prev_item = samples[max(0, i - 1)]
            next_item = samples[min(len(samples) - 1, i + 1)]
            smoothed.append({
                "x": item["x"],
                "low": item["low"] * 0.58 + prev_item["low"] * 0.21 + next_item["low"] * 0.21,
                "mid": item["mid"] * 0.58 + prev_item["mid"] * 0.21 + next_item["mid"] * 0.21,
                "high": item["high"] * 0.62 + prev_item["high"] * 0.19 + next_item["high"] * 0.19,
                "peak": item["peak"] * 0.56 + prev_item["peak"] * 0.22 + next_item["peak"] * 0.22,
            })

        def draw_band(height_for_item, color: str, min_height: float = 1.0):
            if len(smoothed) < 2:
                return
            upper = []
            lower = []
            for item in smoothed:
                height = max(min_height, min(max_h, height_for_item(item)))
                upper.extend([item["x"], mid_y - height])
                lower[:0] = [item["x"], mid_y + height]
            canvas.create_polygon(
                *(upper + lower),
                fill=color,
                outline="",
                smooth=True,
                splinesteps=10,
            )

        draw_band(
            lambda item: max(
                item["peak"] ** 0.78,
                item["low"] * 0.82,
                item["mid"] * 0.68,
                item["high"] * 0.46,
            ) * max_h,
            shadow_color,
            min_height=2.0,
        )
        draw_band(lambda item: (item["low"] ** 0.82) * max_h * 0.90, low_color, min_height=1.8)
        draw_band(lambda item: (item["mid"] ** 0.88) * max_h * 0.68, mid_color, min_height=0.8)

        high_threshold = 0.055 if zoom_ratio < 14 else 0.08
        spark_step = max(1, int(3.2 / max(0.1, step)))
        for index, item in enumerate(smoothed):
            high = item["high"]
            if high < high_threshold or index % spark_step:
                continue
            high_h = max(1.0, (high ** 0.88) * max_h * 0.42)
            canvas.create_line(
                item["x"],
                mid_y - high_h,
                item["x"],
                mid_y + high_h,
                fill=high_color,
                width=1,
                capstyle=tk.ROUND,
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
            tags=("playhead_dynamic",),
        )
        canvas.create_oval(
            x - 6,
            o.bar_y - 6,
            x + 6,
            o.bar_y + 6,
            fill=COLORS["text_strong"],
            outline="",
            tags=("playhead_dynamic",),
        )

    def update_playhead_overlay(self):
        o = self.owner
        canvas = o.canvas
        canvas.delete("playhead_dynamic")
        pos_x = o.time_to_x(o.position)
        if o.bar_left <= pos_x <= o.bar_right:
            self.draw_playhead(pos_x)
            self.draw_position_label(pos_x)

    def draw_time_labels(self):
        o = self.owner
        canvas = o.canvas

        canvas.create_text(
            o.bar_left,
            o.canvas_height - 13,
            text=format_time(o.view_start),
            fill=COLORS["muted"],
            font=("Arial", 9),
            anchor="w",
        )
        canvas.create_text(
            o.bar_right,
            o.canvas_height - 13,
            text=format_time(min(o.duration, o.view_start + o.view_duration)),
            fill=COLORS["muted"],
            font=("Arial", 9),
            anchor="e",
        )
        pos_x = o.time_to_x(o.position)
        if o.bar_left <= pos_x <= o.bar_right:
            self.draw_position_label(pos_x)

    def draw_position_label(self, pos_x: float):
        o = self.owner
        label_y = max(14, o.wave_top - 26)
        o.canvas.create_text(
            pos_x,
            label_y,
            text=format_time(o.position),
            fill=COLORS["text_strong"],
            font=("Arial", 9, "bold"),
            tags=("playhead_dynamic",),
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
