"""Page renderer: layout plan -> high-resolution page images (Pillow + libraqm).

Why Pillow for pages? ReportLab alone cannot shape Arabic or run bidi. Rendering pages with
Pillow/raqm gives correct Arabic/RTL + Latin typography and pixel-exact Behance-style pages;
generate_pdf.py then assembles the pages with ReportLab (plus an invisible text layer).

Blocks are measured and drawn by the same code path (surface=None => measure only), so layout
heights are exact. Every drawn element is recorded as a box for the layout validator.
"""
from __future__ import annotations

import functools
import statistics
from dataclasses import dataclass, field
from typing import Callable, Iterator

from PIL import Image, ImageDraw

from .common import LayoutError, contrast_ratio, get_logger, hex_to_rgb, load_settings, relative_luminance
from .extract_assets import load_image
from .fonts import arabic_key, load_font, raqm_available
from .generate_layout import load_i18n
from .mockup_processor import (FRAMES, add_shadow, fit_size, round_corners)

log = get_logger("caseflow.render")


# ------------------------------------------------------------------ theme
def _blend(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


@dataclass
class Theme:
    bg: tuple
    fg: tuple
    muted: tuple
    card: tuple
    accent: tuple
    kind: str


def make_theme(style: dict, accent_hex: str, kind: str) -> Theme:
    bg = hex_to_rgb({"base": style["bg"], "alt": style["alt_bg"], "dark": style["dark"]}[kind])
    style_text = hex_to_rgb(style["text"])
    light_text, dark_text = (245, 245, 242), (22, 24, 28)
    if relative_luminance(bg) < 0.30:
        fg = light_text
    else:
        fg = style_text if contrast_ratio(style_text, bg) >= 7 else dark_text
    accent = hex_to_rgb(accent_hex)
    if contrast_ratio(accent, bg) < 2.2:  # keep accent legible on this particular page
        accent = fg
    muted = _blend(fg, bg, 0.42)
    card = hex_to_rgb(style["card"]) if kind != "dark" else _blend(bg, (255, 255, 255), 0.10)
    if kind != "dark" and relative_luminance(bg) < 0.30:
        card = _blend(bg, (255, 255, 255), 0.09)
    return Theme(bg, fg, muted, card, accent, kind)


@dataclass
class Surface:
    img: Image.Image
    draw: ImageDraw.ImageDraw
    theme: Theme
    boxes: list = field(default_factory=list)
    texts: list = field(default_factory=list)


@functools.lru_cache(maxsize=6)
def _load(path: str) -> Image.Image:
    return load_image(path)


class PageRenderer:
    def __init__(self, plan: dict, settings: dict | None = None, scale: int = 1):
        self.plan = plan
        self.settings = settings or load_settings()
        self.S = scale
        self.W = self.settings["page_width"]
        self.margin = self.settings["margin"]
        self.cw = self.W - 2 * self.margin
        self.rtl = bool(plan.get("rtl"))
        self.style = plan["style"]
        self.accent_hex = self.style["resolved_accent"]
        self.tr = load_i18n("ar" if self.rtl else "en")
        self.sp = float(self.style.get("spacing", 1.0))
        self.hs = float(self.style.get("heading_scale", 1.0))
        self.radius = int(self.style.get("radius", 8))
        self.raqm = raqm_available()
        self.warnings: list[str] = []
        self._cache: dict = {}
        self.upscale_limit = float(self.settings.get("image_upscale_limit", 1.6))
        if self.rtl and not self.raqm:
            self.warnings.append("Pillow was built without libraqm: Arabic text will NOT be shaped correctly.")

    # ---------------------------------------------------------- text primitives
    def px(self, v: float) -> int:
        return int(round(v * self.S))

    def font(self, key: str, size: float):
        if self.rtl:
            key = arabic_key(key)
        return load_font(key, self.px(size))

    @property
    def tkw(self) -> dict:
        return {"direction": "rtl", "language": "ar"} if (self.rtl and self.raqm) else {}

    def tw(self, text: str, font) -> float:
        return font.getlength(text, **self.tkw) / self.S

    def wrap(self, text: str, font, max_w: float) -> list[str]:
        lines: list[str] = []
        for para in str(text).split("\n"):
            cur = ""
            for word in para.split():
                trial = f"{cur} {word}".strip()
                if self.tw(trial, font) <= max_w:
                    cur = trial
                    continue
                if cur:
                    lines.append(cur)
                if self.tw(word, font) > max_w:  # unbreakable token: split by characters
                    chunk = ""
                    for ch in word:
                        if self.tw(chunk + ch, font) <= max_w:
                            chunk += ch
                        else:
                            lines.append(chunk)
                            chunk = ch
                    cur = chunk
                else:
                    cur = word
            lines.append(cur)
        return [l for l in lines] or [""]

    def start_align(self) -> str:
        return "r" if self.rtl else "l"

    def draw_text(self, s: Surface | None, text: str, font, fill, y: float, lh: float, x0: float, x1: float,
                  align: str, size: float, spaced: bool = False) -> None:
        if s is None:
            return
        w = self.tw(text, font) if not spaced else self._spaced_w(text, font, size)
        x = x0 if align == "l" else (x1 - w if align == "r" else x0 + (x1 - x0 - w) / 2)
        ty = y + (lh - size) / 2 - size * 0.12
        if spaced:
            cx = x
            for ch in text:
                s.draw.text((self.px(cx), self.px(ty)), ch, font=font, fill=fill)
                cx += font.getlength(ch) / self.S + size * 0.16
        else:
            s.draw.text((self.px(x), self.px(ty)), text, font=font, fill=fill, **self.tkw)
        s.boxes.append({"kind": "text", "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(lh, 1), "text": text})
        s.texts.append(text)

    def _spaced_w(self, text, font, size):
        return sum(font.getlength(c) for c in text) / self.S + size * 0.16 * max(0, len(text) - 1)

    def paragraph_lines(self, s, text, font, fill, y, size, lh_factor, x0, x1, align) -> float:
        lh = size * lh_factor
        lines = self.wrap(text, font, x1 - x0)
        for i, line in enumerate(lines):
            self.draw_text(s, line, font, fill, y + i * lh, lh, x0, x1, align, size)
        return len(lines) * lh

    # ---------------------------------------------------------- image helpers
    def _make_framed(self, src: Image.Image, bw: int, bh: int, frame: str | None) -> Image.Image:
        S = self.S
        limit = self.upscale_limit * S
        sw, sh = fit_size(src.size, (bw, bh), limit)
        radius = max(2, self.radius * S)
        im = None
        for _ in range(4):
            scr = src.resize((sw, sh), Image.LANCZOS)
            if frame in FRAMES:
                im = FRAMES[frame](scr)
            elif frame == "shadow":
                im = add_shadow(round_corners(scr, min(radius, 18 * S)), blur=int(14 * S), offset=(0, int(8 * S)), opacity=60, pad=int(26 * S))
            elif frame == "card":
                im = round_corners(scr, min(radius, 14 * S))
            else:
                im = scr.convert("RGBA")
            if im.width <= bw and im.height <= bh:
                break
            f = min(bw / im.width, bh / im.height) * 0.995
            sw, sh = max(8, int(sw * f)), max(8, int(sh * f))
        native_up = sw / max(1, src.width)
        if native_up > 1.2 * S:
            self.warnings.append(f"low resolution: an image is upscaled {native_up / S:.1f}x for its slot")
        return im

    def framed(self, path: str, box_w: float, box_h: float, frame: str | None) -> Image.Image:
        key = (path, round(box_w, 1), round(box_h, 1), frame)
        if key not in self._cache:
            self._cache[key] = self._make_framed(_load(path), self.px(box_w), self.px(box_h), frame)
        return self._cache[key]

    # ---------------------------------------------------------- block dispatcher
    def block(self, s: Surface | None, b: dict, y: float, th: Theme) -> float:
        fn = getattr(self, f"b_{b['type']}", None)
        if fn is None:
            raise LayoutError(f"Unknown block type '{b['type']}'")
        return fn(s, b, y, th)

    def b_spacer(self, s, b, y, th):
        return b["h"] * self.sp

    def b_heading(self, s, b, y, th):
        lvl = b.get("level", 1)
        size = {0: 92 * self.hs, 1: 64 * self.hs, 2: 40 * self.hs, 3: 24}[lvl]
        font = self.font(self.style["heading_font"] if lvl < 3 else "sans-bold", size)
        lh = size * 1.12
        top = y
        align = self.start_align()
        x0, x1 = self.margin, self.W - self.margin
        if b.get("eyebrow"):
            ef = self.font("sans-bold", 19)
            label = b["eyebrow"].upper() if (self.style.get("eyebrow_caps") and not self.rtl) else b["eyebrow"]
            self.draw_text(s, label, ef, th.accent, y, 30, x0, x1, align, 19, spaced=not self.rtl)
            y += 30 + 14
        lines = self.wrap(b["text"], font, self.cw)
        for i, line in enumerate(lines):
            self.draw_text(s, line, font, th.fg, y + i * lh, lh, x0, x1, align, size)
        y += len(lines) * lh
        if lvl <= 1:
            y += 22
            if s is not None:
                bx0 = x0 if align == "l" else x1 - 72
                s.draw.rectangle((self.px(bx0), self.px(y), self.px(bx0 + 72), self.px(y + 6)), fill=th.accent)
                s.boxes.append({"kind": "shape", "x": bx0, "y": y, "w": 72, "h": 6})
            y += 6
        y += {0: 36, 1: 34, 2: 18, 3: 12}[lvl] * self.sp
        return y - top

    def b_paragraph(self, s, b, y, th):
        size = {"lead": 34, "body": 26, "small": 19}[b.get("size", "body")]
        lhf = {"lead": 1.45, "body": 1.6, "small": 1.4}[b.get("size", "body")]
        font = self.font("sans", size)
        color = th.muted if b.get("muted") else th.fg
        measure = min(self.cw, 960)
        x0, x1 = (self.margin, self.margin + measure) if not self.rtl else (self.W - self.margin - measure, self.W - self.margin)
        h = self.paragraph_lines(s, b["text"], font, color, y, size, lhf, x0, x1, self.start_align())
        return h + 22 * self.sp

    def b_bullets(self, s, b, y, th):
        size, lh = 26, 26 * 1.55
        font = self.font("sans", size)
        gap = 14
        indent = 34
        top = y
        for item in b["items"]:
            if self.rtl:
                x1 = self.W - self.margin - indent
                x0 = max(self.margin, x1 - (940 - indent))
            else:
                x0 = self.margin + indent
                x1 = min(self.W - self.margin, self.margin + 940)
            lines = self.wrap(item, font, x1 - x0)
            if s is not None:
                bx = (self.W - self.margin - 12) if self.rtl else self.margin
                s.draw.rectangle((self.px(bx), self.px(y + lh / 2 - 6), self.px(bx + 12), self.px(y + lh / 2 + 6)), fill=th.accent)
            for i, line in enumerate(lines):
                self.draw_text(s, line, font, th.fg, y + i * lh, lh, x0, x1, self.start_align(), size)
            y += len(lines) * lh + gap
        return y - top + 8 * self.sp

    def b_statement(self, s, b, y, th):
        size = 46 * self.hs
        font = self.font(self.style["heading_font"], size)
        bar = 8
        pad = 36
        if self.rtl:
            x1 = self.W - self.margin - bar - pad
            x0 = max(self.margin, x1 - 1000)
        else:
            x0 = self.margin + bar + pad
            x1 = min(self.W - self.margin, x0 + 1000)
        lh = size * 1.3
        lines = self.wrap(b["text"], font, x1 - x0)
        h = len(lines) * lh
        if s is not None:
            bx = self.margin if not self.rtl else self.W - self.margin - bar
            s.draw.rectangle((self.px(bx), self.px(y), self.px(bx + bar), self.px(y + h)), fill=th.accent)
            s.boxes.append({"kind": "shape", "x": bx, "y": y, "w": bar, "h": h})
        for i, line in enumerate(lines):
            self.draw_text(s, line, font, th.fg, y + i * lh, lh, x0, x1, self.start_align(), size)
        return h + 32 * self.sp

    def b_chips(self, s, b, y, th):
        font = self.font("sans-bold", 20)
        hgt, padx, gap = 46, 24, 14
        x = self.margin if not self.rtl else self.W - self.margin
        row_y = y
        for t in b["items"]:
            w = self.tw(t, font) + padx * 2
            if (not self.rtl and x + w > self.W - self.margin) or (self.rtl and x - w < self.margin):
                row_y += hgt + gap
                x = self.margin if not self.rtl else self.W - self.margin
            cx0 = x if not self.rtl else x - w
            if s is not None:
                s.draw.rounded_rectangle((self.px(cx0), self.px(row_y), self.px(cx0 + w), self.px(row_y + hgt)),
                                         radius=self.px(hgt / 2), fill=th.card)
                s.boxes.append({"kind": "shape", "x": cx0, "y": row_y, "w": w, "h": hgt})
            self.draw_text(s, t, font, th.fg, row_y, hgt, cx0 + padx, cx0 + w - padx, "l" if not self.rtl else "r", 20)
            x = cx0 + w + gap if not self.rtl else cx0 - gap
        return row_y + hgt - y + 8

    def b_meta(self, s, b, y, th):
        items = b["items"]
        cols = max(1, b.get("cols", 3))
        gap = 40
        cw_cell = (self.cw - gap * (cols - 1)) / cols
        lf, vf = self.font("sans-bold", 18), self.font("sans", 26)
        total = 0.0
        for r0 in range(0, len(items), cols):
            row = items[r0:r0 + cols]
            heights = []
            for ci, it in enumerate(row):
                col = ci if not self.rtl else (cols - 1 - ci)
                x0 = self.margin + col * (cw_cell + gap)
                x1 = x0 + cw_cell
                lab = it["label"].upper() if not self.rtl else it["label"]
                self.draw_text(s, lab, lf, th.muted, y + total, 26, x0, x1, self.start_align(), 18, spaced=not self.rtl)
                lines = self.wrap(it["value"], vf, cw_cell)
                for i, line in enumerate(lines):
                    self.draw_text(s, line, vf, th.fg, y + total + 32 + i * 38, 38, x0, x1, self.start_align(), 26)
                heights.append(32 + len(lines) * 38)
            total += max(heights) + 24
        return total

    def b_palette(self, s, b, y, th):
        colors = b["colors"][:6]
        n = len(colors)
        cols = n if n <= 4 else 3
        gap = 20
        cell_w = (self.cw - gap * (cols - 1)) / cols
        cell_h = 300 if cols <= 3 else 260
        hf, nf = self.font("sans-bold", 28), self.font("sans", 20)
        rows = (n + cols - 1) // cols
        for idx, c in enumerate(colors):
            r, ci = divmod(idx, cols)
            col = ci if not self.rtl else (cols - 1 - ci)
            x0 = self.margin + col * (cell_w + gap)
            y0 = y + r * (cell_h + gap)
            rgb = hex_to_rgb(c["hex"])
            if s is not None:
                s.draw.rounded_rectangle((self.px(x0), self.px(y0), self.px(x0 + cell_w), self.px(y0 + cell_h)),
                                         radius=self.px(min(self.radius, 16)), fill=rgb,
                                         outline=_blend(rgb, th.fg, 0.25) if contrast_ratio(rgb, th.bg) < 1.4 else None, width=max(1, self.S))
                s.boxes.append({"kind": "shape", "x": x0, "y": y0, "w": cell_w, "h": cell_h})
            tc = (255, 255, 255) if relative_luminance(rgb) < 0.40 else (20, 20, 24)
            pad = 22
            self.draw_text(s, c["hex"], hf, tc, y0 + cell_h - 94, 36, x0 + pad, x0 + cell_w - pad, self.start_align(), 28)
            self.draw_text(s, f"{c.get('name', '')}  ·  {c['pct']}%", nf, tc, y0 + cell_h - 54, 30, x0 + pad, x0 + cell_w - pad, self.start_align(), 20)
        return rows * cell_h + (rows - 1) * gap + 28 * self.sp

    # ---- images
    def _caption(self, s, text, x0, x1, y, th) -> float:
        if not text:
            return 0.0
        f = self.font("sans", 18)
        lines = self.wrap(text, f, x1 - x0)
        for i, line in enumerate(lines):
            self.draw_text(s, line, f, th.muted, y + 8 + i * 26, 26, x0, x1, "c", 18)
        return 8 + len(lines) * 26

    def _paste(self, s: Surface, im: Image.Image, x: float, y: float, kind="image", visible=None):
        s.img.paste(im, (self.px(x), self.px(y)), im if im.mode == "RGBA" else None)
        w, h = im.width / self.S, im.height / self.S
        s.boxes.append({"kind": kind, "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1)})

    def b_image(self, s, b, y, th):
        box_w = self.cw * b.get("width_ratio", 1.0)
        box_h = b.get("max_height", 1100)
        im = self.framed(b["path"], box_w, box_h, b.get("frame"))
        w, h = im.width / self.S, im.height / self.S
        x = self.margin + (self.cw - w) / 2
        if s is not None:
            self._paste(s, im, x, y)
        cap = self._caption(s, b.get("caption"), self.margin, self.W - self.margin, y + h, th)
        return h + cap + 12 * self.sp

    def _cell_content(self, s, item, x0, y0, cw_, ch_, frame, th):
        if frame in ("card", None) or frame is None:
            if s is not None:
                s.draw.rounded_rectangle((self.px(x0), self.px(y0), self.px(x0 + cw_), self.px(y0 + ch_)),
                                         radius=self.px(min(self.radius, 14)), fill=th.card)
                s.boxes.append({"kind": "shape", "x": x0, "y": y0, "w": cw_, "h": ch_})
            pad = cw_ * 0.05
            im = self.framed(item["path"], cw_ - 2 * pad, ch_ - 2 * pad, None)
        else:
            im = self.framed(item["path"], cw_, ch_, frame)
        if s is not None:
            w, h = im.width / self.S, im.height / self.S
            self._paste(s, im, x0 + (cw_ - w) / 2, y0 + (ch_ - h) / 2)

    def b_grid(self, s, b, y, th):
        imgs, cols = b["images"], max(1, b["cols"])
        gap = b.get("gap", 28)
        cell_w = (self.cw - gap * (cols - 1)) / cols
        aspects = [i["aspect"] for i in imgs]
        med = statistics.median(aspects)
        cell_h = min(max(cell_w / med, cell_w * 0.55), cell_w * 1.7)
        total = 0.0
        for r0 in range(0, len(imgs), cols):
            row = imgs[r0:r0 + cols]
            cap_h = 0.0
            for ci, it in enumerate(row):
                col = ci if not self.rtl else (cols - 1 - ci)
                x0 = self.margin + col * (cell_w + gap)
                self._cell_content(s, it, x0, y + total, cell_w, cell_h, b.get("frame", "card"), th)
                cap_h = max(cap_h, self._caption(s, it.get("caption"), x0, x0 + cell_w, y + total + cell_h, th))
            total += cell_h + cap_h + gap
        return total - gap + 12 * self.sp

    def b_strip(self, s, b, y, th):
        imgs, frame = b["images"], b.get("frame", "card")
        gap = 36
        H = b.get("max_height", 800)
        for _ in range(3):
            ims = [self.framed(i["path"], 4000, H, frame) for i in imgs]
            total = sum(i.width for i in ims) / self.S + gap * (len(ims) - 1)
            if total <= self.cw:
                break
            H = H * self.cw / total * 0.99
        ims = [self.framed(i["path"], 4000, H, frame) for i in imgs]
        total = sum(i.width for i in ims) / self.S + gap * (len(ims) - 1)
        x = self.margin + (self.cw - total) / 2
        order = list(zip(imgs, ims))
        if self.rtl:
            order = order[::-1]
        tallest = max(i.height for i in ims) / self.S
        cap_h = 0.0
        for it, im in order:
            w = im.width / self.S
            if s is not None:
                self._paste(s, im, x, y + (tallest - im.height / self.S) / 2)
            cap_h = max(cap_h, self._caption(s, it.get("caption"), x, x + w, y + tallest, th))
            x += w + gap
        return tallest + cap_h + 8 * self.sp

    # ---------------------------------------------------------- page-level
    def theme_for(self, kind: str) -> Theme:
        return make_theme(self.style, self.accent_hex, kind)

    def measure(self, blocks: list[dict], th: Theme) -> list[float]:
        return [self.block(None, b, 0.0, th) for b in blocks]

    def paginate(self, page: dict) -> list[list[dict]]:
        """Split a page's blocks into chunks that fit max_page_height (block boundaries only)."""
        st = self.settings
        th = self.theme_for(page["bg"])
        top, bottom = self.margin * 0.9, self.margin * 0.7 + (0 if page.get("no_footer") else 90)
        limit = st["max_page_height"] - top - bottom
        blocks = [dict(b) for b in page["blocks"]]
        # shrink oversize images, split oversize paragraphs
        out: list[dict] = []
        for b in blocks:
            h = self.block(None, b, 0.0, th)
            if h > limit:
                if b["type"] == "image":
                    b["max_height"] = limit - 140
                    self._cache.clear()
                elif b["type"] == "paragraph" and "." in b["text"]:
                    sents = [x.strip() + "." for x in b["text"].split(".") if x.strip()]
                    mid = len(sents) // 2
                    out += [{**b, "text": " ".join(sents[:mid])}, {**b, "text": " ".join(sents[mid:])}]
                    continue
                elif b["type"] in ("strip", "grid") and len(b["images"]) > 1:
                    half = len(b["images"]) // 2
                    out += [{**b, "images": b["images"][:half]}, {**b, "images": b["images"][half:]}]
                    continue
                else:
                    raise LayoutError(f"Block '{b['type']}' on page '{page['id']}' is taller than a page ({h:.0f}px)")
            out.append(b)
        chunks, cur, cur_h = [], [], 0.0
        for b in out:
            h = self.block(None, b, 0.0, th)
            if cur and cur_h + h > limit:
                while cur and cur[-1]["type"] in ("heading", "spacer"):  # never strand a heading
                    b2 = cur.pop()
                    if b2["type"] == "heading":
                        carry = [b2]
                        break
                else:
                    carry = []
                chunks.append(cur)
                cur, cur_h = list(carry), sum(self.block(None, c, 0.0, th) for c in carry)
            cur.append(b)
            cur_h += h
        if cur:
            chunks.append(cur)
        self._cache.clear()
        return [c for c in chunks if c]

    def render(self, on_page: Callable[[dict, Image.Image], None] | None = None) -> list[dict]:
        """Render all pages. Returns page metadata; images are passed to on_page one at a time."""
        flat: list[tuple[dict, list[dict]]] = []
        for page in self.plan["pages"]:
            chunks = self.paginate(page)
            for k, blocks in enumerate(chunks):
                meta = {"id": page["id"] if k == 0 else f"{page['id']}-cont{k}", "section": page["section"],
                        "title": page["title"], "bg": page["bg"], "no_footer": page.get("no_footer", False),
                        "purpose": page["purpose"], "layout": page["layout"]}
                if k > 0:
                    blocks = [{"type": "heading", "text": f"{page['title']} ({self.tr['label']['continued']})", "level": 2, "eyebrow": ""}] + blocks
                flat.append((meta, blocks))
        total = len(flat)
        metas = []
        for idx, (meta, blocks) in enumerate(flat, 1):
            self._cache.clear()
            th = self.theme_for(meta["bg"])
            top = self.margin * 0.9
            hs = self.measure(blocks, th)
            footer = 0 if meta["no_footer"] else 90
            content_h = sum(hs)
            H = max(self.settings["min_page_height"] if meta["section"] != "closing" else 900,
                    top + content_h + self.margin * 0.7 + footer)
            H = int(-(-H // 2) * 2)  # even design px => identical heights at 1x and 2x
            offset = 0.0
            if meta["section"] == "closing":
                offset = max(0.0, (H - top - content_h - self.margin * 0.7) / 2)
            img = Image.new("RGB", (self.px(self.W), self.px(H)), th.bg)
            surf = Surface(img, ImageDraw.Draw(img), th)
            y = top + offset
            for b, h in zip(blocks, hs):
                n0 = len(surf.boxes)
                real = self.block(surf, b, y, th)
                surf.boxes.insert(n0, {"kind": "block", "type": b["type"], "x": self.margin, "y": round(y, 1), "w": self.cw, "h": round(real, 1)})
                y += real
            if not meta["no_footer"]:
                self._footer(surf, th, H, idx, total)
            meta.update({"index": idx, "width": self.W, "height": H, "scale": self.S,
                         "boxes": surf.boxes, "text": surf.texts})
            metas.append(meta)
            if on_page:
                on_page(meta, img)
            del img, surf
        for m in metas:
            m["of"] = total
        self.warnings = sorted(set(self.warnings))
        return metas

    def _footer(self, s: Surface, th: Theme, H: int, idx: int, total: int):
        y = H - 90
        s.draw.line((self.px(self.margin), self.px(y), self.px(self.W - self.margin), self.px(y)), fill=_blend(th.fg, th.bg, 0.8), width=max(1, self.S))
        f = self.font("sans", 18)
        name = self.plan["project"]["name"]
        num = f"{idx:02d} / {total:02d}"
        left_text, right_text = (name, num) if not self.rtl else (num, name)
        self.draw_text(s, left_text, f, th.muted, y + 30, 28, self.margin, self.W - self.margin, "l", 18)
        self.draw_text(s, right_text, f, th.muted, y + 30, 28, self.margin, self.W - self.margin, "r", 18)


def render_plan(plan: dict, settings: dict | None = None, scale: int = 1,
                on_page: Callable[[dict, Image.Image], None] | None = None) -> tuple[list[dict], list[str]]:
    r = PageRenderer(plan, settings, scale)
    metas = r.render(on_page)
    return metas, r.warnings
