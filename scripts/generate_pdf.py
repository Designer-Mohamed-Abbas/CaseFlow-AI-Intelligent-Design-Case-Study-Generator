"""Assemble the PDF with ReportLab: one variable-height page per rendered page image
(embedded JPEG, no re-compression) + an invisible text layer so the PDF is searchable/selectable.

Honest limitation: pages are raster images. Text is searchable but not editable; Canva/Illustrator
will import flat pages, not live text objects.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .common import InvalidInputError, MissingAssetError, get_logger, load_settings
from .fonts import find_font_file

log = get_logger("caseflow.pdf")


def build_pdf(pages: list[dict], out_pdf: Path | str, title: str, author: str = "", subject: str = "",
              settings: dict | None = None) -> Path:
    """pages: render metadata list (needs files['jpg'], width, height, boxes). Raises on missing files."""
    settings = settings or load_settings()
    if not pages:
        raise InvalidInputError("No pages to put into the PDF.")
    ppp = settings["pdf_points_per_px"]
    out = Path(out_pdf)
    out.parent.mkdir(parents=True, exist_ok=True)
    for pg in pages:
        jp = pg.get("files", {}).get("jpg")
        if not jp or not Path(jp).exists():
            raise MissingAssetError(f"Page image missing for page {pg.get('index')}: {jp}")

    font_name = "CFText"
    try:
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(find_font_file("arabic"))))
        text_layer = True
    except Exception as exc:  # text layer is a nicety; never fail the PDF because of it
        log.warning("Text layer disabled: %s", exc)
        text_layer = False

    c = canvas.Canvas(str(out), pageCompression=1, invariant=False)
    c.setTitle(title)
    c.setAuthor(author or "")
    c.setSubject(subject or "Case study")
    c.setCreator("CaseFlow AI")
    for pg in pages:
        w_pt, h_pt = pg["width"] * ppp, pg["height"] * ppp
        c.setPageSize((w_pt, h_pt))
        c.drawImage(ImageReader(pg["files"]["jpg"]), 0, 0, width=w_pt, height=h_pt)
        if text_layer:
            for box in pg.get("boxes", []):
                if box.get("kind") != "text" or not box.get("text", "").strip():
                    continue
                t = c.beginText()
                t.setTextRenderMode(3)  # invisible
                size = max(4.0, box["h"] * ppp * 0.55)
                t.setFont(font_name, size)
                t.setTextOrigin(box["x"] * ppp, h_pt - (box["y"] + box["h"] * 0.75) * ppp)
                t.textOut(box["text"])
                c.drawText(t)
        key = f"p{pg['index']}"
        c.bookmarkPage(key)
        c.addOutlineEntry(f"{pg['index']:02d}  {pg['title']}", key, level=0)
        c.showPage()
    c.save()
    log.info("PDF written: %s (%d pages)", out, len(pages))
    return out
