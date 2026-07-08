"""
Mixer visual de stems.

Este módulo muestra las pistas separadas, dibuja sus waveforms coloreadas,
aplica mute/solo/volumen y permite exportar la mezcla. A diferencia del editor
de pista, aquí no hay zoom: se prioriza una vista completa y estable de todos
los stems para mezclar rápido.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import time
import wave
import hashlib
import subprocess
import threading
from array import array
from pathlib import Path
from tkinter import filedialog
import customtkinter as ctk
import pygame
from PIL import ImageTk

try:
    import numpy as np
except Exception:
    np = None

from ..theme import COLORS, FONTS
from ..i18n import t
from ..utils import open_folder, format_time, ensure_dir
from .icon_loader import IconStore
from .fast_transport_button import FastTransportButton
from ..config import PLAYER_TEMP_FOLDER, get_ffmpeg_executable
from ..app_logger import get_subprocess_creationflags, get_subprocess_startupinfo
from ..app_logger import log_to_file
from ..app_cache import load_colored_waveform_cache, save_colored_waveform_cache
from ..editor_services.colored_waveform_service import (
    COLORED_WAVEFORM_VERSION,
    build_colored_waveform_values,
)
from ..editor_services.waveform_image_renderer import WAVEFORM_RENDER_VERSION, render_colored_waveform_image

WAVEFORM_WORKER_SEMAPHORE = threading.Semaphore(1)
WAVEFORM_PHOTO_APPLY_SEMAPHORE = threading.Semaphore(1)


@dataclass(slots=True)
class StemRowState:
    name: str
    muted: bool = False
    solo: bool = False
    volume: float = 1.0
    file_path: str | None = None


class StemWaveformCanvas(ctk.CTkCanvas):
    """
    Canvas ligero para una waveform de stem.

    Mantiene pocos objetos Tk y usa imágenes/cache cuando puede. La prioridad es
    que mute/solo/playhead respondan fluidos aunque haya varias pistas visibles.
    """

    def __init__(
        self,
        master,
        stem_name: str,
        height: int = 58,
        peaks: list[float] | None = None,
        colored_peaks: list[dict] | None = None,
    ):
        super().__init__(master, height=height, bg=COLORS["card_2"], highlightthickness=0, bd=0)
        self.stem_name = stem_name
        self.active = True
        self.playhead_ratio = 0.0
        self.position = 0.0
        self.duration = 180.0
        self.view_start = 0.0
        self.view_duration = 180.0
        self.peaks = peaks or []
        self.colored_peaks = colored_peaks or []
        self.playhead_item = None
        self.inactive_overlay_item = None
        self.show_local_playhead = True
        self._last_draw_size: tuple[int, int] | None = None
        self._waveform_image_cache_key = None
        self._waveform_image_ref = None
        self._waveform_render_pending_key = None
        self.bind("<Configure>", lambda _event: self.draw_static(force=True))

    def set_peaks(self, peaks: list[float] | None):
        self.peaks = peaks or []
        self.draw_static(force=True)

    def set_colored_peaks(self, colored_peaks: list[dict] | None):
        self.colored_peaks = colored_peaks or []
        self._waveform_image_cache_key = None
        self._waveform_image_ref = None
        self._waveform_render_pending_key = None
        self.draw_static(force=True)

    def _stem_palette(self):
        name = self.stem_name.lower()
        if "vocal" in name or "voz" in name:
            return ("#ff4d8d", "#ff9fcb", "#ffd6e8", "#5b263f")
        if "drum" in name or "bater" in name:
            return ("#ff7a1a", "#ffd166", "#fff0a3", "#533018")
        if "bass" in name or "bajo" in name:
            return ("#2f80ff", "#35d0ff", "#b5f3ff", "#17365f")
        if name.startswith("no_"):
            return ("#1d5cff", "#12b886", "#ffd166", "#273344")
        if "other" in name or "instrumental" in name:
            return ("#8e5cff", "#24f2a1", "#ffd166", "#2f285f")
        return ("#1d5cff", "#12b886", "#f59f00", "#273344")

    def set_viewport(self, *, duration: float, view_start: float, view_duration: float):
        new_duration = max(1.0, float(duration or 180.0))
        new_view_duration = max(1.0, min(new_duration, float(view_duration or new_duration)))
        new_view_start = max(0.0, min(new_duration - new_view_duration, float(view_start or 0.0)))
        changed = (
            abs(self.duration - new_duration) > 0.001
            or abs(self.view_duration - new_view_duration) > 0.001
            or abs(self.view_start - new_view_start) > 0.001
        )
        self.duration = new_duration
        self.view_duration = new_view_duration
        self.view_start = new_view_start
        if not changed:
            return
        self._last_draw_size = None
        self.draw_static(force=True)

    def set_state(self, *, active: bool, position: float | None = None, playhead_ratio: float | None = None):
        """
        v36.10.2:
        Antes redibujábamos toda la waveform en cada tick del playhead.
        Eso hacía que el scroll se notara pesado mientras el mixer estaba en play.
        Ahora solo movemos la línea del playhead y la waveform estática se queda cacheada.
        """
        active = bool(active)
        if position is None:
            position = float(playhead_ratio or 0.0) * self.duration
        self.position = max(0.0, min(self.duration, float(position or 0.0)))

        if self.active != active:
            self.active = active
            self._update_inactive_overlay()
        self.draw_playhead()

    def _synthetic_shape(self, i: int) -> float:
        seed = sum(ord(c) for c in self.stem_name)
        phase = (i + seed % 17) / 5.0
        shape = (
            0.33
            + 0.26 * abs(math.sin(phase))
            + 0.16 * abs(math.sin(phase * 0.39 + seed))
            + 0.12 * abs(math.sin(phase * 1.65))
        )

        lname = self.stem_name.lower()
        if "drum" in lname or "bater" in lname:
            shape = min(0.95, shape * (1.20 if i % 4 == 0 else 0.78))
        elif "bass" in lname or "bajo" in lname:
            shape = min(0.90, 0.55 + 0.24 * abs(math.sin(phase * 0.45)))
        elif "vocal" in lname or "voz" in lname:
            shape = min(0.85, shape * (0.74 + 0.30 * abs(math.sin(phase * 0.23))))
        elif "instrumental" in lname or "other" in lname:
            shape = min(0.80, shape * 0.72)
        return max(0.03, min(1.0, shape))

    def draw_static(self, force: bool = False):
        width = max(10, self.winfo_width())
        height = max(20, self.winfo_height())
        size = (width, height, round(self.view_start, 3), round(self.view_duration, 3))

        if not force and self._last_draw_size == size:
            return
        self._last_draw_size = size

        self.delete("waveform")
        self.delete("playhead")
        self.playhead_item = None
        self.inactive_overlay_item = None

        mid = height / 2

        center_line = "#2c3547"

        self.create_rectangle(0, 0, width, height, fill=COLORS["card_2"], outline="", tags=("waveform",))
        self.create_line(0, mid, width, mid, fill=center_line, width=1, tags=("waveform",))

        bars = max(90, min(330, int(width / 4.6)))
        gap = width / bars

        if self.colored_peaks and self.draw_colored_bitmap(width=width, height=height):
            self.draw_playhead()
            return

        active_color = COLORS.get("accent", "#00c8ff")
        inactive_color = "#596174"
        dark_active = "#3a5063"
        dark_inactive = "#3d4350"
        line_color = active_color if self.active else inactive_color
        dark_line = dark_active if self.active else dark_inactive

        if self.peaks:
            source_len = len(self.peaks)
            values = [
                self.peaks[
                    min(
                        source_len - 1,
                        max(
                            0,
                            int(
                                ((self.view_start + ((i + 0.5) / bars) * self.view_duration) / self.duration)
                                * source_len
                            ),
                        ),
                    )
                ]
                for i in range(bars)
            ]
        else:
            values = [
                self._synthetic_shape(
                    int(((self.view_start + ((i + 0.5) / bars) * self.view_duration) / self.duration) * 1000)
                )
                for i in range(bars)
            ]

        # Mantiene el estilo visual de barras minimalistas,
        # pero con amplitud real si hay WAV.
        for i, value in enumerate(values):
            shape = max(0.015, min(1.0, float(value)))
            bar_h = max(2, shape * height * 0.80)
            x = i * gap
            fill = line_color if (i % 4) else dark_line
            self.create_line(
                x,
                mid - bar_h / 2,
                x,
                mid + bar_h / 2,
                fill=fill,
                width=max(1, int(gap * 0.45)),
                capstyle="round",
                tags=("waveform",),
            )

        self.draw_playhead()
        self._update_inactive_overlay()

    def draw_colored_bitmap(self, *, width: int, height: int):
        palette = self._stem_palette()
        key = (
            WAVEFORM_RENDER_VERSION,
            id(self.colored_peaks),
            len(self.colored_peaks),
            width,
            height,
            round(self.duration, 3),
            round(self.view_start, 3),
            round(self.view_duration, 3),
            palette,
        )
        if key != self._waveform_image_cache_key or self._waveform_image_ref is None:
            self._schedule_colored_bitmap_render(width=width, height=height, key=key, palette=palette)
            return False
        self.create_image(0, 0, image=self._waveform_image_ref, anchor="nw", tags=("waveform",))
        self._update_inactive_overlay()
        return True

    def _schedule_colored_bitmap_render(self, *, width: int, height: int, key: tuple, palette: tuple[str, str, str, str]):
        if self._waveform_render_pending_key == key:
            return
        self._waveform_render_pending_key = key
        values = list(self.colored_peaks)
        duration = self.duration
        view_start = self.view_start
        view_duration = self.view_duration
        threading.Thread(
            target=self._render_colored_bitmap_worker,
            args=(values, width, height, duration, view_start, view_duration, palette, key),
            daemon=True,
        ).start()

    def _render_colored_bitmap_worker(
        self,
        values: list[dict],
        width: int,
        height: int,
        duration: float,
        view_start: float,
        view_duration: float,
        palette: tuple[str, str, str, str],
        key: tuple,
    ):
        try:
            with WAVEFORM_WORKER_SEMAPHORE:
                image = render_colored_waveform_image(
                    values,
                    width=width,
                    height=height,
                    duration=duration,
                    view_start=view_start,
                    view_duration=view_duration,
                    selected=True,
                    palette=palette,
                )
            self.after(0, lambda img=image, k=key: self._apply_rendered_colored_bitmap(img, k))
        except Exception as exc:
            log_to_file(f"[STEMS] colored bitmap render failed: {exc}")

    def _apply_rendered_colored_bitmap(self, image, key: tuple):
        if self._waveform_render_pending_key != key:
            return
        if not WAVEFORM_PHOTO_APPLY_SEMAPHORE.acquire(blocking=False):
            try:
                self.after(120, lambda img=image, k=key: self._apply_rendered_colored_bitmap(img, k))
            except Exception:
                pass
            return
        try:
            self._waveform_image_ref = ImageTk.PhotoImage(image)
            self._waveform_image_cache_key = key
            self._waveform_render_pending_key = None
            self.draw_static(force=True)
        finally:
            try:
                self.after(80, WAVEFORM_PHOTO_APPLY_SEMAPHORE.release)
            except Exception:
                WAVEFORM_PHOTO_APPLY_SEMAPHORE.release()

    def _update_inactive_overlay(self):
        width = max(10, self.winfo_width())
        height = max(20, self.winfo_height())

        if self.active:
            if self.inactive_overlay_item is not None:
                try:
                    self.delete(self.inactive_overlay_item)
                except Exception:
                    pass
                self.inactive_overlay_item = None
            return

        if self.inactive_overlay_item is None:
            self.inactive_overlay_item = self.create_rectangle(
                0,
                0,
                width,
                height,
                fill="#101827",
                stipple="gray50",
                outline="",
                tags=("inactive_overlay",),
            )
        else:
            try:
                self.coords(self.inactive_overlay_item, 0, 0, width, height)
            except Exception:
                self.inactive_overlay_item = None
                self._update_inactive_overlay()
                return

        try:
            self.tag_raise("inactive_overlay")
            self.tag_raise("playhead")
        except Exception:
            pass

    def draw_playhead(self):
        # v36.10.6:
        # Línea local por pista, robusta y visible.
        # En v36.10.5 draw_static borraba el item del canvas pero conservaba
        # el id antiguo, así que Tk no lo volvía a pintar correctamente.
        if not self.show_local_playhead:
            self.delete("playhead")
            self.playhead_item = None
            return

        width = max(10, self.winfo_width())
        height = max(20, self.winfo_height())
        ratio = (self.position - self.view_start) / self.view_duration if self.view_duration else 0.0
        if ratio < 0.0 or ratio > 1.0:
            self.delete("playhead")
            self.playhead_item = None
            return
        x = int(width * max(0.0, min(1.0, ratio)))

        if self.playhead_item is None:
            # Rectángulo de 2px en vez de line para que se vea bien en CTk/Tk
            # incluso con escalado DPI.
            self.playhead_item = self.create_rectangle(
                x - 1,
                0,
                x + 1,
                height,
                fill="#ffffff",
                outline="",
                tags=("playhead",),
            )
        else:
            try:
                if not self.find_withtag("playhead"):
                    self.playhead_item = None
                    self.draw_playhead()
                    return
                self.coords(self.playhead_item, x - 1, 0, x + 1, height)
            except Exception:
                self.playhead_item = None
                self.draw_playhead()
                return

        try:
            self.tag_raise("playhead")
        except Exception:
            pass

    # Compatibilidad con código antiguo.
    def draw(self):
        self.draw_static(force=True)


def _build_wav_peaks(file_path: str | None, target_peaks: int = 420) -> list[float]:
    """
    Construye una forma de onda ligera desde WAV PCM.

    Es intencionadamente simple y segura:
    - no usa librosa;
    - no bloquea con análisis pesado;
    - si algo falla, el mixer vuelve a la onda sintética.
    """
    if not file_path:
        return []
    path = Path(file_path)
    if not path.exists() or path.suffix.lower() != ".wav":
        return []

    try:
        with wave.open(str(path), "rb") as wf:
            frames = max(1, wf.getnframes())
            sampwidth = wf.getsampwidth()
            chunk_frames = max(1, frames // max(32, target_peaks))

            peaks: list[float] = []
            max_possible = {
                1: 128.0,
                2: 32768.0,
                4: 2147483648.0,
            }.get(sampwidth, 32768.0)

            for _ in range(max(1, target_peaks * 2)):
                data = wf.readframes(chunk_frames)
                if not data:
                    break

                if sampwidth == 1:
                    samples = array("B")
                    samples.frombytes(data)
                    if not samples:
                        continue
                    peak = max(abs(int(v) - 128) for v in samples)
                elif sampwidth == 2:
                    samples = array("h")
                    samples.frombytes(data)
                    if not samples:
                        continue
                    peak = max(abs(int(v)) for v in samples)
                elif sampwidth == 4:
                    samples = array("i")
                    samples.frombytes(data)
                    if not samples:
                        continue
                    peak = max(abs(int(v)) for v in samples)
                else:
                    continue

                # No hace falta separar canales para dibujar: el pico global funciona visualmente.
                peaks.append(float(peak) / max_possible)

            if not peaks:
                return []

            normalizer = max(peaks) or 1.0
            # Suavizado visual mínimo para que no quede una línea plana si un stem es bajo.
            return [max(0.03, min(1.0, (p / normalizer) ** 0.72)) for p in peaks[:target_peaks]]
    except Exception:
        return []


def _build_colored_wav_peaks(file_path: str | None, target_peaks: int = 640) -> list[dict]:
    if not file_path:
        return []
    path = Path(file_path)
    if not path.exists() or path.suffix.lower() != ".wav":
        return []

    try:
        cached = load_colored_waveform_cache(
            str(path),
            bars=target_peaks,
            version=COLORED_WAVEFORM_VERSION,
        )
        if cached is not None:
            return cached

        values = build_colored_waveform_values(str(path), bars=target_peaks)
        if values:
            save_colored_waveform_cache(
                str(path),
                values,
                bars=target_peaks,
                version=COLORED_WAVEFORM_VERSION,
            )
        return values or []
    except Exception:
        return []


def _get_wav_duration(file_path: str | None) -> float | None:
    if not file_path:
        return None
    try:
        with wave.open(str(file_path), "rb") as wf:
            rate = wf.getframerate()
            if rate <= 0:
                return None
            return float(wf.getnframes()) / float(rate)
    except Exception:
        return None


class StemTrackRow(ctk.CTkFrame):
    CONTROL_PANEL_WIDTH = 220

    def __init__(self, master, state: StemRowState, on_change=None, on_send_to_editor=None):
        super().__init__(master, fg_color=COLORS["card_2"], corner_radius=14, height=82)
        self.pack_propagate(False)
        self.state = state
        self.on_change = on_change or (lambda **kwargs: None)
        self.on_send_to_editor = on_send_to_editor or (lambda _path, _stem: None)
        self.is_audible = True
        self._last_visual_audible = None
        self._last_volume_label_value = int(self.state.volume * 100)
        self._last_button_state = None
        self._colored_waveform_token = None
        self._plain_waveform_token = None
        self._build_ui()

    def _build_ui(self):
        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.pack(fill="both", expand=True, padx=12, pady=3)

        controls = ctk.CTkFrame(outer, fg_color="transparent", width=self.CONTROL_PANEL_WIDTH)
        controls.pack(side="left", fill="y", padx=(0, 14))
        controls.pack_propagate(False)

        controls_inner = ctk.CTkFrame(controls, fg_color="transparent")
        controls_inner.place(relx=0.0, rely=0.5, anchor="w", relwidth=1.0)

        top = ctk.CTkFrame(controls_inner, fg_color="transparent")
        top.pack(fill="x", pady=(0, 8))

        self.mute_button = ctk.CTkButton(
            top, text="M", width=30, height=24, command=self.toggle_mute,
            fg_color=COLORS["card"], hover_color=COLORS["card_hover"], text_color=COLORS["text"],
            corner_radius=8, font=("Arial", 11, "bold")
        )
        self.mute_button.pack(side="left", padx=(0, 5))

        self.solo_button = ctk.CTkButton(
            top, text="S", width=30, height=24, command=self.toggle_solo,
            fg_color=COLORS["card"], hover_color=COLORS["card_hover"], text_color=COLORS["text"],
            corner_radius=8, font=("Arial", 11, "bold")
        )
        self.solo_button.pack(side="left", padx=(0, 8))

        self.edit_button = ctk.CTkButton(
            top,
            text=t("mixer.edit"),
            width=54,
            height=24,
            command=self.send_to_editor,
            state="normal" if self.state.file_path else "disabled",
            fg_color=COLORS["accent_soft"],
            hover_color=COLORS["accent_soft_2"],
            text_color=COLORS["accent"],
            corner_radius=8,
            font=("Arial", 11, "bold"),
        )
        self.edit_button.pack(side="right", padx=(6, 0))

        self.name_label = ctk.CTkLabel(top, text=self._display_name(), font=("Arial", 13, "bold"), text_color=COLORS["text"], anchor="w")
        self.name_label.pack(side="left", fill="x", expand=True)

        volrow = ctk.CTkFrame(controls_inner, fg_color="transparent")
        volrow.pack(fill="x")

        vol_label = ctk.CTkLabel(volrow, text=t("mixer.volume"), font=FONTS["small"], text_color=COLORS["muted"], width=28)
        vol_label.pack(side="left", padx=(0, 8))

        self.volume_slider = ctk.CTkSlider(
            volrow, from_=0, to=100, width=112, command=self.on_volume,
            progress_color=COLORS["accent"], button_color=COLORS["accent"], button_hover_color=COLORS["accent_hover"]
        )
        self.volume_slider.pack(side="left", padx=(0, 8))
        self.volume_slider.set(self.state.volume * 100)

        self.volume_label = ctk.CTkLabel(volrow, text=f"{int(self.state.volume * 100)}%", font=FONTS["small"], text_color=COLORS["muted"], width=42)
        self.volume_label.pack(side="left")

        self.waveform = StemWaveformCanvas(
            outer,
            self.state.name,
            height=76,
            peaks=[],
        )
        self.waveform.pack(side="left", fill="x", expand=True)
        self.after(120, self._start_plain_waveform_worker)
        self.after(420, self._start_colored_waveform_worker)
        self._refresh_buttons()

    def _start_plain_waveform_worker(self):
        if not self.state.file_path:
            return
        token = hashlib.sha1((str(self.state.file_path) + ":plain").encode("utf-8", errors="ignore")).hexdigest()
        self._plain_waveform_token = token
        threading.Thread(
            target=self._plain_waveform_worker,
            args=(self.state.file_path, token),
            daemon=True,
        ).start()

    def _plain_waveform_worker(self, file_path: str, token: str):
        with WAVEFORM_WORKER_SEMAPHORE:
            values = _build_wav_peaks(file_path)
        if not values:
            return
        try:
            self.after(0, lambda v=values, t=token: self._apply_plain_waveform(v, t))
        except Exception:
            pass

    def _apply_plain_waveform(self, values: list[float], token: str):
        if token != self._plain_waveform_token:
            return
        try:
            if not self.waveform.colored_peaks:
                self.waveform.set_peaks(values)
        except Exception:
            pass

    def _start_colored_waveform_worker(self):
        if not self.state.file_path:
            return
        token = hashlib.sha1(str(self.state.file_path).encode("utf-8", errors="ignore")).hexdigest()
        self._colored_waveform_token = token
        threading.Thread(
            target=self._colored_waveform_worker,
            args=(self.state.file_path, token),
            daemon=True,
        ).start()

    def _colored_waveform_worker(self, file_path: str, token: str):
        with WAVEFORM_WORKER_SEMAPHORE:
            values = _build_colored_wav_peaks(file_path)
        if not values:
            return
        try:
            self.after(0, lambda v=values, t=token: self._apply_colored_waveform(v, t))
        except Exception:
            pass

    def _apply_colored_waveform(self, values: list[dict], token: str):
        if token != self._colored_waveform_token:
            return
        try:
            self.waveform.set_colored_peaks(values)
        except Exception:
            pass

    def _display_name(self):
        names = {
            "vocals": t("stem.vocals"),
            "instrumental": t("stem.instrumental"),
            "drums": t("stem.drums"),
            "bass": t("stem.bass"),
            "other": t("stem.other"),
        }
        return names.get(self.state.name.lower(), self.state.name.title())

    def toggle_mute(self):
        self.state.muted = not self.state.muted
        if self.state.muted:
            self.state.solo = False
        self._refresh_buttons()
        self.on_change(reason="button")

    def toggle_solo(self):
        self.state.solo = not self.state.solo
        if self.state.solo:
            self.state.muted = False
        self._refresh_buttons()
        self.on_change(reason="button")

    def send_to_editor(self):
        if not self.state.file_path:
            return
        self.on_send_to_editor(self.state.file_path, self.state.name)

    def on_volume(self, value):
        self.state.volume = float(value) / 100.0
        label_value = int(float(value))
        if label_value != self._last_volume_label_value:
            self._last_volume_label_value = label_value
            self.volume_label.configure(text=f"{label_value}%")
        self.on_change(reason="volume")

    def apply_mix_state(self, *, muted: bool = False, solo: bool = False, volume: float | None = None):
        self.state.muted = bool(muted)
        self.state.solo = bool(solo)
        if self.state.muted:
            self.state.solo = False
        if volume is not None:
            self.state.volume = max(0.0, min(1.0, float(volume)))
            self.volume_slider.set(self.state.volume * 100)
            self._last_volume_label_value = int(self.state.volume * 100)
            self.volume_label.configure(text=f"{self._last_volume_label_value}%")
        self._refresh_buttons()

    def update_audible_state(
        self,
        any_solo: bool,
        playhead_ratio: float,
        *,
        position: float | None = None,
    ):
        self.is_audible = (self.state.solo if any_solo else not self.state.muted)
        if self.state.muted:
            self.is_audible = False
        self.waveform.set_state(active=self.is_audible, position=position, playhead_ratio=playhead_ratio)
        if self._last_visual_audible != self.is_audible:
            self._last_visual_audible = self.is_audible
            self.configure(fg_color=COLORS["card_2"] if self.is_audible else "#141b2a")
            self.name_label.configure(text_color=COLORS["text"] if self.is_audible else COLORS["muted"])

    def _refresh_buttons(self):
        state = (bool(self.state.muted), bool(self.state.solo))
        if state == self._last_button_state:
            return
        self._last_button_state = state
        self.mute_button.configure(fg_color="#8a3340" if self.state.muted else COLORS["card"], text_color="#ffffff" if self.state.muted else COLORS["text"])
        self.solo_button.configure(fg_color="#d1b23b" if self.state.solo else COLORS["card"], text_color=COLORS["bg"] if self.state.solo else COLORS["text"])


class StemTimelineCanvas(ctk.CTkCanvas):
    def __init__(self, master, height: int = 38):
        super().__init__(master, height=height, bg=COLORS["card_2"], highlightthickness=0, bd=0)
        self.duration = 180.0
        self.position = 0.0
        self.playhead_item = None
        self._last_draw_size: tuple[int, int] | None = None
        self.bind("<Configure>", lambda _event: self.draw_static(force=True))

    def set_duration(self, duration: float):
        self.duration = max(1.0, float(duration or 180.0))
        self._last_draw_size = None
        self.draw_static(force=True)

    def set_position(self, position: float):
        self.position = max(0.0, min(self.duration, float(position or 0.0)))
        self.draw_playhead()

    def set_playhead(self, ratio: float):
        # Compatibilidad con StemResultsPanel antiguo.
        ratio = max(0.0, min(1.0, float(ratio or 0.0)))
        self.position = ratio * self.duration
        self.draw_playhead()

    def x_to_ratio(self, x: float) -> float:
        width = max(1, self.winfo_width())
        return max(0.0, min(1.0, float(x) / float(width)))

    def draw_static(self, force: bool = False):
        width = max(10, self.winfo_width())
        height = max(28, self.winfo_height())
        size = (width, height, round(self.duration, 3))

        if not force and self._last_draw_size == size:
            return
        self._last_draw_size = size

        self.delete("timeline")
        self.delete("playhead")
        self.playhead_item = None

        bg = COLORS["card_2"]
        text = COLORS["muted"]
        tick = "#60708a"
        major = "#7f90aa"

        self.create_rectangle(0, 0, width, height, fill=bg, outline="", tags=("timeline",))

        if self.duration <= 20:
            major_step = 2
            minor_step = 1
        elif self.duration <= 60:
            major_step = 5
            minor_step = 1
        elif self.duration <= 120:
            major_step = 10
            minor_step = 5
        elif self.duration <= 240:
            major_step = 15
            minor_step = 5
        elif self.duration <= 600:
            major_step = 30
            minor_step = 10
        else:
            major_step = 60
            minor_step = 15

        current = 0
        while current <= self.duration + minor_step:
            ratio = current / self.duration if self.duration else 0
            if 0 <= ratio <= 1.0001:
                x = width * ratio
                is_major = current % major_step == 0
                line_h = 18 if is_major else 10
                self.create_line(
                    x, 4, x, 4 + line_h,
                    fill=major if is_major else tick,
                    width=1,
                    tags=("timeline",),
                )
                if is_major:
                    self.create_text(
                        x + 2,
                        height - 9,
                        text=format_time(current),
                        fill=text,
                        anchor="w",
                        font=("Arial", 10),
                        tags=("timeline",),
                    )
            current += minor_step

        self.draw_playhead()

    def draw_playhead(self):
        width = max(10, self.winfo_width())
        height = max(28, self.winfo_height())
        ratio = self.position / self.duration if self.duration else 0.0
        if ratio < 0.0 or ratio > 1.0:
            self.delete("playhead")
            self.playhead_item = None
            return
        x = width * max(0.0, min(1.0, ratio))

        if self.playhead_item is None:
            self.playhead_item = self.create_line(
                x, -8, x, height + 8,
                fill="#ffffff",
                width=2,
                tags=("playhead",),
            )
            self.create_polygon(
                x - 6, 0,
                x + 6, 0,
                x, 8,
                fill="#ffffff",
                outline="",
                tags=("playhead", "playhead_head"),
            )
        else:
            try:
                self.coords(self.playhead_item, x, -8, x, height + 8)
                heads = self.find_withtag("playhead_head")
                for item in heads:
                    self.coords(item, x - 6, 0, x + 6, 0, x, 8)
                self.tag_raise("playhead")
            except Exception:
                self.delete("playhead")
                self.playhead_item = None
                self.draw_playhead()

    def draw(self):
        self.draw_static(force=True)



class StemStreamMixer:
    """
    Motor de reproducción multipista del separador.

    Estrategia:
    - Convierte cada stem a WAV PCM s16 stereo con la frecuencia del mixer de pygame.
    - Lee chunks pequeños desde disco.
    - Mezcla en Python aplicando mute/solo/volumen.
    - Reproduce un único stream mezclado por pygame.mixer.Channel.
    - Soporta play, pause/stop y seek.
    """

    CHUNK_MS = 160
    CHANNEL_ID = 7
    OUTPUT_LATENCY_SECONDS = 0.10

    def __init__(self, log_callback=None):
        self.log_callback = log_callback or (lambda text: None)
        self.stem_paths: dict[str, str] = {}
        self.normalized_paths: dict[str, str] = {}
        self.wave_files: dict[str, wave.Wave_read] = {}
        self.channel = None
        self.rate = 44100
        self.channels = 2
        self.sampwidth = 2
        self.chunk_frames = int(self.rate * self.CHUNK_MS / 1000)
        self.position = 0.0
        self.read_position = 0.0
        self.play_start_position = 0.0
        self.play_wall_time: float | None = None
        self.output_latency_seconds = self.OUTPUT_LATENCY_SECONDS
        self.playing = False
        self.finished = False
        self._last_error_logged = False
        self._sound_refs: list[pygame.mixer.Sound] = []
        self._lock = threading.RLock()
        self._feeder_stop = threading.Event()
        self._feeder_thread: threading.Thread | None = None

    def configure(self, stem_paths: dict[str, str | None]):
        self.stop()
        self.stem_paths = {k: v for k, v in (stem_paths or {}).items() if v and Path(v).exists()}
        self.normalized_paths = {}
        self.position = 0.0
        self.read_position = 0.0
        self.play_start_position = 0.0
        self.play_wall_time = None
        self.finished = False

    def available(self) -> bool:
        return bool(self.stem_paths)

    def is_prepared(self) -> bool:
        if not self.stem_paths:
            return False
        if set(self.normalized_paths.keys()) != set(self.stem_paths.keys()):
            return False
        return all(
            Path(path).exists() and Path(path).stat().st_size > 44
            for path in self.normalized_paths.values()
        )

    def _log(self, text: str):
        try:
            self.log_callback(text)
        except Exception:
            pass

    def _ensure_mixer(self):
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)

        init = pygame.mixer.get_init()
        if init:
            self.rate = int(init[0] or 44100)
            self.channels = int(init[2] or 2)
        else:
            self.rate = 44100
            self.channels = 2

        # Este motor mezcla siempre en s16.
        self.sampwidth = 2
        self.chunk_frames = max(1024, int(self.rate * self.CHUNK_MS / 1000))

        try:
            pygame.mixer.set_num_channels(max(16, pygame.mixer.get_num_channels()))
        except Exception:
            pass
        self.channel = pygame.mixer.Channel(self.CHANNEL_ID)

    def _cache_path_for(self, source: str) -> Path:
        src = Path(source)
        key = hashlib.sha1(str(src.resolve()).encode("utf-8", "ignore")).hexdigest()[:16]
        cache_dir = Path(PLAYER_TEMP_FOLDER) / "stem_mixer_pcm"
        ensure_dir(str(cache_dir))
        return cache_dir / f"{key}_{src.stem}.pcm16.wav"

    def prepare(self) -> bool:
        if not self.stem_paths:
            return False

        if self.is_prepared():
            return True

        self._ensure_mixer()
        ffmpeg = get_ffmpeg_executable()

        for stem, source in self.stem_paths.items():
            target = self._cache_path_for(source)
            self.normalized_paths[stem] = str(target)
            if target.exists() and target.stat().st_size > 44:
                continue

            cmd = [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(source),
                "-ac",
                str(self.channels),
                "-ar",
                str(self.rate),
                "-sample_fmt",
                "s16",
                str(target),
            ]
            try:
                subprocess.run(
                    cmd,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=get_subprocess_creationflags(),
                    startupinfo=get_subprocess_startupinfo(),
                )
            except Exception as exc:
                self._log(f"[STEMS_AUDIO] No se pudo preparar stem {stem}: {exc}")
                return False

        self._log(
            f"[STEMS_AUDIO] preparado stems={len(self.normalized_paths)} "
            f"rate={self.rate} channels={self.channels}"
        )
        return True

    def _close_waves(self):
        for wf in list(self.wave_files.values()):
            try:
                wf.close()
            except Exception:
                pass
        self.wave_files = {}

    def _open_waves_at(self, seconds: float):
        self._close_waves()
        frame = max(0, int(seconds * self.rate))
        self.read_position = max(0.0, float(seconds or 0.0))
        for stem, path in self.normalized_paths.items():
            try:
                wf = wave.open(path, "rb")
                if wf.getsampwidth() != 2:
                    wf.close()
                    continue
                if wf.getnchannels() != self.channels:
                    wf.close()
                    continue
                if wf.getframerate() != self.rate:
                    wf.close()
                    continue
                wf.setpos(min(frame, max(0, wf.getnframes() - 1)))
                self.wave_files[stem] = wf
            except Exception as exc:
                if not self._last_error_logged:
                    self._log(f"[STEMS_AUDIO] Error abriendo stem normalizado: {exc}")
                    self._last_error_logged = True

    def play(self, seconds: float, state_provider) -> bool:
        if not self.prepare():
            return False

        self.stop(keep_config=True)
        self._ensure_mixer()
        self.position = max(0.0, float(seconds or 0.0))
        self.play_start_position = self.position
        self.play_wall_time = None
        self.finished = False
        self.playing = True
        try:
            with self._lock:
                self._open_waves_at(self.position)
                first = self._build_chunk(state_provider)
                if not first:
                    self.playing = False
                    return False

                self._sound_refs = []
                self.channel.play(first)
                self.play_wall_time = time.perf_counter()
                self._keep_sound_ref(first)

                next_chunk = self._build_chunk(state_provider)
                if next_chunk:
                    self.channel.queue(next_chunk)
                    self._keep_sound_ref(next_chunk)

            self._log(f"[STEMS_AUDIO] play position={self.position:.2f}s")
            self._start_feeder(state_provider)
            return True
        except Exception as exc:
            self._log(f"[STEMS_AUDIO] Error reproduciendo stems: {exc}")
            self.playing = False
            return False

    def seek(self, seconds: float, state_provider):
        if not self.playing:
            self.position = max(0.0, float(seconds or 0.0))
            return
        try:
            with self._lock:
                if self.channel:
                    self.channel.stop()
                self.position = max(0.0, float(seconds or 0.0))
                self.play_start_position = self.position
                self.play_wall_time = None
                self._open_waves_at(self.position)
                first = self._build_chunk(state_provider)
                if first and self.channel:
                    self._sound_refs = []
                    self.channel.play(first)
                    self.play_wall_time = time.perf_counter()
                    self._keep_sound_ref(first)

                    next_chunk = self._build_chunk(state_provider)
                    if next_chunk:
                        self.channel.queue(next_chunk)
                        self._keep_sound_ref(next_chunk)
        except Exception:
            pass

    def pause(self):
        self.stop(keep_config=True)

    def stop(self, keep_config: bool = False):
        self._stop_feeder()
        self.playing = False
        self.finished = False
        self.play_wall_time = None
        try:
            with self._lock:
                if self.channel:
                    self.channel.stop()
        except Exception:
            pass
        self._sound_refs = []
        self._close_waves()
        if not keep_config:
            self.stem_paths = {}
            self.normalized_paths = {}

    def _start_feeder(self, state_provider):
        self._stop_feeder()
        self._feeder_stop = threading.Event()
        stop_event = self._feeder_stop
        self._feeder_thread = threading.Thread(
            target=self._feeder_loop,
            args=(state_provider, stop_event),
            name="StemMixerAudioFeeder",
            daemon=True,
        )
        self._feeder_thread.start()

    def _stop_feeder(self):
        self._feeder_stop.set()
        thread = self._feeder_thread
        self._feeder_thread = None
        if thread and thread.is_alive() and thread is not threading.current_thread():
            try:
                thread.join(timeout=0.6)
            except Exception:
                pass

    def _feeder_loop(self, state_provider, stop_event: threading.Event):
        """
        Mantiene la cola de pygame llena desde un hilo.

        El playhead visual sigue dependiendo de Tk, pero el audio no. Si Tk se
        queda ocupado dibujando la waveform del editor, este feeder puede seguir
        mezclando y encolando chunks para que el mixer no haga dropout.
        """
        while not stop_event.is_set():
            if not self.playing or self.finished or not self.channel:
                break

            try:
                queued = self.channel.get_queue()
            except Exception:
                queued = None

            if queued is None:
                try:
                    with self._lock:
                        if not self.playing or self.finished or not self.channel:
                            break
                        chunk = self._build_chunk(state_provider)
                        if chunk:
                            self.channel.queue(chunk)
                            self._keep_sound_ref(chunk)
                        else:
                            self.finished = True
                            self.playing = False
                            break
                except Exception as exc:
                    if not self._last_error_logged:
                        self._log(f"[STEMS_AUDIO] Error en feeder: {exc}")
                        self._last_error_logged = True
                    self.playing = False
                    break

            stop_event.wait(0.012)

    def _read_stem_samples(self, wf: wave.Wave_read) -> array:
        raw = wf.readframes(self.chunk_frames)
        expected_samples = self.chunk_frames * self.channels
        samples = array("h")
        if raw:
            samples.frombytes(raw)
        if len(samples) < expected_samples:
            samples.extend([0] * (expected_samples - len(samples)))
        elif len(samples) > expected_samples:
            del samples[expected_samples:]
        return samples

    def _keep_sound_ref(self, sound):
        # pygame puede cortar audio si el Sound se queda sin referencia viva.
        try:
            self._sound_refs.append(sound)
            if len(self._sound_refs) > 32:
                del self._sound_refs[:16]
        except Exception:
            pass

    def _build_chunk(self, state_provider):
        if not self.wave_files:
            self.finished = True
            return None

        try:
            states = state_provider()
        except Exception:
            states = {}

        if np is not None:
            return self._build_chunk_numpy(states)

        total_samples = self.chunk_frames * self.channels
        mixed = [0] * total_samples

        active_files = 0
        any_file_has_more_audio = False

        for stem, wf in list(self.wave_files.items()):
            state = states.get(stem, {})
            audible = bool(state.get("audible", True))
            volume = float(state.get("volume", 1.0))

            try:
                before = wf.tell()
                samples = self._read_stem_samples(wf)
                after = wf.tell()
                if before < wf.getnframes() and after > before:
                    any_file_has_more_audio = True
            except Exception:
                continue

            # Importante:
            # Un chunk puede ser silencio real, sobre todo si hay solo de voces o intros.
            # Eso NO significa final de canción. Solo paramos cuando todos los WAV llegaron a EOF.
            active_files += 1

            if not audible or volume <= 0.001:
                continue

            if volume == 1.0:
                for i, sample in enumerate(samples):
                    mixed[i] += sample
            else:
                for i, sample in enumerate(samples):
                    mixed[i] += int(sample * volume)

        if active_files == 0 or not any_file_has_more_audio:
            self.finished = True
            return None

        out = array("h")
        for value in mixed:
            if value > 32767:
                value = 32767
            elif value < -32768:
                value = -32768
            out.append(value)

        self.read_position += self.CHUNK_MS / 1000.0
        try:
            return pygame.mixer.Sound(buffer=out.tobytes())
        except Exception as exc:
            if not self._last_error_logged:
                self._log(f"[STEMS_AUDIO] Error creando chunk de audio: {exc}")
                self._last_error_logged = True
            return None

    def _build_chunk_numpy(self, states):
        total_samples = self.chunk_frames * self.channels
        mixed = np.zeros(total_samples, dtype=np.int32)

        active_files = 0
        any_file_has_more_audio = False

        for stem, wf in list(self.wave_files.items()):
            state = states.get(stem, {})
            audible = bool(state.get("audible", True))
            volume = float(state.get("volume", 1.0))

            try:
                before = wf.tell()
                raw = wf.readframes(self.chunk_frames)
                after = wf.tell()
                if before < wf.getnframes() and after > before:
                    any_file_has_more_audio = True
            except Exception:
                continue

            active_files += 1

            if not raw or not audible or volume <= 0.001:
                continue

            samples = np.frombuffer(raw, dtype="<i2").astype(np.int32, copy=False)
            if samples.size <= 0:
                continue
            if samples.size > total_samples:
                samples = samples[:total_samples]

            if volume == 1.0:
                mixed[: samples.size] += samples
            else:
                mixed[: samples.size] += (samples * volume).astype(np.int32, copy=False)

        if active_files == 0 or not any_file_has_more_audio:
            self.finished = True
            return None

        self.read_position += self.CHUNK_MS / 1000.0
        try:
            pcm = np.clip(mixed, -32768, 32767).astype("<i2", copy=False).tobytes()
            return pygame.mixer.Sound(buffer=pcm)
        except Exception as exc:
            if not self._last_error_logged:
                self._log(f"[STEMS_AUDIO] Error creando chunk de audio rapido: {exc}")
                self._last_error_logged = True
            return None

    def tick(self, state_provider) -> bool:
        if not self.playing or self.finished or not self.channel:
            return False

        if self.play_wall_time is not None:
            elapsed = max(0.0, time.perf_counter() - self.play_wall_time - self.output_latency_seconds)
            self.position = self.play_start_position + elapsed

        return True


class StemResultsPanel(ctk.CTkFrame):
    """
    Panel que une UI, transporte y exportación del mixer de stems.

    `StemStreamMixer` se encarga del audio; este panel mantiene estado visual,
    filas, presets y sincronización de playhead. MainWindow le avisa cuando otro
    reproductor toma foco mediante `external_stop`.
    """

    DEMO_DURATION = 180.0
    TRACK_LEFT_OFFSET = 246
    TRACK_RIGHT_OFFSET = 12

    def __init__(self, master, log_callback=None, on_play_start=None, audio_session=None, on_send_stem_to_editor=None):
        super().__init__(master, fg_color="transparent")
        self.log_callback = log_callback or (lambda text: None)
        self.on_play_start = on_play_start or (lambda: None)
        self.on_send_stem_to_editor = on_send_stem_to_editor or (lambda _path, _stem: None)
        self.audio_session = audio_session
        self.audio_engine = StemStreamMixer(log_callback=self.log_callback)
        self.icons = IconStore()
        self.rows: list[StemTrackRow] = []
        self.output_dir: str | None = None
        self.is_playing = False
        self.position = 0.0
        self.duration = self.DEMO_DURATION
        self._last_tick = None
        self._tick_after_id = None
        self._current_transport_visual = None
        self._audio_prepare_running = False
        self._audio_prepare_ready = False
        self._audio_prepare_autoplay = False
        self._audio_prepare_token = 0
        self._export_running = False
        self._last_time_label_text = None
        self._mix_state_snapshot: dict[str, dict] = {}
        self._mix_apply_after_id = None
        self._last_logged_mix_state = None
        self._build_empty()

    def _build_empty(self):
        self.empty_label = ctk.CTkLabel(self, text=t("mixer.empty"), font=FONTS["small"], text_color=COLORS["muted"], anchor="w")
        self.empty_label.pack(fill="x", pady=(6, 0))

    def _button_image_kwargs(self, icon_name: str, fallback_text: str, size=(18, 18), variant: str = "black"):
        try:
            icon = self.icons.get(icon_name, size=size, variant=variant)
        except Exception:
            icon = None
        if icon:
            return {"image": icon, "text": ""}
        return {"image": None, "text": fallback_text}

    def _set_audio_status(self, text: str, *, color: str | None = None):
        if hasattr(self, "audio_status_label"):
            self.audio_status_label.configure(text=text, text_color=color or COLORS["muted"])

    def _start_audio_prepare(self, *, autoplay: bool = False):
        if not self.audio_engine.available():
            self._audio_prepare_ready = False
            self._set_audio_status(t("mixer.audio_unavailable"))
            return

        if self.audio_engine.is_prepared():
            self._audio_prepare_ready = True
            self._set_audio_status(t("mixer.audio_ready"), color=COLORS["accent"])
            if autoplay:
                self.after(0, self.play)
            return

        if self._audio_prepare_running:
            if autoplay:
                self._audio_prepare_autoplay = True
            self._set_audio_status(t("mixer.audio_preparing_dots"))
            return

        self._audio_prepare_token += 1
        token = self._audio_prepare_token
        self._audio_prepare_running = True
        self._audio_prepare_ready = False
        self._audio_prepare_autoplay = bool(autoplay)
        self._set_audio_status(t("mixer.audio_preparing_dots"))

        def worker():
            ok = False
            error = ""
            try:
                ok = self.audio_engine.prepare()
            except Exception as exc:
                error = str(exc)
            self.after(0, lambda: self._finish_audio_prepare(token, ok, error, autoplay))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_audio_prepare(self, token: int, ok: bool, error: str, autoplay: bool):
        if token != self._audio_prepare_token:
            return

        self._audio_prepare_running = False
        self._audio_prepare_ready = bool(ok)
        should_autoplay = bool(autoplay or self._audio_prepare_autoplay)
        self._audio_prepare_autoplay = False

        if ok:
            self._set_audio_status(t("mixer.audio_ready"), color=COLORS["accent"])
            if should_autoplay:
                self.play()
        else:
            self._set_audio_status(t("mixer.audio_unavailable"), color=COLORS["error"])
            if error:
                self.log_callback(f"[STEMS_AUDIO] Preparacion fallida: {error}")

    def _set_transport_visual(self, playing: bool):
        if not hasattr(self, "play_button"):
            return
        desired = "pause" if playing else "play"
        if self._current_transport_visual == desired:
            return
        self._current_transport_visual = desired

        if hasattr(self.play_button, "set_playing"):
            self.play_button.configure(
                fg_color=COLORS["text_strong"],
                hover_color="#DCE3EB",
                icon_color=COLORS["bg"],
            )
            self.play_button.set_playing(playing)
            return

        try:
            icon = self.icons.get(desired, size=(18, 18), variant="black")
        except Exception:
            icon = None

        self._transport_icon_ref = icon
        if hasattr(self.play_button, "set_icon"):
            self.play_button.set_icon(image=icon, text="" if icon is not None else ("⏸" if playing else "▶"))
        else:
            self.play_button.configure(image=icon, text="" if icon is not None else ("⏸" if playing else "▶"))

    def show_results(self, stems: list[str], output_dir: str | None = None, duration: float | None = None):
        self.stop()
        for child in self.winfo_children():
            child.destroy()
        self.rows.clear()
        self._mix_state_snapshot = {}
        self.output_dir = output_dir
        self.position = 0.0
        self._last_time_label_text = None
        self._audio_prepare_running = False
        self._audio_prepare_ready = False
        self._audio_prepare_autoplay = False
        self._audio_prepare_token += 1

        stem_paths: dict[str, str | None] = {}
        if output_dir:
            base = Path(output_dir)
            for stem in stems:
                direct = base / f"{stem}.wav"
                if direct.exists():
                    stem_paths[stem] = str(direct)
                else:
                    matches = list(base.rglob(f"{stem}.wav"))
                    stem_paths[stem] = str(matches[0]) if matches else None

        self.audio_engine.configure(stem_paths)

        detected_duration = None
        for stem in stems:
            detected_duration = _get_wav_duration(stem_paths.get(stem))
            if detected_duration:
                break

        self.duration = float(duration or detected_duration or self.DEMO_DURATION)
        real_count = sum(1 for stem in stems if stem_paths.get(stem))
        self._using_real_waveforms = real_count > 0
        try:
            self.log_callback(
                f"[STEMS] Mixer waveforms: reales={real_count}/{len(stems)} "
                f"duracion={self.duration:.2f}s salida={output_dir}"
            )
        except Exception:
            pass

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", pady=(6, 2))
        ctk.CTkLabel(header, text=t("mixer.title"), font=("Arial", 16, "bold"), text_color=COLORS["text"]).pack(side="left")
        status_text = "WAV reales" if self._using_real_waveforms else "onda de referencia"
        status_color = COLORS["accent"] if self._using_real_waveforms else COLORS["muted"]
        ctk.CTkLabel(
            header,
            text=f" - {status_text}",
            font=FONTS["small"],
            text_color=status_color,
        ).pack(side="left", padx=(6, 0))
        self.audio_status_label = ctk.CTkLabel(
            header,
            text=t("mixer.audio_preparing_dots") if self.audio_engine.available() else t("mixer.audio_unavailable"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.audio_status_label.pack(side="left", padx=(10, 0))

        self.export_mix_button = ctk.CTkButton(
            header,
            text=t("mixer.export_mix"),
            width=135,
            height=30,
            command=self.export_mix,
            state="normal" if self._using_real_waveforms else "disabled",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            corner_radius=12,
            font=FONTS["button"],
        )
        self.export_mix_button.pack(side="right", padx=(10, 0))

        if output_dir:
            ctk.CTkButton(
                header,
                text=t("common.open_folder"),
                image=self.icons.get("open_folder", size=(16, 16), variant="cyan"),
                compound="left",
                width=130,
                height=30,
                command=lambda: open_folder(output_dir),
                fg_color=COLORS["card_2"],
                hover_color=COLORS["card_hover"],
                text_color=COLORS["text"],
                corner_radius=12,
                font=FONTS["button"],
            ).pack(side="right")

        preset_row = ctk.CTkFrame(self, fg_color="transparent")
        preset_row.pack(fill="x", pady=(2, 6))

        ctk.CTkLabel(
            preset_row,
            text=t("mixer.presets"),
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(side="left", padx=(0, 8))

        for label, preset in (
            ("Full mix", "full"),
            ("Instrumental", "instrumental"),
            ("Acapella", "acapella"),
            ("Drums + Bass", "drums_bass"),
        ):
            ctk.CTkButton(
                preset_row,
                text=label,
                width=110,
                height=28,
                command=lambda p=preset: self.apply_mix_preset(p),
                fg_color=COLORS["card_2"],
                hover_color=COLORS["card_hover"],
                text_color=COLORS["text"],
                corner_radius=10,
                font=FONTS["button"],
            ).pack(side="left", padx=(0, 8))

        transport = ctk.CTkFrame(self, fg_color="transparent", height=46)
        transport.pack(fill="x", pady=(0, 0))
        transport.pack_propagate(False)

        # Columna izquierda igual que la columna de controles de cada stem.
        # Así la regla empieza exactamente donde empiezan las waveforms.
        transport_controls = ctk.CTkFrame(
            transport,
            fg_color="transparent",
            width=self.TRACK_LEFT_OFFSET,
        )
        transport_controls.pack(side="left", fill="y", padx=(0, 0))
        transport_controls.pack_propagate(False)

        transport_inner = ctk.CTkFrame(transport_controls, fg_color="transparent")
        transport_inner.place(relx=0.0, rely=0.5, anchor="w", relwidth=1.0)

        self.play_button = FastTransportButton(
            transport_inner,
            width=32,
            height=32,
            command=self.toggle_play,
            mode="play",
            fg_color=COLORS["text_strong"],
            hover_color="#DCE3EB",
            icon_color=COLORS["bg"],
            corner_radius=16,
            border_width=0,
        )
        self.play_button.pack(side="left", padx=(0, 7))

        try:
            stop_icon = self.icons.get("stop", size=(15, 15), variant="white")
        except Exception:
            stop_icon = None

        self.stop_button = FastTransportButton(
            transport_inner,
            width=32,
            height=32,
            command=self.stop,
            mode="stop",
            image=stop_icon,
            text="" if stop_icon is not None else "■",
            fg_color=COLORS["card_2"],
            hover_color=COLORS["card_hover"],
            icon_color=COLORS["accent"],
            text_color=COLORS["accent"],
            corner_radius=16,
            font=("Arial", 14, "bold"),
            border_width=1,
            border_color=COLORS["border"],
        )
        self._stop_icon_ref = stop_icon
        self.stop_button.pack(side="left", padx=(0, 8))

        self.time_label = ctk.CTkLabel(
            transport_inner,
            text=f"0:00 / {format_time(self.duration)}",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            width=118,
            anchor="w",
        )
        self.time_label.pack(side="left")

        self.timeline = StemTimelineCanvas(transport)
        self.timeline.set_duration(self.duration)
        self.timeline.pack(side="left", fill="x", expand=True)
        self.timeline.bind("<Button-1>", self._on_seek)
        self.timeline.bind("<B1-Motion>", self._on_seek)

        # Igualamos el margen derecho real de las waveforms.
        # Sin esto la regla era unos píxeles más larga y el playhead se adelantaba poco a poco.
        timeline_right_spacer = ctk.CTkFrame(
            transport,
            fg_color="transparent",
            width=self.TRACK_RIGHT_OFFSET,
        )
        timeline_right_spacer.pack(side="left")
        timeline_right_spacer.pack_propagate(False)

        for stem in stems:
            row = StemTrackRow(
                self,
                StemRowState(name=stem, file_path=stem_paths.get(stem)),
                on_change=self._on_row_change,
                on_send_to_editor=self.on_send_stem_to_editor,
            )
            row.waveform.set_viewport(
                duration=self.duration,
                view_start=0.0,
                view_duration=self.duration,
            )
            row.pack(fill="x", pady=(0, 4))
            self.rows.append(row)

        # v36.10.5:
        # Volvemos al enfoque estable: una línea por timeline y una línea por cada pista.
        # Todas usan el mismo ratio, así quedan sincronizadas sin overlays globales.
        self._set_transport_visual(False)
        self._update_mix_state_snapshot()
        self._refresh_all_rows()
        self._start_audio_prepare()

    def _add_next_stem_row(self):
        pending = getattr(self, "_pending_stems", [])
        if not pending:
            self._update_mix_state_snapshot()
            self._refresh_all_rows()
            self._start_audio_prepare()
            return

        stem = pending.pop(0)
        stem_paths = getattr(self, "_pending_stem_paths", {})
        row_start = time.perf_counter()
        row = StemTrackRow(
            self,
            StemRowState(name=stem, file_path=stem_paths.get(stem)),
            on_change=self._on_row_change,
            on_send_to_editor=self.on_send_stem_to_editor,
        )
        row.waveform.set_viewport(
            duration=self.duration,
            view_start=0.0,
            view_duration=self.duration,
        )
        row.pack(fill="x", pady=(0, 4))
        self.rows.append(row)
        self._update_mix_state_snapshot()
        self._refresh_all_rows()
        log_to_file(f"[STEMS] mixer row added stem={stem} elapsed={time.perf_counter() - row_start:.3f}s remaining={len(pending)}")
        self.after(25, self._add_next_stem_row)

    def toggle_play(self):
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def _stem_audio_state(self) -> dict[str, dict]:
        return {stem: values.copy() for stem, values in self._mix_state_snapshot.items()}

    def _update_mix_state_snapshot(self):
        any_solo = any(r.state.solo for r in self.rows)
        state = {}
        for row in self.rows:
            audible = (row.state.solo if any_solo else not row.state.muted)
            if row.state.muted:
                audible = False
            state[row.state.name] = {
                "audible": audible,
                "volume": max(0.0, min(1.0, float(row.state.volume))),
            }
        self._mix_state_snapshot = state
        return state

    def apply_mix_preset(self, preset: str):
        names = {row.state.name.lower(): row for row in self.rows}

        for row in self.rows:
            row.apply_mix_state(muted=False, solo=False, volume=1.0)

        if preset == "instrumental":
            for row in self.rows:
                if row.state.name.lower() == "vocals":
                    row.apply_mix_state(muted=True, solo=False)
        elif preset == "acapella":
            if "vocals" in names:
                names["vocals"].apply_mix_state(muted=False, solo=True)
            else:
                self.log_callback("[STEMS] Preset Acapella: no hay stem vocals.")
        elif preset == "drums_bass":
            targets = {"drums", "bass"}
            found = False
            for row in self.rows:
                if row.state.name.lower() in targets:
                    row.apply_mix_state(muted=False, solo=True)
                    found = True
            if not found:
                self.log_callback("[STEMS] Preset Drums + Bass: no hay stems drums/bass.")

        self._update_mix_state_snapshot()
        self._refresh_all_rows()
        self._apply_audio_state_now()
        self.log_callback(f"[STEMS] Preset aplicado: {preset}")

    def _exportable_rows(self):
        any_solo = any(row.state.solo for row in self.rows)
        selected = []
        for row in self.rows:
            path = row.state.file_path
            if not path or not Path(path).exists():
                continue
            audible = row.state.solo if any_solo else not row.state.muted
            if row.state.muted:
                audible = False
            volume = max(0.0, min(1.0, float(row.state.volume)))
            if audible and volume > 0.001:
                selected.append((row.state.name, path, volume))
        return selected

    def export_mix(self):
        if self._export_running:
            return

        rows = self._exportable_rows()
        if not rows:
            self._set_audio_status("Export: sin stems audibles", color=COLORS["error"])
            self.log_callback("[STEMS_EXPORT] No hay stems audibles para exportar.")
            return

        default_dir = self.output_dir or str(Path.home())
        default_name = "stem_mix.wav"
        if self.output_dir:
            default_name = f"{Path(self.output_dir).name}_mix.wav"

        output_path = filedialog.asksaveasfilename(
            title=t("mixer.export_title"),
            initialdir=default_dir,
            initialfile=default_name,
            defaultextension=".wav",
            filetypes=[
                ("WAV sin perdida", "*.wav"),
                ("MP3", "*.mp3"),
            ],
        )
        if not output_path:
            return
        if not Path(output_path).suffix:
            output_path = f"{output_path}.wav"

        self._export_running = True
        self.export_mix_button.configure(state="disabled", text="Exportando...")
        self._set_audio_status("Export: mezclando...")
        self.log_callback(
            "[STEMS_EXPORT] Exportando mezcla: "
            + ", ".join(f"{name}@{int(volume * 100)}%" for name, _path, volume in rows)
        )
        threading.Thread(
            target=self._export_mix_worker,
            args=(rows, output_path),
            daemon=True,
        ).start()

    def _export_mix_worker(self, rows, output_path: str):
        try:
            cmd = self._build_export_command(rows, output_path)
            completed = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
                creationflags=get_subprocess_creationflags(),
                startupinfo=get_subprocess_startupinfo(),
            )
            if completed.returncode != 0 or not Path(output_path).exists():
                error = (completed.stderr or completed.stdout or "FFmpeg no genero el archivo.").strip()
                raise RuntimeError(error[-600:] if error else "FFmpeg no genero el archivo.")
            self.after(0, lambda p=output_path: self._export_mix_finished(p))
        except Exception as exc:
            message = str(exc)
            self.after(0, lambda m=message: self._export_mix_failed(m))

    def _build_export_command(self, rows, output_path: str) -> list[str]:
        cmd = [get_ffmpeg_executable(), "-y"]
        for _name, path, _volume in rows:
            cmd.extend(["-i", str(path)])

        filter_parts = []
        labels = []
        for index, (name, _path, volume) in enumerate(rows):
            label = f"a{index}"
            safe_volume = max(0.0, min(1.0, float(volume)))
            filter_parts.append(f"[{index}:a]volume={safe_volume:.4f}[{label}]")
            labels.append(f"[{label}]")

        if len(labels) == 1:
            filter_parts.append(f"{labels[0]}alimiter=limit=0.98[out]")
        else:
            filter_parts.append(
                f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0,"
                "alimiter=limit=0.98[out]"
            )

        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]"])
        suffix = Path(output_path).suffix.lower()
        if suffix == ".mp3":
            cmd.extend(["-codec:a", "libmp3lame", "-q:a", "2"])
        else:
            cmd.extend(["-codec:a", "pcm_s16le"])
        cmd.append(str(output_path))
        return cmd

    def _export_mix_finished(self, output_path: str):
        self._export_running = False
        if hasattr(self, "export_mix_button"):
            self.export_mix_button.configure(state="normal", text=t("mixer.export_mix"))
        self._set_audio_status("Export: listo", color=COLORS["accent"])
        self.log_callback(f"[STEMS_EXPORT] Mezcla exportada: {output_path}")

    def _export_mix_failed(self, message: str):
        self._export_running = False
        if hasattr(self, "export_mix_button"):
            self.export_mix_button.configure(state="normal", text=t("mixer.export_mix"))
        self._set_audio_status("Export: error", color=COLORS["error"])
        self.log_callback(f"[STEMS_EXPORT] Error exportando mezcla: {message}")

    def play(self):
        # Si hay player/editor sonando, se paran antes de que el mixer tome foco.
        try:
            self.on_play_start()
        except Exception:
            pass

        started = False
        if self.audio_engine.available():
            if not self.audio_engine.is_prepared():
                self._start_audio_prepare(autoplay=True)
                return
            started = self.audio_engine.play(self.position, self._stem_audio_state)

        if not started:
            self.log_callback("[STEMS_AUDIO] No hay WAV reales reproducibles. Se mantiene play visual.")
        else:
            try:
                if self.audio_session:
                    self.audio_session.claim("stems", self.output_dir, reason="stems_play")
            except Exception:
                pass

        self.is_playing = True
        self._last_tick = time.perf_counter()
        self._set_transport_visual(True)
        self.log_callback("[STEMS] Mixer play sincronizado")
        self._schedule_tick()

    def pause(self):
        self.is_playing = False
        self._cancel_pending_mix_apply()
        if self._tick_after_id:
            try:
                self.after_cancel(self._tick_after_id)
            except Exception:
                pass
            self._tick_after_id = None
        try:
            self.audio_engine.pause()
        except Exception:
            pass
        try:
            if self.audio_session:
                self.audio_session.release("stems", reason="stems_pause")
        except Exception:
            pass
        self._set_transport_visual(False)
        self.log_callback("[STEMS] Mixer pause")

    def external_stop(self):
        """Lo llama el reproductor/editor cuando toman foco de audio."""
        if self.is_playing:
            self.pause()
        else:
            try:
                self.audio_engine.pause()
            except Exception:
                pass
            self._set_transport_visual(False)

    def stop(self):
        self.is_playing = False
        self.position = 0.0
        self._last_tick = None
        self._cancel_pending_mix_apply()
        try:
            self.audio_engine.stop(keep_config=True)
        except Exception:
            pass
        try:
            if self.audio_session:
                self.audio_session.release("stems", reason="stems_stop")
        except Exception:
            pass
        if self._tick_after_id:
            try:
                self.after_cancel(self._tick_after_id)
            except Exception:
                pass
            self._tick_after_id = None
        self._set_transport_visual(False)
        if hasattr(self, "duration"):
            self._refresh_all_rows()

    def _schedule_tick(self):
        if not self.is_playing:
            return
        self._tick()
        self._tick_after_id = self.after(30, self._schedule_tick)

    def _tick(self):
        now = time.perf_counter()
        if self._last_tick is None:
            self._last_tick = now
        delta = now - self._last_tick
        self._last_tick = now

        engine_active = False
        try:
            engine_active = self.audio_engine.tick(self._stem_audio_state)
        except Exception:
            engine_active = False

        # Si el motor real está activo, tomamos su posición aproximada por chunks.
        # Si no hay WAV, mantenemos modo visual de respaldo.
        if engine_active:
            self.position = self.audio_engine.position
        else:
            self.position += delta

        if self.position >= self.duration:
            self.position = self.duration
            self.pause()
        self._refresh_all_rows()

    def _on_seek(self, event):
        try:
            ratio = self.timeline.x_to_ratio(event.x)
        except Exception:
            width = max(1, self.timeline.winfo_width()) if hasattr(self, "timeline") else 1
            ratio = max(0.0, min(1.0, float(event.x) / float(width)))
        self.position = max(0.0, min(self.duration, ratio * self.duration))
        self._last_tick = time.perf_counter()
        if self.is_playing:
            try:
                self.audio_engine.seek(self.position, self._stem_audio_state)
            except Exception:
                pass
        self._refresh_all_rows()

    def _refresh_all_rows(self):
        duration = getattr(self, "duration", self.DEMO_DURATION)
        ratio = max(0.0, min(1.0, self.position / duration)) if duration else 0.0
        if hasattr(self, 'timeline'):
            try:
                self.timeline.set_playhead(ratio)
            except Exception:
                try:
                    self.timeline.set_position(ratio * duration)
                except Exception:
                    pass
        if hasattr(self, 'time_label'):
            time_text = f"{format_time(self.position)} / {format_time(duration)}"
            if time_text != self._last_time_label_text:
                self.time_label.configure(text=time_text)
                self._last_time_label_text = time_text
        any_solo = any(r.state.solo for r in self.rows)
        for row in self.rows:
            row.update_audible_state(
                any_solo,
                ratio,
                position=self.position,
            )

    def _on_row_change(self, reason: str = 'button'):
        self._update_mix_state_snapshot()
        if reason == 'volume':
            self._schedule_audio_state_apply(delay_ms=45, seek=False)
            return
        self._refresh_all_rows()
        self._schedule_audio_state_apply(delay_ms=1, seek=True)
        solos = [row.state.name for row in self.rows if row.state.solo]
        muted = [row.state.name for row in self.rows if row.state.muted]
        log_state = (tuple(solos), tuple(muted))
        if log_state != self._last_logged_mix_state:
            self._last_logged_mix_state = log_state
            self.log_callback(f"[STEMS] Mixer visual actualizado solo={solos or '-'} mute={muted or '-'}")

    def _cancel_pending_mix_apply(self):
        if not self._mix_apply_after_id:
            return
        try:
            self.after_cancel(self._mix_apply_after_id)
        except Exception:
            pass
        self._mix_apply_after_id = None

    def _schedule_audio_state_apply(self, *, delay_ms: int = 1, seek: bool = True):
        try:
            if self._mix_apply_after_id:
                self.after_cancel(self._mix_apply_after_id)
        except Exception:
            pass
        self._mix_apply_after_id = self.after(
            max(1, int(delay_ms)),
            lambda s=bool(seek): self._apply_audio_state_now(seek=s),
        )

    def _apply_audio_state_now(self, *, seek: bool = True):
        self._mix_apply_after_id = None
        if not self.is_playing:
            return
        if not seek:
            return
        try:
            output_latency = float(getattr(self.audio_engine, "output_latency_seconds", 0.0) or 0.0)
            target_position = min(self.duration, self.position + output_latency)
            self.audio_engine.seek(target_position, self._stem_audio_state)
        except Exception:
            pass
