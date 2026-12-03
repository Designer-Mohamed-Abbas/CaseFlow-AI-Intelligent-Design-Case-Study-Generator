"""Image-processing utilities: aspect-safe resize, optional crop, procedural device frames,
and screen-cutout compositing for PNG mockups.

IMPORTANT: composite_into_mockup() only works for PNG/WebP mockups that have a TRANSPARENT
screen area (design goes *behind* the frame). It is NOT PSD smart-object rendering.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .common import InvalidInputError


# ---------------------------------------------------------------- basic geometry
def contain(im: Image.Image, size: tuple[int, int], bg=None, upscale_limit: float | None = None) -> Image.Image:
    """Fit inside size preserving aspect ratio (never distorts). bg=None -> transparent padding."""
    tw, th = size
    if tw < 1 or th < 1:
        raise InvalidInputError(f"Invalid target size {size}")
    scale = min(tw / im.width, th / im.height)
    if upscale_limit is not None:
        scale = min(scale, upscale_limit)
    nw, nh = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    resized = im.convert("RGBA").resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (tw, th), bg if bg is not None else (0, 0, 0, 0))
    canvas.alpha_composite(resized, ((tw - nw) // 2, (th - nh) // 2))
    return canvas


def fit_size(src: tuple[int, int], box: tuple[int, int], upscale_limit: float | None = None) -> tuple[int, int]:
    scale = min(box[0] / src[0], box[1] / src[1])
    if upscale_limit is not None:
        scale = min(scale, upscale_limit)
    return max(1, round(src[0] * scale)), max(1, round(src[1] * scale))


def crop_to_aspect(im: Image.Image, aspect: float, focus=(0.5, 0.5)) -> Image.Image:
    """Centre/focus crop to w/h = aspect. Use ONLY when cropping is acceptable (e.g. avatar, thumbnail)."""
    w, h = im.size
    if abs(w / h - aspect) < 1e-3:
        return im.copy()
    if w / h > aspect:
        nw = round(h * aspect)
        x0 = int(min(max(0, focus[0] * w - nw / 2), w - nw))
        return im.crop((x0, 0, x0 + nw, h))
    nh = round(w / aspect)
    y0 = int(min(max(0, focus[1] * h - nh / 2), h - nh))
    return im.crop((0, y0, w, y0 + nh))


def resize_to_width(im: Image.Image, width: int) -> Image.Image:
    return im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS)


def round_corners(im: Image.Image, radius: int) -> Image.Image:
    im = im.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=radius, fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, mask=ImageChops.multiply(mask, im.split()[-1]))
    return out


def add_shadow(im: Image.Image, blur: int = 24, offset=(0, 14), opacity: int = 70, pad: int | None = None) -> Image.Image:
    """Soft drop shadow; returns a larger RGBA image."""
    pad = pad if pad is not None else blur * 2
    canvas = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    alpha = im.convert("RGBA").split()[-1].point(lambda a: a * opacity // 255)
    shadow.paste((0, 0, 0, 255), (pad + offset[0], pad + offset[1]), alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(im.convert("RGBA"), (pad, pad))
    return canvas


# ---------------------------------------------------------------- procedural frames (original art, no licensing issue)
def frame_phone(screen: Image.Image, shadow: bool = True) -> Image.Image:
    sw, sh = screen.size
    bezel = max(8, round(sw * 0.035))
    radius = round(sw * 0.13)
    w, h = sw + bezel * 2, sh + bezel * 2
    body = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius + bezel, fill=(22, 22, 26, 255))
    d.rounded_rectangle((2, 2, w - 3, h - 3), radius=radius + bezel - 2, outline=(70, 70, 78, 255), width=2)
    scr = round_corners(screen.convert("RGBA"), radius)
    body.alpha_composite(scr, (bezel, bezel))
    pill_w, pill_h = round(sw * 0.28), max(6, round(sw * 0.03))
    d.rounded_rectangle(((w - pill_w) // 2, bezel + round(sw * 0.025), (w + pill_w) // 2,
                         bezel + round(sw * 0.025) + pill_h), radius=pill_h // 2, fill=(10, 10, 12, 255))
    return add_shadow(body, blur=max(12, w // 16), offset=(0, max(8, w // 22))) if shadow else body


def frame_browser(screen: Image.Image, shadow: bool = True, address: str = "") -> Image.Image:
    sw, sh = screen.size
    bar = max(28, round(sw * 0.034))
    radius = max(8, round(sw * 0.012))
    w, h = sw, sh + bar
    body = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=(238, 239, 242, 255))
    r = max(4, bar // 6)
    for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = bar // 2 + i * (r * 3 + 2)
        d.ellipse((cx - r, bar // 2 - r, cx + r, bar // 2 + r), fill=col + (255,))
    pill_x0 = bar // 2 + 3 * (r * 3 + 2) + r
    d.rounded_rectangle((pill_x0, bar // 2 - r - 3, w - bar // 2, bar // 2 + r + 3), radius=r + 3, fill=(255, 255, 255, 255))
    content = screen.convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.alpha_composite(content, (0, bar))
    body = Image.composite(Image.alpha_composite(body, layer), Image.new("RGBA", (w, h), (0, 0, 0, 0)), mask)
    return add_shadow(body, blur=max(14, w // 40), offset=(0, max(8, w // 70))) if shadow else body


def frame_laptop(screen: Image.Image, shadow: bool = True) -> Image.Image:
    sw, sh = screen.size
    bezel = max(10, round(sw * 0.018))
    lid_w, lid_h = sw + bezel * 2, sh + bezel * 2
    base_h = max(14, round(sw * 0.03))
    w, h = round(lid_w * 1.12), lid_h + base_h
    body = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(body)
    lx = (w - lid_w) // 2
    d.rounded_rectangle((lx, 0, lx + lid_w, lid_h), radius=bezel, fill=(24, 24, 28, 255))
    body.alpha_composite(screen.convert("RGBA"), (lx + bezel, bezel))
    d.rounded_rectangle((0, lid_h - 2, w - 1, h - 1), radius=base_h // 2, fill=(196, 198, 204, 255))
    notch_w = round(w * 0.14)
    d.rounded_rectangle(((w - notch_w) // 2, lid_h - 2, (w + notch_w) // 2, lid_h + base_h // 3), radius=4, fill=(160, 162, 168, 255))
    return add_shadow(body, blur=max(14, w // 40), offset=(0, max(8, w // 60))) if shadow else body


FRAMES = {"phone": frame_phone, "browser": frame_browser, "laptop": frame_laptop}


# ---------------------------------------------------------------- PNG mockup compositing
def detect_screen_rect(mockup: Image.Image, alpha_threshold: int = 8, min_area_ratio: float = 0.04):
    """Find the largest fully-transparent region connected to the image centre (the 'screen').
    Returns (x, y, w, h) or None. Heuristic - sidecar metadata `screen` should be preferred."""
    rgba = mockup.convert("RGBA")
    alpha = np.asarray(rgba.split()[-1])
    mask = (alpha < alpha_threshold)
    if mask.mean() < min_area_ratio:
        return None
    h, w = mask.shape
    # connected component of the transparent area containing the transparent pixel nearest the centre,
    # found on a downscaled mask (fast, pure numpy/python), then refined at full resolution
    step = max(1, max(h, w) // 500)
    small = mask[::step, ::step]
    sh, sw = small.shape
    sys_, sxs = np.nonzero(small)
    if sys_.size == 0:
        return None
    i = int(((sxs - sw / 2) ** 2 + (sys_ - sh / 2) ** 2).argmin())
    start = (int(sys_[i]), int(sxs[i]))
    seen = np.zeros_like(small, dtype=bool)
    seen[start] = True
    stack = [start]
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < sh and 0 <= nx < sw and small[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                stack.append((ny, nx))
    if seen.mean() < min_area_ratio:
        return None
    up = np.kron(seen, np.ones((step, step), dtype=bool))[:h, :w]
    region = up & mask
    ys, xs = np.nonzero(region)
    if ys.size == 0:
        return None
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    if x0 == 0 or y0 == 0 or x1 == w or y1 == h:  # touching the border => background, not a screen
        return None
    return x0, y0, x1 - x0, y1 - y0


def composite_into_mockup(mockup_path: Path | str, design: Image.Image, screen_rect=None,
                          tolerance: float = 0.12) -> tuple[Image.Image, dict]:
    """Place `design` behind a mockup PNG's transparent screen.

    Fit policy: if the design's aspect is within `tolerance` of the screen's -> centre-crop to fill
    (tiny crop, no distortion); otherwise -> contain on an edge-sampled background (nothing cropped).
    Returns (RGBA image, info dict)."""
    mockup = Image.open(mockup_path).convert("RGBA")
    rect = tuple(screen_rect) if screen_rect else detect_screen_rect(mockup)
    if not rect:
        raise InvalidInputError(f"No transparent screen area found in {Path(mockup_path).name}")
    x, y, w, h = rect
    target_aspect, src_aspect = w / h, design.width / design.height
    design = design.convert("RGBA")
    if abs(math.log(src_aspect / target_aspect)) <= tolerance:
        fitted = crop_to_aspect(design, target_aspect).resize((w, h), Image.LANCZOS)
        policy = "fill (minor crop)"
    else:
        edge = np.asarray(design.convert("RGB").resize((32, 32)))
        bg = tuple(int(v) for v in np.concatenate([edge[0], edge[-1], edge[:, 0], edge[:, -1]]).mean(axis=0))
        fitted = contain(design, (w, h), bg=bg + (255,))
        policy = "contain (no crop)"
    canvas = Image.new("RGBA", mockup.size, (0, 0, 0, 0))
    canvas.alpha_composite(fitted, (x, y))
    canvas.alpha_composite(mockup)
    return canvas, {"screen_rect": [x, y, w, h], "fit_policy": policy, "mockup": str(mockup_path)}


def prepare_for_pdf(im: Image.Image, max_side: int = 3000, bg=(255, 255, 255)) -> Image.Image:
    """Flatten transparency and cap size for embedding."""
    if im.mode == "RGBA":
        base = Image.new("RGB", im.size, bg)
        base.paste(im, mask=im.split()[-1])
        im = base
    else:
        im = im.convert("RGB")
    if max(im.size) > max_side:
        im = im.copy()
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    return im
