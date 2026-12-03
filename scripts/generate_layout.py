"""Layout planner: project data + template JSON + style  ->  page-by-page plan (pure data).

The plan is rendered by render_pages.py. Content, layout recipes, style, and rendering are separate:
  * templates/<name>/template.json  -> which sections, in what order, when they apply
  * templates/_styles/styles.json   -> typography / colour / spacing systems
  * config/i18n.json                -> labels (en / ar)
  * LAYOUTS (below)                 -> section layout recipes (extension point)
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

from .common import (TEMPLATES_DIR, CONFIG_DIR, InvalidInputError, LayoutError, contrast_ratio, get_logger,
                     hex_to_rgb, load_json, load_settings, rgb_to_hex)
from .prepare_content import as_blocks

log = get_logger("caseflow.layout")
DEPTH_ORDER = ["short", "standard", "detailed", "premium"]

PURPOSES = {
    "cover": "Hook: project name, type and hero visual", "overview": "Explain what the project is",
    "background": "Context behind the project", "objectives": "State what the project set out to achieve",
    "audience": "Who the work is for", "creative_direction": "Explain the creative approach",
    "concept": "Single-idea statement of the concept", "visual_identity": "Show the core identity visuals",
    "typography": "Document the typography supplied by the designer", "color_palette": "Measured colour palette",
    "applications": "Show the design in use", "mockups": "Present work in realistic context",
    "deliverables": "List what was delivered", "campaign": "Show the campaign as a feed", "posts": "Selected posts in detail",
    "key_visual": "Lead with the strongest visual", "details": "Close-up detail views", "structure": "Show form and structure",
    "gallery": "Selected work", "problem": "Problem the product addresses", "goals": "Project goals",
    "users": "Who the users are", "research": "Research insights supplied by the designer", "personas": "Personas supplied by the designer",
    "journey": "User journey", "architecture": "Information architecture", "flows": "User flow diagrams",
    "wireframes": "Wireframes", "ui_design": "Primary UI screens in device context", "design_system": "Colour and component system",
    "interaction": "Interaction notes", "prototype": "Prototype link", "usability": "Usability testing supplied by the designer",
    "results": "Results supplied by the designer", "final_screens": "Remaining final screens",
    "recommendations": "Clearly-labelled proposals (not performed work)", "conclusion": "Wrap-up", "closing": "Close with credits",
    "detail_pages": "Premium: one full page per artwork",
}


# ------------------------------------------------------------------ loading
def load_template(name: str) -> dict:
    path = TEMPLATES_DIR / name / "template.json"
    if not path.exists():
        raise InvalidInputError(f"Template '{name}' not found at {path}")
    return load_json(path)


def load_styles() -> dict:
    return load_json(TEMPLATES_DIR / "_styles" / "styles.json")


def load_i18n(lang: str) -> dict:
    return load_json(CONFIG_DIR / "i18n.json")[lang]


# ------------------------------------------------------------------ style
def select_style(category: str, summary: dict, requested: str | None = None) -> tuple[dict, str]:
    data = load_styles()
    by_id = {s["id"]: s for s in data["styles"]}
    if requested:
        if requested not in by_id:
            raise InvalidInputError(f"Unknown style '{requested}'. Available: {', '.join(by_id)}")
        return dict(by_id[requested]), "requested by user"
    prefs = data["affinity"].get(category, ["minimal-professional"])
    bright, sat = summary.get("mean_brightness", 0.5) or 0.5, summary.get("mean_saturation", 0.3) or 0.3
    choice, why = prefs[0], f"default for {category}"
    if "luxury-branding" in prefs and bright < 0.30:
        choice, why = "luxury-branding", "dark artwork + brand/packaging project"
    elif "bold-experimental" in prefs and sat > 0.50:
        choice, why = "bold-experimental", "highly saturated artwork"
    elif "minimal-professional" in prefs and bright > 0.75 and sat < 0.22:
        choice, why = "minimal-professional", "bright, low-saturation artwork"
    return dict(by_id[choice]), why


def resolve_accent(style: dict, palette: list[dict]) -> tuple[str, str]:
    bg = hex_to_rgb(style["bg"])
    best, best_score = None, 0.0
    for c in palette:
        rgb = hex_to_rgb(c["hex"])
        h, s, v = colorsys.rgb_to_hsv(*[x / 255 for x in rgb])
        if c["pct"] < 2 or s < 0.35 or v < 0.25:
            continue
        score = s * (c["pct"] ** 0.3)
        if score > best_score:
            best, best_score = rgb, score
    if best is None or style.get("accent_mode") != "project":
        return style["accent"], "style fallback"
    target = (0, 0, 0) if sum(bg) > 380 else (255, 255, 255)
    cur = best
    for step in range(8):
        if contrast_ratio(cur, bg) >= 3.0:
            return rgb_to_hex(cur), "from project palette" + (" (adjusted for contrast)" if step else "")
        cur = tuple(int(c + (t - c) * 0.15) for c, t in zip(cur, target))
    return style["accent"], "style fallback (palette colour lacked contrast)"


# ------------------------------------------------------------------ requirement evaluation
class Ctx:
    def __init__(self, project: dict, mockups: list[dict], settings: dict):
        self.p = project
        self.b = project["brief"]
        self.lang = project["language"]
        self.tr = load_i18n(self.lang)
        self.images = project["images"]
        self.palette = project["project_palette"]
        self.mockups = mockups or []
        self.rank = DEPTH_ORDER.index(project["depth"])
        self.shown: set[str] = set()
        self.settings = settings
        self.family = project["family"]
        self.variant_cycle = 0

    def title(self, sid: str) -> str:
        return self.tr["section"].get(sid, sid.replace("_", " ").title())


def _satisfied(req: str, ctx: Ctx) -> bool:
    kind, _, rest = req.partition(":")
    if kind == "brief":
        return bool(ctx.b.get(rest))
    if kind == "palette":
        return bool(ctx.palette)
    if kind == "mockups":
        return bool(ctx.mockups)
    if kind == "flag":
        return bool(ctx.b.get(rest))
    if kind == "images":
        if rest == "any":
            return bool(ctx.images)
        if rest.startswith("role:"):
            return any(i["role"] == rest[5:] for i in ctx.images)
        if rest.startswith("count>="):
            return len(ctx.images) >= int(rest[7:])
    raise LayoutError(f"Unknown requirement '{req}' in template")


# ------------------------------------------------------------------ block helpers
def heading(ctx: Ctx, sid: str, level: int = 1, text: str | None = None) -> dict:
    return {"type": "heading", "text": text or ctx.title(sid), "level": level, "eyebrow": ""}


def img_entry(i: dict) -> dict:
    return {"path": i["path"], "caption": i.get("caption") or None, "aspect": i["aspect"]}


def text_blocks(value, lead: bool = False) -> list[dict]:
    kind, items = as_blocks(value)
    if kind == "bullets":
        return [{"type": "bullets", "items": items}]
    return [{"type": "paragraph", "text": p, "size": "lead" if (lead and n == 0) else "body"} for n, p in enumerate(items)]


def pick_images(ctx: Ctx, params: dict) -> list[dict]:
    imgs = list(ctx.images)
    roles = params.get("roles")
    if roles:
        sel = [i for i in imgs if i["role"] in roles]
        imgs = sel or imgs
    if params.get("unused_only"):
        imgs = [i for i in imgs if i["id"] not in ctx.shown]
    if params.get("skip_first") and len(imgs) > 1:
        imgs = imgs[1:]
    if params.get("max_items"):
        imgs = imgs[: params["max_items"]]
    return imgs


def _cols_for(images: list[dict]) -> int:
    n = len(images)
    portrait = sum(1 for i in images if i["aspect"] < 0.9) / max(1, n)
    if n <= 2:
        return max(1, n)
    if portrait >= 0.6:
        return 4 if n >= 4 and n % 4 == 0 else 3
    return 3 if n >= 6 else 2


def gallery_blocks(images: list[dict], variant: str, ctx: Ctx) -> list[dict]:
    n = len(images)
    if n == 0:
        return []
    if variant == "auto":
        variant = "single_hero" if n == 1 else ("pairs" if n == 2 else ("hero_first" if n == 3 else ("grid" if n == 4 else "mosaic")))
    entries = [img_entry(i) for i in images]
    blocks: list[dict] = []
    if variant == "single_hero" or n == 1:
        blocks.append({"type": "image", **entries[0], "frame": "shadow", "max_height": 1250})
        for e in entries[1:]:
            blocks += [{"type": "spacer", "h": 36}, {"type": "image", **e, "frame": "shadow", "max_height": 1250}]
    elif variant == "hero_first":
        blocks.append({"type": "image", **entries[0], "frame": "shadow", "max_height": 1100})
        rest = entries[1:]
        if rest:
            blocks.append({"type": "spacer", "h": 36})
            blocks.append({"type": "grid", "images": rest, "cols": min(len(rest), _cols_for(images[1:]) or 2), "frame": "card"})
    elif variant == "pairs":
        for k in range(0, n, 2):
            chunk = entries[k:k + 2]
            blocks.append({"type": "grid", "images": chunk, "cols": 2 if len(chunk) == 2 else 1, "frame": "card"})
            blocks.append({"type": "spacer", "h": 28})
    elif variant == "mosaic":
        sizes, k, flip = [3, 2], 0, 0
        while k < n:
            take = sizes[flip % 2]
            chunk = entries[k:k + take]
            blocks.append({"type": "grid", "images": chunk, "cols": len(chunk), "frame": "card", "gap": 24})
            blocks.append({"type": "spacer", "h": 24})
            k += take
            flip += 1
    else:  # grid
        blocks.append({"type": "grid", "images": entries, "cols": _cols_for(images), "frame": "card"})
    return blocks


# ------------------------------------------------------------------ layout recipes
def L_cover(ctx, sec):
    p, b = ctx.p, ctx.b
    hero = next((i for i in ctx.images if i["role"] == "hero" or i.get("hero")), ctx.images[0] if ctx.images else None)
    from .common import get_category
    cat_label = get_category(p["category"]).get("label_ar") if ctx.lang == "ar" else p["category_label"]
    blocks = [{"type": "heading", "eyebrow": f"{cat_label}  ·  {ctx.tr['label']['case_study']}",
               "text": p["name"], "level": 0}]
    if b.get("tagline"):
        blocks.append({"type": "paragraph", "text": b["tagline"], "size": "lead"})
    if hero:
        ctx.shown.add(hero["id"])
        frame = "shadow"
        if ctx.family == "uiux":
            frame = "phone" if hero["aspect"] < 0.62 else ("browser" if hero["aspect"] > 1.25 else "shadow")
        blocks += [{"type": "spacer", "h": 48},
                   {"type": "image", **img_entry(hero), "frame": frame, "max_height": 1000, "width_ratio": 0.9 if frame == "phone" else 1.0}]
    chips = [c for c in [p.get("subcategory") and p["subcategory"].replace("-", " ").title(), b.get("client_type") and ctx.tr["label"]["concept_project" if b["client_type"] == "concept" else "real_project"]] if c]
    if chips:
        blocks += [{"type": "spacer", "h": 36}, {"type": "chips", "items": chips}]
    return blocks


def L_text_meta(ctx, sec):
    b, lb = ctx.b, ctx.tr["label"]
    blocks = [heading(ctx, sec["id"])] + text_blocks(b[sec["params"]["field"]], lead=True)
    meta = []
    if b.get("client_type"):
        meta.append({"label": lb["type"], "value": lb["concept_project" if b["client_type"] == "concept" else "real_project"]})
    for key, lab in (("client", "client"), ("role", "role"), ("timeline", "timeline"), ("year", "year")):
        if b.get(key):
            meta.append({"label": lb[lab], "value": b[key]})
    if b.get("tools"):
        meta.append({"label": lb["tools"], "value": ", ".join(b["tools"])})
    if meta:
        blocks += [{"type": "spacer", "h": 40}, {"type": "meta", "items": meta, "cols": min(3, len(meta))}]
    return blocks


def L_text(ctx, sec):
    return [heading(ctx, sec["id"])] + text_blocks(ctx.b[sec["params"]["field"]])


def L_statement(ctx, sec):
    return [heading(ctx, sec["id"])] + [{"type": "statement", "text": t} for t in as_blocks(ctx.b[sec["params"]["field"]])[1]]


def L_typography(ctx, sec):
    return [heading(ctx, sec["id"])] + text_blocks(ctx.b["typography"], lead=True)


def L_gallery(ctx, sec):
    prm = sec.get("params", {})
    imgs = pick_images(ctx, prm)
    if not imgs:
        return None
    ctx.shown.update(i["id"] for i in imgs)
    return [heading(ctx, sec["id"])] + gallery_blocks(imgs, prm.get("variant", "auto"), ctx)


def L_feed_strip(ctx, sec):
    imgs = pick_images(ctx, sec.get("params", {}))
    if not imgs:
        return None
    ctx.shown.update(i["id"] for i in imgs)
    blocks = [heading(ctx, sec["id"])]
    per_row = 4 if len(imgs) >= 8 else (3 if len(imgs) >= 3 else len(imgs))
    entries = [img_entry(i) for i in imgs]
    for k in range(0, len(entries), per_row):
        blocks += [{"type": "strip", "images": entries[k:k + per_row], "frame": "card", "max_height": 640}, {"type": "spacer", "h": 28}]
    return blocks


def L_device_showcase(ctx, sec):
    prm = sec["params"]
    imgs = pick_images(ctx, {"roles": prm.get("roles")})
    if not imgs:
        return None
    frame, wide = prm["frame"], prm.get("wide", False)
    # adapt frame to what was actually submitted (a phone project may contain wide screens)
    limit = 6 if ctx.rank >= 3 else (4 if not wide else 3)
    imgs = imgs[:limit]
    ctx.shown.update(i["id"] for i in imgs)
    entries = [img_entry(i) for i in imgs]
    blocks = [heading(ctx, sec["id"])]
    if wide:
        blocks.append({"type": "image", **entries[0], "frame": frame, "max_height": 1150})
        rest = entries[1:]
        if rest:
            blocks += [{"type": "spacer", "h": 40}, {"type": "grid", "images": rest, "cols": min(2, len(rest)), "frame": "browser" if frame == "laptop" else frame}]
    else:
        for k in range(0, len(entries), 4):
            blocks += [{"type": "strip", "images": entries[k:k + 4], "frame": "phone", "max_height": 1000}, {"type": "spacer", "h": 40}]
    return blocks


def L_palette(ctx, sec):
    return [heading(ctx, sec["id"]), {"type": "palette", "colors": ctx.palette},
            {"type": "paragraph", "text": ctx.tr["label"]["palette_note"], "size": "small", "muted": True}]


def L_design_system(ctx, sec):
    blocks = [heading(ctx, sec["id"]), {"type": "palette", "colors": ctx.palette},
              {"type": "paragraph", "text": ctx.tr["label"]["palette_note"], "size": "small", "muted": True}]
    if ctx.b.get("typography"):
        blocks += [{"type": "spacer", "h": 36}, heading(ctx, "typography", level=2)] + text_blocks(ctx.b["typography"])
    if ctx.b.get("design_system_notes"):
        blocks += [{"type": "spacer", "h": 36}] + text_blocks(ctx.b["design_system_notes"])
    return blocks


def L_mockups(ctx, sec):
    blocks = [heading(ctx, sec["id"])]
    for k, m in enumerate(ctx.mockups):
        blocks += [{"type": "image", "path": m["path"], "caption": None, "aspect": m["aspect"], "frame": None, "max_height": 1150},
                   {"type": "paragraph", "text": f"{m['name']}  -  {m.get('license', 'unknown')}", "size": "small", "muted": True},
                   {"type": "spacer", "h": 36}]
    return blocks


def L_deliverables(ctx, sec):
    blocks = [heading(ctx, sec["id"])]
    if ctx.b.get("deliverables"):
        blocks.append({"type": "bullets", "items": ctx.b["deliverables"]})
    px = ctx.tr["label"]["pixels"]
    entries = [{"path": i["path"], "caption": f"{i['name']} - {i['width']}x{i['height']} {px}", "aspect": i["aspect"]} for i in ctx.images]
    blocks += [{"type": "spacer", "h": 32}, {"type": "grid", "images": entries, "cols": 3 if len(entries) >= 3 else len(entries), "frame": "card"}]
    return blocks


def L_personas(ctx, sec):
    blocks = [heading(ctx, sec["id"])]
    for pr in ctx.b["personas"]:
        if pr["name"]:
            blocks.append({"type": "heading", "text": pr["name"], "level": 2, "eyebrow": ""})
        if pr["description"]:
            blocks.append({"type": "paragraph", "text": pr["description"], "size": "body"})
        blocks.append({"type": "spacer", "h": 28})
    return blocks


def L_flow(ctx, sec):
    imgs = [i for i in ctx.images if i["role"] in sec["params"]["roles"]]
    if not imgs:
        return None
    ctx.shown.update(i["id"] for i in imgs)
    blocks = [heading(ctx, sec["id"])]
    for i in imgs:
        blocks += [{"type": "image", **img_entry(i), "frame": "card", "max_height": 1200}, {"type": "spacer", "h": 32}]
    return blocks


def L_prototype(ctx, sec):
    return [heading(ctx, sec["id"]), {"type": "paragraph", "text": f"{ctx.tr['label']['open_prototype']}: {ctx.b['prototype_url']}", "size": "lead"}]


def L_recommendations(ctx, sec):
    recs = ctx.b.get("recommendations")
    if not recs:
        recs = ([ "Validate the main flows with usability testing before development.",
                  "Document reusable components in a shared design system.",
                  "Check colour contrast and accessibility on the key screens."] if ctx.family == "uiux" else
                ["Extend the identity across further touchpoints.",
                 "Write usage guidelines for the palette and typography.",
                 "Test the applications in real print and digital contexts."])
        if ctx.lang == "ar":
            recs = (["التحقق من المسارات الرئيسية عبر اختبار قابلية الاستخدام قبل التطوير.", "توثيق المكوّنات القابلة لإعادة الاستخدام في نظام تصميم مشترك.", "فحص تباين الألوان وإمكانية الوصول في الشاشات الرئيسية."]
                    if ctx.family == "uiux" else
                    ["توسيع الهوية لتشمل نقاط تواصل إضافية.", "كتابة إرشادات استخدام للألوان والخطوط.", "اختبار التطبيقات في سياقات الطباعة والعرض الرقمي الفعلية."])
    return [heading(ctx, sec["id"]), {"type": "paragraph", "text": ctx.tr["label"]["proposed"], "size": "small", "muted": True},
            {"type": "bullets", "items": recs}]


def L_closing(ctx, sec):
    blocks = [{"type": "spacer", "h": 120}, {"type": "heading", "text": ctx.title("closing"), "level": 0, "eyebrow": ""}]
    if ctx.b.get("credits"):
        blocks += [{"type": "spacer", "h": 24}, {"type": "heading", "text": ctx.tr["label"]["credits"], "level": 3, "eyebrow": ""}] + text_blocks(ctx.b["credits"])
    blocks.append({"type": "spacer", "h": 120})
    return blocks


def L_image_only(ctx, sec):
    pages = []
    for i in ctx.images[:8]:
        pages.append([{"type": "image", **img_entry(i), "frame": "shadow", "max_height": 1500, "caption": i.get("caption") or i["name"]}])
    return {"pages": pages}


LAYOUTS = {
    "cover": L_cover, "text_meta": L_text_meta, "text": L_text, "statement": L_statement, "typography": L_typography,
    "gallery": L_gallery, "feed_strip": L_feed_strip, "device_showcase": L_device_showcase, "palette": L_palette,
    "design_system": L_design_system, "mockups": L_mockups, "deliverables": L_deliverables, "personas": L_personas,
    "flow": L_flow, "prototype": L_prototype, "recommendations": L_recommendations, "closing": L_closing,
    "image_only": L_image_only,
}
# the layout recipes that read a brief field directly
for _alias, _field in (("interaction", "interaction"), ("usability_testing", "usability_testing"), ("results", "results")):
    LAYOUTS.setdefault(_alias, L_text)


def register_layout(name: str, fn) -> None:
    """Extension point: add a new layout recipe fn(ctx, section) -> blocks | {'pages': [...]} | None."""
    LAYOUTS[name] = fn


# ------------------------------------------------------------------ planner
def build_plan(project: dict, mockups: list[dict] | None = None, settings: dict | None = None) -> dict:
    settings = settings or load_settings()
    template = load_template(project["template"])
    style, why = select_style(project["category"], project["analysis_summary"], project.get("style_request"))
    accent, accent_src = resolve_accent(style, project["project_palette"])
    ctx = Ctx(project, mockups or [], settings)
    if not project["images"]:
        raise InvalidInputError("The project has no images to build a case study from.")

    pages: list[dict] = []
    rhythm = template.get("page_rhythm") or ["base", "alt"]
    omitted: list[dict] = []
    for sec in template["sections"]:
        if DEPTH_ORDER.index(sec.get("min_depth", "standard")) > ctx.rank:
            omitted.append({"section": sec["id"], "reason": f"needs depth >= {sec['min_depth']}"})
            continue
        unmet = [r for r in sec.get("requires", []) if not _satisfied(r, ctx)]
        if unmet:
            omitted.append({"section": sec["id"], "reason": f"missing: {', '.join(unmet)}"})
            continue
        fn = LAYOUTS.get(sec["layout"])
        if fn is None:
            raise LayoutError(f"Template '{template['id']}' uses unknown layout '{sec['layout']}'")
        res = fn(ctx, sec)
        if not res:
            omitted.append({"section": sec["id"], "reason": "nothing to show"})
            continue
        block_lists = res["pages"] if isinstance(res, dict) else [res]
        for k, blocks in enumerate(block_lists):
            pages.append({"id": sec["id"] if k == 0 else f"{sec['id']}-{k + 1}", "section": sec["id"],
                          "title": ctx.title(sec["id"]), "layout": sec["layout"],
                          "purpose": PURPOSES.get(sec["id"], sec["id"]), "blocks": blocks})

    # merge runs of short text-only sections onto one page (avoids a sparse page per paragraph)
    merged: list[dict] = []
    for pg in pages:
        prev = merged[-1] if merged else None
        if (prev and pg["layout"] in ("text", "statement") and prev["layout"] in ("text", "statement", "text_meta")
                and prev.get("_n", 1) < 3 and len(prev["blocks"]) + len(pg["blocks"]) <= 9):
            sub = [dict(b) for b in pg["blocks"]]
            if sub and sub[0]["type"] == "heading":
                sub[0] = {**sub[0], "level": 2, "eyebrow": ""}
            prev["blocks"] += [{"type": "spacer", "h": 56}] + sub
            prev["_n"] = prev.get("_n", 1) + 1
            prev["merged_sections"] = prev.get("merged_sections", [prev["section"]]) + [pg["section"]]
            prev["purpose"] += " + " + pg["purpose"]
        else:
            merged.append(pg)
    pages = merged
    for pg in pages:
        pg.pop("_n", None)

    # backgrounds + section numbers
    n = 0
    for idx, pg in enumerate(pages):
        if pg["section"] == "cover":
            pg["bg"], pg["no_footer"] = "dark", True
        elif pg["section"] == "closing":
            pg["bg"], pg["no_footer"] = "dark", True
        else:
            n += 1
            pg["bg"] = rhythm[(n - 1) % len(rhythm)] if rhythm[(n - 1) % len(rhythm)] != "dark" else "alt"
            pg["no_footer"] = False
            if pg["blocks"] and pg["blocks"][0]["type"] == "heading" and pg["blocks"][0]["level"] == 1:
                pg["blocks"][0]["eyebrow"] = f"{n:02d}"
    return {
        "project": {"name": project["name"], "category": project["category"], "family": project["family"],
                    "language": project["language"], "depth": project["depth"], "quality": project["quality"]},
        "template": template["id"], "style": {**style, "resolved_accent": accent, "accent_source": accent_src, "selection_reason": why},
        "rtl": project["language"] == "ar", "pages": pages, "omitted_sections": omitted,
        "warnings": list(project.get("warnings", [])),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build a layout plan from a project-data.json")
    ap.add_argument("project_data")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    try:
        plan = build_plan(load_json(a.project_data))
    except (InvalidInputError, LayoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    text = json.dumps(plan, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
