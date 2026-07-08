from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from ..theme import COLORS


class ResponsiveScrollableFrame(ctk.CTkFrame):
    """
    Frame con scroll vertical y horizontal para la zona principal.

    CustomTkinter resuelve bien el scroll vertical, pero la app tiene paneles de
    escritorio relativamente anchos. Este contenedor mantiene un ancho interno
    minimo y deja desplazarse lateralmente cuando la ventana se estrecha.
    """

    def __init__(
        self,
        master,
        *,
        min_content_width: int = 1180,
        min_content_height: int = 720,
        **kwargs,
    ):
        super().__init__(master, **kwargs)
        self.min_content_width = int(min_content_width)
        # Se conserva el argumento por compatibilidad con main_window, pero no
        # se fuerza la altura interna: si lo hacemos, el scroll vertical queda
        # sin recorrido cuando el contenido real supera la ventana.
        self.min_content_height = int(min_content_height)

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            self,
            bd=0,
            highlightthickness=0,
            bg=COLORS["bg"],
            xscrollincrement=24,
            yscrollincrement=24,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.v_scrollbar = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            command=self.canvas.yview,
            width=10,
            corner_radius=8,
            fg_color="transparent",
            button_color=COLORS["bar_bg"],
            button_hover_color=COLORS["accent"],
        )
        self.v_scrollbar.grid(row=0, column=1, sticky="ns", padx=(5, 0))

        self.h_scrollbar = ctk.CTkScrollbar(
            self,
            orientation="horizontal",
            command=self.canvas.xview,
            height=10,
            corner_radius=8,
            fg_color="transparent",
            button_color=COLORS["bar_bg"],
            button_hover_color=COLORS["accent"],
        )
        self.h_scrollbar.grid(row=1, column=0, sticky="ew", pady=(5, 0))

        self.canvas.configure(
            yscrollcommand=self.v_scrollbar.set,
            xscrollcommand=self.h_scrollbar.set,
        )

        self.content = ctk.CTkFrame(self.canvas, fg_color="transparent")
        self._content_window = self.canvas.create_window(
            (0, 0),
            window=self.content,
            anchor="nw",
        )

        self.content.bind("<Configure>", self._on_content_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self.canvas.bind_all("<Shift-MouseWheel>", self._on_shift_mousewheel, add="+")

    def _on_content_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        width = max(int(event.width), self.min_content_width)
        self.canvas.itemconfigure(self._content_window, width=width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _pointer_is_inside(self) -> bool:
        try:
            x = self.winfo_pointerx()
            y = self.winfo_pointery()
            left = self.winfo_rootx()
            top = self.winfo_rooty()
            right = left + self.winfo_width()
            bottom = top + self.winfo_height()
            return left <= x <= right and top <= y <= bottom
        except Exception:
            return False

    def _on_mousewheel(self, event):
        if not self._pointer_is_inside():
            return None
        delta = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(delta * 3, "units")
        return "break"

    def _on_shift_mousewheel(self, event):
        if not self._pointer_is_inside():
            return None
        delta = -1 if event.delta > 0 else 1
        self.canvas.xview_scroll(delta * 4, "units")
        return "break"
