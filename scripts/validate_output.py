"""Post-render validation. Never reports success unless the files really exist and pass checks."""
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

import numpy as np
from PIL import Image

from .common import MissingAssetError, get_logger, load_json, load_settings, save_json

log = get_logger("caseflow.validate")


class Report:
    def __init__(self):
        self.checks: list[dict] = []

    def add(self, name: str, status: str, detail: str = ""):
        self.checks.append({"name": name, "status": status, "detail": detail})

    def ok(self, name, detail=""): self.add(name, "pass", detail)
    def fail(self, name, detail=""): self.add(name, "fail", detail)
    def warn(self, name, detail=""): self.add(name, "warn", detail)

    def result(self) -> dict:
        errs = [c for c in self.checks if c["status"] == "fail"]
        warns = [c for c in self.checks if c["status"] == "warn"]
        return {"passed": not errs, "errors": [f"{c['name']}: {c['detail']}" for c in errs],
                "warnings": [f"{c['name']}: {c['detail']}" for c in warns], "checks": self.checks}


def _check_boxes(metas: list[dict], margin: float, rep: Report) -> None:
    problems = []
    for m in metas:
        W, H, boxes, n = m["width"], m["height"], m.get("boxes", []), m["index"]
        for b in boxes:
            if b["x"] < -0.5 or b["y"] < -0.5 or b["x"] + b["w"] > W + 0.5 or b["y"] + b["h"] > H + 0.5:
                problems.append(f"page {n}: {b['kind']} outside page bounds {b}")
            if b["kind"] == "text" and (b["x"] < margin - 1 or b["x"] + b["w"] > W - margin + 1):
                problems.append(f"page {n}: text clipped by margin: '{b['text'][:30]}'")
        texts = [b for b in boxes if b["kind"] == "text"]
        imgs = [b for b in boxes if b["kind"] == "image"]
        blocks = sorted((b for b in boxes if b["kind"] == "block"), key=lambda b: b["y"])

        def inter(a, b):
            dx = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            dy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            return dx * dy if (dx > 1.5 and dy > 1.5) else 0  # ignore sub-pixel rounding between adjacent lines
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                if inter(texts[i], texts[j]) > 6:
                    problems.append(f"page {n}: overlapping text '{texts[i]['text'][:20]}' / '{texts[j]['text'][:20]}'")
            for im in imgs:
                if inter(texts[i], im) > 6:
                    problems.append(f"page {n}: text overlaps an image: '{texts[i]['text'][:20]}'")
        for i in range(len(imgs)):
            for j in range(i + 1, len(imgs)):
                if inter(imgs[i], imgs[j]) > 6:
                    problems.append(f"page {n}: overlapping images")
        for a, b in zip(blocks, blocks[1:]):
            if b["y"] < a["y"] + a["h"] - 0.75:
                problems.append(f"page {n}: blocks overlap ({a['type']} / {b['type']})")
    if problems:
        rep.fail("layout geometry (overlap/clipping)", "; ".join(problems[:6]) + (" ..." if len(problems) > 6 else ""))
    else:
        rep.ok("layout geometry (overlap/clipping)", f"{sum(len(m.get('boxes', [])) for m in metas)} boxes checked on {len(metas)} pages")


def validate_project(project_dir: Path | str, settings: dict | None = None) -> dict:
    settings = settings or load_settings()
    d = Path(project_dir)
    rep = Report()
    pdf = d / "case-study.pdf"
    rr = d / "render-report.json"
    if not d.exists():
        raise MissingAssetError(f"Project folder not found: {d}")

    metas: list[dict] = []
    if rr.exists():
        try:
            metas = load_json(rr)["pages"]
            rep.ok("render report", f"{len(metas)} pages recorded")
        except Exception as exc:
            rep.fail("render report", str(exc))
    else:
        rep.fail("render report", "render-report.json missing")

    jpgs = sorted((d / "pages").glob("page-*.jpg"))
    pngs = sorted((d / "png").glob("page-*.png"))
    (rep.ok if jpgs else rep.fail)("JPG export", f"{len(jpgs)} files")
    (rep.ok if pngs else rep.warn)("PNG export", f"{len(pngs)} files")
    if metas and jpgs and len(jpgs) != len(metas):
        rep.fail("page count (JPG vs render report)", f"{len(jpgs)} vs {len(metas)}")

    scale = metas[0]["scale"] if metas else 1
    for label, files in (("JPG", jpgs), ("PNG", pngs)):
        bad = []
        for f in files:
            try:
                with Image.open(f) as im:
                    im.load()
                    n = int(f.stem.split("-")[1])
                    m = next((x for x in metas if x["index"] == n), None)
                    if m and im.size != (m["width"] * scale, m["height"] * scale):
                        bad.append(f"{f.name}: {im.size} != {(m['width'] * scale, m['height'] * scale)}")
            except Exception as exc:
                bad.append(f"{f.name}: {exc}")
        if files:
            (rep.fail if bad else rep.ok)(f"{label} readable + dimensions", "; ".join(bad[:4]) or f"{len(files)} images OK, width {metas[0]['width'] * scale}px" if metas else "")

    # ------- PDF
    if not pdf.exists():
        rep.fail("PDF exists", str(pdf))
    else:
        rep.ok("PDF exists", f"{pdf.stat().st_size / 1024:.0f} KB")
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(pdf))
            n_pdf = len(reader.pages)
            rep.ok("PDF readable", f"{n_pdf} pages")
            if metas and n_pdf != len(metas):
                rep.fail("PDF page count", f"{n_pdf} != {len(metas)}")
            else:
                rep.ok("PDF page count", str(n_pdf))
            ppp = settings["pdf_points_per_px"]
            dim_bad, img_bad, txt_warn = [], [], []
            for i, page in enumerate(reader.pages):
                m = metas[i] if i < len(metas) else None
                w, h = float(page.mediabox.width), float(page.mediabox.height)
                if m and (abs(w - m["width"] * ppp) > 1 or abs(h - m["height"] * ppp) > 1):
                    dim_bad.append(f"p{i + 1}: {w:.0f}x{h:.0f}pt")
                if len(page.images) < 1:
                    img_bad.append(f"p{i + 1}")
                if m and m.get("text"):
                    got = "".join((page.extract_text() or "").split())
                    first = "".join(m["text"][0].split())
                    if first and first not in got:
                        txt_warn.append(f"p{i + 1}")
            (rep.fail if dim_bad else rep.ok)("PDF page dimensions", ", ".join(dim_bad) or "match renders")
            (rep.fail if img_bad else rep.ok)("PDF embedded images", ("missing on " + ", ".join(img_bad)) if img_bad else "every page embeds its image")
            (rep.warn if txt_warn else rep.ok)("PDF text extraction", ("first line not found on " + ", ".join(txt_warn)) if txt_warn else "text layer matches")
            # render check
            try:
                import pypdfium2 as pdfium
                doc = pdfium.PdfDocument(str(pdf))
                blanks, diffs = [], []
                for i in range(len(doc)):
                    pil = doc[i].render(scale=0.5).to_pil().convert("RGB")
                    arr = np.asarray(pil, dtype=float)
                    bg = arr[2, 2]
                    nonbg = float((np.abs(arr - bg).sum(axis=2) > 24).mean())
                    if arr.std() < 2.0 or nonbg < 0.001:
                        blanks.append(f"p{i + 1}")
                    if i < len(jpgs):
                        with Image.open(jpgs[i]) as src:
                            ref = np.asarray(src.convert("RGB").resize(pil.size, Image.LANCZOS), dtype=float)
                        mad = float(np.abs(arr - ref).mean())
                        if mad > 12:
                            diffs.append(f"p{i + 1} (MAD {mad:.1f})")
                doc.close()
                (rep.fail if blanks else rep.ok)("PDF render: no blank pages", ", ".join(blanks) or f"{len(jpgs) or n_pdf} pages have content")
                (rep.fail if diffs else rep.ok)("PDF render matches page images", ", ".join(diffs) or "rendered PDF pages equal exported pages")
            except ImportError:
                rep.warn("PDF render check", "pypdfium2 not installed - render comparison skipped")
        except Exception as exc:
            rep.fail("PDF readable", f"{type(exc).__name__}: {exc}")

    # ------- geometry + assets
    if metas:
        _check_boxes(metas, settings["margin"], rep)
    plan_path = d / "layout-plan.json"
    if plan_path.exists():
        plan = load_json(plan_path)
        missing = []
        for pg in plan["pages"]:
            for b in pg["blocks"]:
                paths = [b["path"]] if "path" in b else [i["path"] for i in b.get("images", [])]
                missing += [p for p in paths if not Path(p).exists()]
        (rep.fail if missing else rep.ok)("image references", f"{len(set(missing))} missing: {sorted(set(missing))[:3]}" if missing else "all referenced images exist")
        ids = [p["id"] for p in plan["pages"]]
        (rep.fail if len(ids) != len(set(ids)) else rep.ok)("page order / unique ids", ", ".join(ids[:12]))
    else:
        rep.warn("image references", "layout-plan.json missing")
    result = rep.result()
    save_json(d / "validation-report.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate a generated case-study project folder.")
    ap.add_argument("project_dir")
    a = ap.parse_args(argv)
    try:
        res = validate_project(a.project_dir)
    except MissingAssetError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for c in res["checks"]:
        print(f"[{c['status'].upper():4}] {c['name']}: {c['detail']}")
    print("RESULT:", "PASSED" if res["passed"] else "FAILED")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
