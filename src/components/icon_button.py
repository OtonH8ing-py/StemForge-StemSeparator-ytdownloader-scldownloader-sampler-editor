import customtkinter as ctk

from ..theme import COLORS


class IconButton(ctk.CTkFrame):
    """
    Botón robusto para iconos.

    Motivo:
    En algunos botones icon-only, CTkButton puede no pintar la imagen aunque
    el CTkImage exista. Este componente usa un CTkFrame + CTkLabel interno,
    que sí muestra imágenes de forma estable.
    """
    def __init__(
        self,
        parent,
        command=None,
        width=42,
        height=42,
        image=None,
        text="",
        fg_color=None,
        hover_color=None,
        text_color=None,
        corner_radius=14,
        border_width=0,
        border_color=None,
        font=None,
        state="normal",
        cursor="hand2",
        **kwargs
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
        self._normal_fg = fg_color or COLORS["card_2"]
        self._hover_fg = hover_color or self._normal_fg
        self._disabled_fg = self._normal_fg
        self._text_color = text_color or COLORS["text"]
        self._state = state
        self._image = image
        self._text = text or ""
        self._cursor = cursor

        self.grid_propagate(False)
        self.pack_propagate(False)

        self.label = ctk.CTkLabel(
            self,
            text=self._text,
            image=self._image,
            fg_color="transparent",
            text_color=self._text_color,
            font=font,
            anchor="center",
        )
        self.label.place(relx=0.5, rely=0.5, anchor="center")

        self._bind_events()
        self._apply_state()
        self._force_redraw()

    def _bind_events(self):
        for widget in (self, self.label):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)

    def _apply_state(self):
        cursor = self._cursor if self._state != "disabled" else "arrow"
        try:
            self.configure(cursor=cursor)
            self.label.configure(cursor=cursor)
        except Exception:
            pass

        if self._state == "disabled":
            try:
                super().configure(fg_color=self._disabled_fg)
            except Exception:
                pass
        else:
            try:
                super().configure(fg_color=self._normal_fg)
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
        except Exception:
            pass

    def _on_leave(self, _event=None):
        if self._state == "disabled":
            return
        try:
            super().configure(fg_color=self._normal_fg)
        except Exception:
            pass

    def _force_redraw(self):
        # No forzamos update_idletasks() en cada cambio de icono.
        # Ese refresco síncrono provocaba microbloqueos de ~0.35s al hacer
        # play/pause/seek rápido. Tk ya repinta en su ciclo normal.
        return

    def set_icon(self, image=None, text: str = ""):
        self._image = image
        self._text = text or ""
        try:
            self.label.configure(image=self._image, text=self._text)
        except Exception:
            pass
        self._force_redraw()

    def configure(self, require_redraw=False, **kwargs):
        command = kwargs.pop("command", None)
        if command is not None:
            self._command = command

        state = kwargs.pop("state", None)
        if state is not None:
            self._state = state

        has_image = "image" in kwargs
        image = kwargs.pop("image", None)
        has_text = "text" in kwargs
        text = kwargs.pop("text", None)

        if has_image or has_text:
            # Si llega una actualización antigua tipo configure(text="▶") sin imagen,
            # no conservamos la imagen previa. Eso evitaba superposiciones play/pause.
            effective_image = image if has_image else self._image
            effective_text = text if has_text else self._text

            if has_text and not has_image and effective_text not in ("", " "):
                effective_image = None

            self.set_icon(
                image=effective_image,
                text=effective_text,
            )

        fg_color = kwargs.get("fg_color", None)
        if fg_color is not None:
            self._normal_fg = fg_color

        hover_color = kwargs.pop("hover_color", None)
        if hover_color is not None:
            self._hover_fg = hover_color

        text_color = kwargs.pop("text_color", None)
        if text_color is not None:
            self._text_color = text_color
            self.label.configure(text_color=text_color)

        font = kwargs.pop("font", None)
        if font is not None:
            self.label.configure(font=font)

        # CTkButton args que no aplican aquí, pero pueden llegar desde llamadas anteriores.
        kwargs.pop("compound", None)
        kwargs.pop("anchor", None)

        if kwargs:
            try:
                super().configure(require_redraw=require_redraw, **kwargs)
            except TypeError:
                super().configure(**kwargs)

        self._apply_state()

    config = configure

    def cget(self, attribute_name: str):
        if attribute_name == "state":
            return self._state
        if attribute_name == "text":
            return self._text
        if attribute_name == "image":
            return self._image
        return super().cget(attribute_name)
