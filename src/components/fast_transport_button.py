from __future__ import annotations

import tkinter as tk
import customtkinter as ctk

from ..theme import COLORS


class FastTransportButton(ctk.CTkFrame):
    """
    Botón de transporte ultraligero.

    Motivo:
    CTkButton/CTkImage puede tardar en repintar cuando justo después del click
    se ejecuta pygame/load/foco de audio. Este botón dibuja el icono en un
    Canvas pequeño y fuerza solo ese canvas, no toda la app.

    Soporta:
    - play
    - pause
    - stop
    - state normal/disabled
    """

    def __init__(
        self,
        parent,
        *,
        command=None,
        width: int = 46,
        height: int = 46,
        mode: str = "play",
        fg_color: str | None = None,
        hover_color: str | None = None,
        icon_color: str | None = None,
        disabled_icon_color: str | None = None,
        corner_radius: int = 23,
        state: str = "normal",
        border_width: int = 0,
        border_color: str | None = None,
        cursor: str = "hand2",
        **kwargs,
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            fg_color=fg_color or COLORS["card_2"],
            corner_radius=corner_radius,
            border_width=border_width,
            border_color=border_color or COLORS["border"],
        )

        self._command = command
        self._width = width
        self._height = height
        self._mode = mode
        self._state = state
        self._normal_fg = fg_color or COLORS["card_2"]
        self._hover_fg = hover_color or self._normal_fg
        self._icon_color = icon_color or COLORS["bg"]
        self._disabled_icon_color = disabled_icon_color or COLORS["muted"]
        self._cursor = cursor

        self.grid_propagate(False)
        self.pack_propagate(False)

        # Canvas pequeño centrado. Al actualizarlo no se recalcula el layout.
        self.canvas_size = max(18, min(width, height) - 18)
        self.canvas = tk.Canvas(
            self,
            width=self.canvas_size,
            height=self.canvas_size,
            bg=self._normal_fg,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.place(relx=0.5, rely=0.5, anchor="center")

        self._bind_events()
        self._apply_state()
        self.draw(force=True)

    def _bind_events(self):
        for widget in (self, self.canvas):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)

    def configure(self, **kwargs):
        command = kwargs.pop("command", None)
        if command is not None:
            self._command = command

        state = kwargs.pop("state", None)
        if state is not None:
            self._state = state

        fg_color = kwargs.pop("fg_color", None)
        if fg_color is not None:
            self._normal_fg = fg_color

        hover_color = kwargs.pop("hover_color", None)
        if hover_color is not None:
            self._hover_fg = hover_color

        icon_color = kwargs.pop("icon_color", None)
        if icon_color is not None:
            self._icon_color = icon_color

        disabled_icon_color = kwargs.pop("disabled_icon_color", None)
        if disabled_icon_color is not None:
            self._disabled_icon_color = disabled_icon_color

        # Compatibilidad por si código antiguo intenta meter image/text.
        text = kwargs.pop("text", None)
        kwargs.pop("image", None)
        kwargs.pop("compound", None)
        token = str(text or "").strip().lower()
        if token == "play":
            self._mode = "play"
        elif token == "pause":
            self._mode = "pause"
        elif token == "stop":
            self._mode = "stop"

        if kwargs:
            try:
                super().configure(**kwargs)
            except Exception:
                pass

        self._apply_state()
        self.draw(force=True)

    config = configure

    def set_mode(self, mode: str, *, repaint_now: bool = True):
        if mode not in ("play", "pause", "stop"):
            mode = "play"
        if self._mode == mode:
            return
        self._mode = mode
        self.draw(force=repaint_now)

    def set_playing(self, playing: bool, *, repaint_now: bool = True):
        self.set_mode("pause" if playing else "play", repaint_now=repaint_now)

    def set_icon(self, image=None, text: str = ""):
        # API compatible con IconButton. Ignoramos image y dibujamos vectorial.
        # ASCII-only para evitar mojibake en editores/consolas Windows.
        token = str(text or "").strip().lower()
        if token == "pause":
            self.set_mode("pause")
        elif token == "stop":
            self.set_mode("stop")
        elif token == "play":
            self.set_mode("play")
        else:
            # Si se llama desde código antiguo con image y sin texto, no cambiamos modo.
            self.draw(force=True)

    def _apply_state(self):
        try:
            cursor = self._cursor if self._state != "disabled" else "arrow"
            super().configure(fg_color=self._normal_fg, cursor=cursor)
            self.canvas.configure(bg=self._normal_fg, cursor=cursor)
        except Exception:
            pass

    def _on_click(self, _event=None):
        if self._state == "disabled":
            return
        if callable(self._command):
            self._command()

    def _on_enter(self, _event=None):
        if self._state == "disabled":
            return
        try:
            super().configure(fg_color=self._hover_fg)
            self.canvas.configure(bg=self._hover_fg)
        except Exception:
            pass

    def _on_leave(self, _event=None):
        try:
            super().configure(fg_color=self._normal_fg)
            self.canvas.configure(bg=self._normal_fg)
        except Exception:
            pass

    def draw(self, *, force: bool = False):
        self.canvas.delete("all")

        s = self.canvas_size
        c = self._icon_color if self._state != "disabled" else self._disabled_icon_color

        if self._mode == "pause":
            bar_w = max(3, int(s * 0.20))
            gap = max(3, int(s * 0.16))
            h = int(s * 0.66)
            x0 = int((s - (bar_w * 2 + gap)) / 2)
            y0 = int((s - h) / 2)
            self.canvas.create_rectangle(x0, y0, x0 + bar_w, y0 + h, fill=c, outline="")
            x1 = x0 + bar_w + gap
            self.canvas.create_rectangle(x1, y0, x1 + bar_w, y0 + h, fill=c, outline="")
        elif self._mode == "stop":
            side = int(s * 0.48)
            x0 = int((s - side) / 2)
            y0 = int((s - side) / 2)
            self.canvas.create_rectangle(x0, y0, x0 + side, y0 + side, fill=c, outline="")
        else:
            # Play triangle
            x0 = int(s * 0.34)
            y0 = int(s * 0.24)
            x1 = int(s * 0.34)
            y1 = int(s * 0.76)
            x2 = int(s * 0.76)
            y2 = int(s * 0.50)
            self.canvas.create_polygon(x0, y0, x1, y1, x2, y2, fill=c, outline="")

        if force:
            try:
                # Solo fuerza este canvas pequeño; no bloquea como redibujar CTk completo.
                self.canvas.update_idletasks()
            except Exception:
                pass
