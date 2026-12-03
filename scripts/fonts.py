"""Font resolution. No fonts are bundled (licensing); we search assets/fonts, then system dirs.

Arabic/RTL needs a font with Arabic glyphs AND Pillow built with libraqm (checked at runtime).
"""
from __future__ import annotations

import functools
from pathlib import Path

from PIL import ImageFont, features

from .common import ASSETS_DIR, get_logger

log = get_logger("caseflow.fonts")

_SEARCH_DIRS = [
    ASSETS_DIR / "fonts",
    Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts",
    Path.home() / ".local/share/fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts"),
    Path("C:/Windows/Fonts"),
]

# font key -> ordered candidate file names (first match wins)
FONT_CANDIDATES: dict[str, list[str]] = {
    "sans":        ["Inter-Regular.ttf", "Inter.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "arial.ttf", "DejaVuSans.ttf"],
    "sans-bold":   ["Inter-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "serif":       ["LiberationSerif-Regular.ttf", "Georgia.ttf", "DejaVuSerif.ttf"],
    "serif-bold":  ["LiberationSerif-Bold.ttf", "Georgia Bold.ttf", "DejaVuSerif-Bold.ttf"],
    "arabic":      ["NotoNaskhArabic-Regular.ttf", "NotoSansArabic-Regular.ttf", "Amiri-Regular.ttf", "DejaVuSans.ttf"],
    "arabic-bold": ["NotoNaskhArabic-Bold.ttf", "NotoSansArabic-Bold.ttf", "Amiri-Bold.ttf", "DejaVuSans-Bold.ttf"],
}


def raqm_available() -> bool:
    return bool(features.check("raqm"))


@functools.lru_cache(maxsize=None)
def find_font_file(key: str) -> Path:
    candidates = FONT_CANDIDATES.get(key)
    if candidates is None:
        raise KeyError(f"Unknown font key: {key}")
    for name in candidates:
        for base in _SEARCH_DIRS:
            if not base.exists():
                continue
            hit = next(base.rglob(name), None)
            if hit is not None:
                return hit
    raise FileNotFoundError(
        f"No font found for '{key}'. Put a .ttf from {candidates} into {ASSETS_DIR / 'fonts'}.")


@functools.lru_cache(maxsize=256)
def load_font(key: str, size_px: int) -> ImageFont.FreeTypeFont:
    path = find_font_file(key)
    layout = ImageFont.Layout.RAQM if raqm_available() else ImageFont.Layout.BASIC
    return ImageFont.truetype(str(path), size=max(1, int(size_px)), layout_engine=layout)


def arabic_key(key: str) -> str:
    """Map a Latin font key to an Arabic-capable one."""
    return "arabic-bold" if key.endswith("bold") else "arabic"
