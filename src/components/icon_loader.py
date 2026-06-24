from pathlib import Path

import customtkinter as ctk
from PIL import Image

from ..config import APP_BASE_PATH


class IconStore:
    """
    Cargador centralizado de iconos.

    Soporta:
    - assets/icons/play.png
    - assets/icons/icon_play.png
    - assets/icons/cyan/play.png
    - assets/icons/cyan/icon_play.png
    """
    def __init__(self):
        self.cache = {}

    def _candidate_paths(self, name: str, variant: str = "white"):
        base = Path(APP_BASE_PATH) / "assets" / "icons"
        names = [name]
        if not name.startswith("icon_"):
            names.append(f"icon_{name}")

        folders = []
        if variant and variant != "white":
            folders.append(base / variant)
        folders.append(base)

        for folder in folders:
            for item in names:
                yield folder / f"{item}.png"

    def get(self, name: str, size=(20, 20), variant: str = "white"):
        key = (name, size, variant)
        if key in self.cache:
            return self.cache[key]

        path = None
        for candidate in self._candidate_paths(name, variant):
            if candidate.exists():
                path = candidate
                break

        if path is None:
            return None

        image = Image.open(path).convert("RGBA")
        icon = ctk.CTkImage(
            light_image=image,
            dark_image=image,
            size=size
        )
        self.cache[key] = icon
        return icon
