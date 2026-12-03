"""Measurable visual analysis (no AI model). Reports only facts that can be computed.

NOT claimed: exact fonts, exact brand specs, semantic content. Those need a vision model
(Claude itself looks at the images in the conversation) or user input.
"""
from __future__ import annotations

import sys
import pathlib

if __package__ in (None, ""):  # allow `python scripts/<name>.py` without installing anything
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    __package__ = "scripts"

import argparse
import colorsys
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from .common import get_logger, hex_to_rgb, rgb_to_hex
from .extract_assets import load_image

log = get_logger("caseflow.analyze")

ASPECT_CLASSES = [  # (name, min w/h inclusive, max exclusive)
    ("ultra-tall", 0.0, 0.40), ("tall-mobile", 0.40, 0.62), ("portrait-print", 0.62, 0.80),
    ("square-ish", 0.80, 1.25), ("landscape-screen", 1.25, 2.05), ("ultra-wide", 2.05, 99.0),
]


def aspect_class(ratio: float) -> str:
    for name, lo, hi in ASPECT_CLASSES:
        if lo <= ratio < hi:
            return name
    return "square-ish"


def _flatten(im: Image.Image, bg=(255, 255, 255)) -> Image.Image:
    if im.mode == "RGBA":
        base = Image.new("RGB", im.size, bg)
        base.paste(im, mask=im.split()[-1])
        return base
    return im.convert("RGB")


def approx_colour_name(rgb: tuple[int, int, int]) -> str:
    r, g, b = [c / 255 for c in rgb]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v < 0.12:
        return "black"
    if s < 0.10:
        return "white" if v > 0.92 else ("light gray" if v > 0.66 else ("gray" if v > 0.35 else "charcoal"))
    deg = h * 360
    if 12 <= deg < 52 and v < 0.62 and s >= 0.30:
        return "dark brown" if v < 0.36 else "brown"
    if 12 <= deg < 60 and s < 0.35 and v >= 0.78:
        return "beige"
    for limit, name in [(15, "red"), (40, "orange"), (65, "yellow"), (160, "green"), (200, "teal"),
                        (255, "blue"), (290, "purple"), (335, "pink"), (361, "red")]:
        if deg < limit:
            base = name
            break
    if v < 0.35:
        return "dark " + base
    if s < 0.35 and v > 0.8:
        return "pale " + base
    return base


def extract_palette(im: Image.Image, k: int = 8) -> list[dict]:
    """Median-cut palette on a downscaled copy. Returns [{hex, pct, name}] sorted by share."""
    small = _flatten(im)
    small.thumbnail((200, 200))
    q = small.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: k * 3]
    counts = sorted(q.getcolors(), reverse=True)  # [(count, index)]
    total = sum(c for c, _ in counts)
    out = []
    for count, idx in counts:
        rgb = tuple(pal[idx * 3: idx * 3 + 3])
        out.append({"hex": rgb_to_hex(rgb), "pct": round(100 * count / total, 1), "name": approx_colour_name(rgb)})
    return out


def merge_palettes(palettes: list[tuple[list[dict], float]], limit: int = 6, dist: float = 42.0) -> list[dict]:
    """Merge per-image palettes (weighted by pixel area) and collapse near-identical colours."""
    bins: list[dict] = []
    for pal, weight in palettes:
        for c in pal:
            rgb = np.array(hex_to_rgb(c["hex"]), dtype=float)
            share = c["pct"] * weight
            for b in bins:
                if np.linalg.norm(b["rgb"] - rgb) < dist:
                    tot = b["w"] + share
                    b["rgb"] = (b["rgb"] * b["w"] + rgb * share) / tot
                    b["w"] = tot
                    break
            else:
                bins.append({"rgb": rgb, "w": share})
    total = sum(b["w"] for b in bins) or 1.0
    bins.sort(key=lambda b: -b["w"])
    out = []
    for b in bins[:limit]:
        rgb = tuple(int(round(v)) for v in b["rgb"])
        out.append({"hex": rgb_to_hex(rgb), "pct": round(100 * b["w"] / total, 1), "name": approx_colour_name(rgb)})
    return out


def analyze_image(path: Path | str) -> dict:
    im = load_image(path)
    w, h = im.size
    ratio = w / h
    flat = _flatten(im)
    gray = np.asarray(flat.convert("L").resize((min(w, 400), max(1, int(min(w, 400) / ratio)))), dtype=float)
    hsv = np.asarray(flat.resize((min(w, 200), max(1, int(min(w, 200) / ratio)))).convert("HSV"), dtype=float)
    edges = np.asarray(flat.convert("L").filter(ImageFilter.FIND_EDGES).resize(gray.shape[::-1]), dtype=float)

    # dominant-background share: most common colour bucket (4 bits/channel)
    rgb_small = np.asarray(flat.resize((120, max(1, int(120 / ratio)))), dtype=np.uint8)
    buckets = (rgb_small >> 4).reshape(-1, 3).astype(np.int32)
    keys = buckets[:, 0] * 256 + buckets[:, 1] * 16 + buckets[:, 2]
    _, cnt = np.unique(keys, return_counts=True)
    bg_share = float(cnt.max() / keys.size)

    band = max(2, int(gray.shape[0] * 0.07))
    top, rest = gray[:band], gray[band:]
    chrome_band = bool(top.std() < 14 and abs(top.mean() - rest.mean()) > 6 and rest.std() > 20)

    alpha_ratio = 0.0
    if im.mode == "RGBA":
        alpha_ratio = float((np.asarray(im.split()[-1].resize((100, 100))) < 250).mean())

    return {
        "path": str(path), "width": w, "height": h, "aspect": round(ratio, 4),
        "aspect_class": aspect_class(ratio),
        "orientation": "portrait" if ratio < 0.9 else ("landscape" if ratio > 1.1 else "square"),
        "palette": extract_palette(im),
        "brightness": round(float(gray.mean() / 255), 3),
        "contrast": round(float(gray.std() / 255), 3),
        "saturation": round(float(hsv[..., 1].mean() / 255), 3),
        "edge_density": round(float((edges > 40).mean()), 4),
        "background_share": round(bg_share, 3),
        "chrome_band": chrome_band,
        "transparency_ratio": round(alpha_ratio, 3),
    }


def _group_images(items: list[dict]) -> list[dict]:
    groups: list[dict] = []
    for it in items:
        lead = np.array(hex_to_rgb(it["palette"][0]["hex"]), dtype=float)
        for g in groups:
            if g["aspect_class"] == it["aspect_class"] and np.linalg.norm(g["lead"] - lead) < 110:
                g["members"].append(it["path"])
                break
        else:
            groups.append({"id": f"group-{len(groups) + 1}", "aspect_class": it["aspect_class"], "lead": lead,
                           "members": [it["path"]]})
    return [{"id": g["id"], "aspect_class": g["aspect_class"], "members": g["members"]} for g in groups]


def analyze_set(image_paths: list[Path | str]) -> dict:
    items = [analyze_image(p) for p in image_paths]
    pals = [(it["palette"], it["width"] * it["height"]) for it in items]
    ratios = [it["aspect"] for it in items]
    classes: dict[str, int] = {}
    for it in items:
        classes[it["aspect_class"]] = classes.get(it["aspect_class"], 0) + 1
    return {
        "images": items,
        "groups": _group_images(items),
        "project_palette": merge_palettes(pals),
        "summary": {
            "count": len(items), "aspect_classes": classes,
            "dominant_aspect_class": max(classes, key=classes.get) if classes else None,
            "mean_aspect": round(float(np.mean(ratios)), 3) if ratios else None,
            "mean_brightness": round(float(np.mean([i["brightness"] for i in items])), 3) if items else None,
            "mean_saturation": round(float(np.mean([i["saturation"] for i in items])), 3) if items else None,
            "mean_edge_density": round(float(np.mean([i["edge_density"] for i in items])), 4) if items else None,
            "chrome_band_share": round(sum(i["chrome_band"] for i in items) / len(items), 2) if items else 0,
        },
        "not_determined": ["exact fonts", "exact brand specifications", "semantic content of artwork"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure palette/aspect/layout facts of images.")
    ap.add_argument("images", nargs="+")
    args = ap.parse_args(argv)
    print(json.dumps(analyze_set(args.images), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
