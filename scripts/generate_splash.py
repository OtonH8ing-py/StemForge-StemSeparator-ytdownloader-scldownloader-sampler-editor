from __future__ import annotations

from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import APP_CONTACT, APP_VERSION  # noqa: E402


BRANDING_DIR = ROOT / "assets" / "branding"
WORDMARK = BRANDING_DIR / "stemforge_logo_full.png"
OUTPUT = BRANDING_DIR / "stemforge_splash.png"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def _center_text(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill: tuple[int, int, int, int]):
    bbox = draw.textbbox((0, 0), text, font=font)
    x = (980 - (bbox[2] - bbox[0])) // 2
    draw.text((x, y), text, font=font, fill=fill)


def main() -> int:
    canvas = Image.new("RGBA", (980, 560), (8, 16, 31, 255))
    draw = ImageDraw.Draw(canvas)

    # Soft cyan glow in the top-left corner.
    for radius, alpha in ((520, 28), (390, 24), (260, 18)):
        glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow)
        glow_draw.ellipse((-260, -260, radius, radius), fill=(0, 211, 255, alpha))
        canvas.alpha_composite(glow)

    panel = (58, 70, 922, 503)
    draw.rounded_rectangle(panel, radius=34, fill=(17, 28, 48, 246), outline=(42, 68, 108, 255), width=1)

    logo = Image.open(WORDMARK).convert("RGBA")
    logo.thumbnail((750, 190), Image.Resampling.LANCZOS)
    logo_x = (980 - logo.width) // 2
    canvas.alpha_composite(logo, (logo_x, 122))

    _center_text(
        draw,
        "Arrancando entorno local de audio...",
        348,
        _font(22),
        (194, 207, 232, 255),
    )
    _center_text(
        draw,
        f"Desarrollado por OtonH8ing-py  |  {APP_CONTACT}",
        438,
        _font(18),
        (0, 218, 255, 255),
    )
    _center_text(
        draw,
        f"StemForge v{APP_VERSION}",
        474,
        _font(14),
        (118, 136, 166, 255),
    )

    canvas.convert("RGB").save(OUTPUT, optimize=True)
    print(f"Generated {OUTPUT.relative_to(ROOT)} for v{APP_VERSION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
