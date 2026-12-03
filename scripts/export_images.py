"""Render the layout plan to JPG + PNG pages (Behance-ready: 1400px design width; 2x in 'high')."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from .common import InvalidInputError, get_logger, load_settings
from .render_pages import render_plan

log = get_logger("caseflow.export")


def quality_params(quality: str, settings: dict | None = None) -> dict:
    settings = settings or load_settings()
    if quality not in settings["quality_presets"]:
        raise InvalidInputError(f"Unknown quality '{quality}'. Use one of {list(settings['quality_presets'])}")
    return settings["quality_presets"][quality]


def export_pages(plan: dict, out_dir: Path | str, quality: str = "standard", settings: dict | None = None,
                 formats: tuple[str, ...] = ("jpg", "png")) -> dict:
    """Render and save pages. JPGs -> <out>/pages, PNGs -> <out>/png. Returns metadata incl. file paths."""
    settings = settings or load_settings()
    q = quality_params(quality, settings)
    out = Path(out_dir)
    jpg_dir, png_dir = out / "pages", out / "png"
    for fmt, d in (("jpg", jpg_dir), ("png", png_dir)):
        if fmt in formats:
            d.mkdir(parents=True, exist_ok=True)
    files: dict[int, dict] = {}

    def on_page(meta: dict, img: Image.Image) -> None:
        n = meta["index"]
        entry = {}
        if "jpg" in formats:
            p = jpg_dir / f"page-{n:02d}.jpg"
            img.save(p, format="JPEG", quality=q["jpg_quality"], subsampling=0, optimize=True)
            entry["jpg"] = str(p)
        if "png" in formats:
            p = png_dir / f"page-{n:02d}.png"
            img.save(p, format="PNG", optimize=False, compress_level=6)
            entry["png"] = str(p)
        files[n] = entry

    metas, warnings = render_plan(plan, settings, q["scale"], on_page)
    for m in metas:
        m["files"] = files[m["index"]]
    log.info("Exported %d pages (%s, scale %dx)", len(metas), quality, q["scale"])
    return {"pages": metas, "warnings": warnings, "scale": q["scale"], "jpg_quality": q["jpg_quality"], "quality": quality}
