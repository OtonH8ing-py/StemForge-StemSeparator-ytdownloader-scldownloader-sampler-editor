from pathlib import Path

import customtkinter as ctk
from PIL import Image

from ..config import APP_BASE_PATH


class IconStore:
    def __init__(self):
        self.cache = {}

    def get(self, name: str, size=(20, 20)):
        key = (name, size)
        if key in self.cache:
            return self.cache[key]

        path = Path(APP_BASE_PATH) / "assets" / "icons" / f"{name}.png"

        if not path.exists():
            return None

        image = Image.open(path)
        icon = ctk.CTkImage(
            light_image=image,
            dark_image=image,
            size=size
        )
        self.cache[key] = icon
        return icon
