from __future__ import annotations

from PIL import Image, ImageDraw


WAVEFORM_RENDER_VERSION = "stem_palette_layers_v3"


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value or 0.0)))


def _lerp(a: float, b: float, amount: float) -> float:
    return a + (b - a) * amount


def _hex_to_rgba(value: str, alpha: int) -> tuple[int, int, int, int]:
    value = (value or "#000000").strip().lstrip("#")
    if len(value) != 6:
        return (0, 0, 0, alpha)
    try:
        return (
            int(value[0:2], 16),
            int(value[2:4], 16),
            int(value[4:6], 16),
            alpha,
        )
    except ValueError:
        return (0, 0, 0, alpha)


def _sample(values: list[dict], position: float) -> dict:
    if not values:
        return {"low": 0.0, "mid": 0.0, "high": 0.0, "peak": 0.0}

    last_index = len(values) - 1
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
        "low": _lerp(float(left.get("low", 0.0)), float(right.get("low", 0.0)), amount),
        "mid": _lerp(float(left.get("mid", 0.0)), float(right.get("mid", 0.0)), amount),
        "high": _lerp(float(left.get("high", 0.0)), float(right.get("high", 0.0)), amount),
        "peak": _lerp(float(left.get("peak", 0.0)), float(right.get("peak", 0.0)), amount),
    }


def render_colored_waveform_image(
    values: list[dict],
    *,
    width: int,
    height: int,
    duration: float,
    view_start: float,
    view_duration: float,
    selected: bool = False,
    color_mode: str = "rgb",
    palette: tuple[str, str, str, str] | None = None,
) -> Image.Image:
    width = max(1, int(width))
    height = max(1, int(height))
    if not values or duration <= 0 or view_duration <= 0:
        return Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Tiles grandes durante zoom/follow penalizan mucho si se renderizan a 2x.
    # A partir de este ancho priorizamos fluidez frente a antialias extra.
    scale = 2 if width <= 1800 else 1
    render_w = width * scale
    render_h = height * scale
    image = Image.new("RGBA", (render_w, render_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")

    mode = (color_mode or "rgb").lower()
    if palette:
        low_color = _hex_to_rgba(palette[0], 255 if selected else 224)
        mid_color = _hex_to_rgba(palette[1], 255 if selected else 226)
        high_color = _hex_to_rgba(palette[2], 255 if selected else 234)
        shadow_color = _hex_to_rgba(palette[0], 58 if selected else 36)
    elif mode == "blue":
        low_color = (22, 94, 255, 222 if selected else 190)
        mid_color = (28, 174, 255, 228 if selected else 198)
        high_color = (102, 232, 255, 235 if selected else 208)
    else:
        low_color = (24, 108, 255, 224 if selected else 194)
        mid_color = (20, 220, 154, 226 if selected else 196)
        high_color = (255, 207, 80, 236 if selected else 206)
    shadow_color = (8, 25, 54, 130 if selected else 92)

    mid_y = render_h // 2
    max_h = render_h * 0.47
    source_len = len(values)

    # Una columna por pixel escalado: antialias al reducir, aspecto mas organico.
    for x in range(render_w):
        seconds = view_start + ((x + 0.5) / render_w) * view_duration
        source_position = (seconds / duration) * (source_len - 1)
        item = _sample(values, source_position)

        low = _clamp01(item.get("low", 0.0))
        band_mid = _clamp01(item.get("mid", 0.0))
        high = _clamp01(item.get("high", 0.0))
        peak = max(0.015, _clamp01(item.get("peak", max(low, band_mid, high))))

        full_h = max(1, int((peak ** 0.78) * max_h))
        low_h = max(1, int((low ** 0.82) * max_h * 0.96))
        mid_h = max(1, int((band_mid ** 0.86) * max_h * 0.78))
        high_h = max(1, int((high ** 0.88) * max_h * 0.52))

        line_width = 2 if scale == 2 else 1
        draw.line((x, mid_y - full_h, x, mid_y + full_h), fill=shadow_color, width=1)
        draw.line((x, mid_y - low_h, x, mid_y + low_h), fill=low_color, width=line_width)
        draw.line((x, mid_y - mid_h, x, mid_y + mid_h), fill=mid_color, width=line_width)
        if high > 0.08:
            draw.line((x, mid_y - high_h, x, mid_y + high_h), fill=high_color, width=1)

    return image.resize((width, height), Image.Resampling.LANCZOS)
