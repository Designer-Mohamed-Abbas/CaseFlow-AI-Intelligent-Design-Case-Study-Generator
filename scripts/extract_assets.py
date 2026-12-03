"""Input intake: collect image / PDF / PSD(flattened) files, normalise into a project assets folder."""
from __future__ import annotations

import sys
import pathlib

if __package__ in (None, ""):  # allow `python scripts/<name>.py` without installing anything
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    __package__ = "scripts"

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

from .common import (FLATTENED_ONLY_EXT, PDF_EXT, SUPPORTED_IMAGE_EXT, InvalidInputError,
                     MissingAssetError, UnsupportedFormatError, get_logger, load_settings,
                     natural_key, slugify)

log = get_logger("caseflow.extract")
Image.MAX_IMAGE_PIXELS = 400_000_000  # guard against decompression bombs, still allows large art


def collect_inputs(paths: list[str | Path]) -> tuple[list[Path], list[dict]]:
    """Expand directories, drop duplicates, keep order. Returns (files, skipped)."""
    files: list[Path] = []
    skipped: list[dict] = []
    seen: set[Path] = set()
    for raw in paths:
        p = Path(raw).expanduser()
        if not p.exists():
            skipped.append({"path": str(p), "reason": "file not found"})
            continue
        candidates = sorted((c for c in p.rglob("*") if c.is_file()), key=natural_key) if p.is_dir() else [p]
        for c in candidates:
            if c.name.startswith("."):
                continue
            rc = c.resolve()
            if rc not in seen:
                seen.add(rc)
                files.append(c)
    return files, skipped


def load_image(path: Path | str) -> Image.Image:
    """Open an image, apply EXIF orientation, return RGB or RGBA."""
    p = Path(path)
    if not p.exists():
        raise MissingAssetError(f"Image not found: {p}")
    try:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            im.load()
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                return im.convert("RGBA")
            return im.convert("RGB")
    except (OSError, ValueError) as exc:
        raise MissingAssetError(f"Cannot read image {p}: {exc}") from exc


def render_pdf_pages(path: Path, dpi: int, max_pages: int) -> list[Image.Image]:
    """Rasterise PDF pages with pypdfium2 (fallback: pdf2image/poppler)."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        pages = []
        for i in range(min(len(doc), max_pages)):
            pages.append(doc[i].render(scale=dpi / 72).to_pil().convert("RGB"))
        doc.close()
        return pages
    except ImportError:
        pass
    try:
        from pdf2image import convert_from_path
        return [p.convert("RGB") for p in convert_from_path(str(path), dpi=dpi, last_page=max_pages)]
    except ImportError as exc:
        raise UnsupportedFormatError("PDF input needs pypdfium2 (pip install pypdfium2) or pdf2image+poppler") from exc


def _save_normalised(im: Image.Image, dest: Path, max_dim: int, prefer_png: bool) -> Path:
    if max(im.size) > max_dim:
        im = im.copy()
        im.thumbnail((max_dim, max_dim), Image.LANCZOS)
    has_alpha = im.mode == "RGBA"
    if has_alpha or prefer_png:
        out = dest.with_suffix(".png")
        im.save(out, format="PNG", optimize=True)
    else:
        out = dest.with_suffix(".jpg")
        im.convert("RGB").save(out, format="JPEG", quality=95, subsampling=0)
    return out


def extract_assets(inputs: list[str | Path], dest_dir: Path | str, settings: dict | None = None) -> dict:
    """Normalise every usable input into dest_dir. Never modifies originals.

    Returns {"assets": [...], "skipped": [...], "warnings": [...]}.
    Raises MissingAssetError / UnsupportedFormatError only when NOTHING usable was found.
    """
    settings = settings or load_settings()
    if not inputs:
        raise InvalidInputError("No input files were provided.")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    files, skipped = collect_inputs(list(inputs))
    assets: list[dict] = []
    warnings: list[str] = []

    def add(im: Image.Image, source: Path, kind: str, label: str, prefer_png: bool, extra_warning: str | None = None):
        n = len(assets) + 1
        stem = slugify(label, "asset")
        saved = _save_normalised(im, dest / f"{n:02d}-{stem}", settings["max_asset_dimension"], prefer_png)
        with Image.open(saved) as chk:
            w, h = chk.size
        entry = {"id": f"asset-{n:02d}", "source": str(source), "path": str(saved), "kind": kind,
                 "width": w, "height": h, "name": source.stem, "warnings": []}
        if extra_warning:
            entry["warnings"].append(extra_warning)
            warnings.append(f"{source.name}: {extra_warning}")
        assets.append(entry)

    for f in files:
        ext = f.suffix.lower()
        try:
            if ext in SUPPORTED_IMAGE_EXT:
                add(load_image(f), f, "image", f.stem, prefer_png=ext == ".png")
            elif ext in PDF_EXT:
                pages = render_pdf_pages(f, settings["pdf_render_dpi"], settings["pdf_max_pages"])
                if not pages:
                    skipped.append({"path": str(f), "reason": "PDF has no pages"})
                for i, pg in enumerate(pages, 1):
                    add(pg, f, "pdf-page", f"{f.stem}-p{i}", prefer_png=True)
            elif ext in FLATTENED_ONLY_EXT:
                add(load_image(f), f, "psd-flattened", f.stem, prefer_png=True,
                    extra_warning="PSD read as a flattened composite only; layers/smart objects not processed")
            else:
                skipped.append({"path": str(f), "reason": f"unsupported format '{ext or 'no extension'}'"})
        except (MissingAssetError, UnsupportedFormatError) as exc:
            skipped.append({"path": str(f), "reason": str(exc)})
        except Exception as exc:  # corrupt PDFs etc. must not kill the whole batch
            skipped.append({"path": str(f), "reason": f"unreadable: {exc}"})

    if not assets:
        reasons = " | ".join(f"{Path(s['path']).name}: {s['reason']}" for s in skipped) or "nothing found"
        if skipped and all("unsupported" in s["reason"] for s in skipped):
            raise UnsupportedFormatError(f"No supported files. {reasons}")
        raise MissingAssetError(f"No usable input files. {reasons}")
    for s in skipped:
        warnings.append(f"Skipped {Path(s['path']).name}: {s['reason']}")
    return {"assets": assets, "skipped": skipped, "warnings": warnings}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Normalise design files into an assets folder.")
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--dest", required=True)
    args = ap.parse_args(argv)
    try:
        print(json.dumps(extract_assets(args.inputs, args.dest), ensure_ascii=False, indent=2))
    except (InvalidInputError, MissingAssetError, UnsupportedFormatError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
