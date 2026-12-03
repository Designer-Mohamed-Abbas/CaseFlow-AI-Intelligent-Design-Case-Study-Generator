"""Mockup discovery & matching.

Sources:
  * LOCAL library: folders of PNG/JPG(/WebP) mockups (+ optional sidecar JSON for tags, licence, screen rect).
  * ONLINE registry: config/mockup_sources.json - used only to point the user at official sites.
    No scraping, no auth/paywall bypass, no invented deep links (only registry URLs are ever returned).
PSD files are listed but flagged unusable (no reliable smart-object renderer is bundled).
"""
from __future__ import annotations

import sys
import pathlib

if __package__ in (None, ""):  # allow `python scripts/<name>.py` without installing anything
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    __package__ = "scripts"

import argparse
import json
import math
import re
import sys
from pathlib import Path

from PIL import Image

from .common import CONFIG_DIR, InvalidInputError, get_category, get_logger, load_json, load_settings, natural_key
from .mockup_processor import detect_screen_rect

log = get_logger("caseflow.mockups")
USABLE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
SYNONYMS = {
    "phone": {"phone", "iphone", "smartphone", "mobile", "android", "device"},
    "laptop": {"laptop", "macbook", "notebook"},
    "desktop": {"desktop", "imac", "monitor", "display", "pc"},
    "business-card": {"business-card", "businesscard", "card", "cards", "namecard"},
    "poster": {"poster", "billboard", "flyer", "frame", "print"},
    "box": {"box", "package", "packaging", "carton"},
    "bottle": {"bottle", "jar", "can", "container"},
}
UI_CATEGORIES = {"mobile-app", "website", "ecommerce", "dashboard", "social-media"}


def _tokens(text: str) -> set[str]:
    toks = set(re.split(r"[^a-z0-9]+", text.lower()))
    toks.discard("")
    expanded = set(toks)
    for canon, group in SYNONYMS.items():
        if toks & group:
            expanded.add(canon)
            expanded |= group
    return expanded


class MockupAsset(dict):
    """dict subclass: path, name, tags, width, height, aspect, has_alpha, screen_rect, license, source, usable, reason"""


class MockupLibrary:
    def __init__(self, dirs: list[Path | str] | None = None):
        self.dirs = [Path(d) for d in (dirs or [])]
        self.assets: list[MockupAsset] = []

    def scan(self) -> list[MockupAsset]:
        self.assets = []
        for d in self.dirs:
            if not d.exists() or not d.is_dir():
                log.warning("Mockup folder not found: %s", d)
                continue
            catalog = {}
            if (d / "library.json").exists():
                try:
                    catalog = load_json(d / "library.json")
                except Exception as exc:
                    log.warning("Bad library.json in %s: %s", d, exc)
            for f in sorted((p for p in d.rglob("*") if p.is_file()), key=natural_key):
                ext = f.suffix.lower()
                if ext == ".psd":
                    self.assets.append(MockupAsset(path=str(f), name=f.stem, tags=sorted(_tokens(f.stem)), usable=False,
                                                   reason="PSD needs a Photoshop-compatible renderer; export a PNG with a transparent screen/area instead",
                                                   license="unknown", source="local"))
                    continue
                if ext not in USABLE_EXT:
                    continue
                meta = {}
                side = f.with_suffix(".json")
                if side.exists():
                    try:
                        meta = load_json(side)
                    except Exception as exc:
                        log.warning("Bad sidecar %s: %s", side, exc)
                meta = {**catalog.get(f.name, {}), **meta}
                try:
                    with Image.open(f) as im:
                        im.load()
                        w, h = im.size
                        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
                        screen = meta.get("screen") or (detect_screen_rect(im) if has_alpha and max(w, h) <= 5000 else None)
                except Exception as exc:
                    self.assets.append(MockupAsset(path=str(f), name=f.stem, tags=[], usable=False, reason=f"unreadable: {exc}",
                                                   license="unknown", source="local"))
                    continue
                tags = _tokens(f.stem) | _tokens(f.parent.name) | {t.lower() for t in meta.get("tags", [])}
                self.assets.append(MockupAsset(
                    path=str(f), name=f.stem, tags=sorted(tags), width=w, height=h, aspect=round(w / h, 4),
                    has_alpha=bool(has_alpha), screen_rect=list(screen) if screen else None,
                    license=meta.get("license", "unknown"),
                    commercial_use_verified=bool(meta.get("commercial_use_verified", False)),
                    source=meta.get("source", "local"), usable=True, reason=""))
        return self.assets

    def match(self, category_id: str, design_aspect: float | None = None, settings: dict | None = None,
              limit: int | None = None) -> list[dict]:
        settings = settings or load_settings()
        cfg = settings["mockups"]
        cat = get_category(category_id)
        wanted = _tokens(" ".join(cat.get("mockup_tags", [])))
        ranked = []
        for a in self.assets:
            if not a.get("usable"):
                continue
            reasons, score = [], 0.0
            overlap = wanted & set(a["tags"])
            if overlap:
                s = min(6.0, 2.0 * len(overlap) ** 0.5 * 1.4)
                score += s
                reasons.append(f"tags match: {', '.join(sorted(overlap)[:4])}")
            if design_aspect and a.get("screen_rect"):
                sw, sh = a["screen_rect"][2:]
                diff = abs(math.log((sw / sh) / design_aspect))
                bonus = 2.0 * max(0.0, 1 - diff / 0.5)
                score += bonus
                reasons.append(f"screen aspect fits design (Δ={diff:.2f})")
            elif design_aspect and not a.get("screen_rect") and category_id in UI_CATEGORIES:
                score -= 1.0
                reasons.append("no detectable screen area for a UI project")
            if category_id in UI_CATEGORIES and a.get("screen_rect"):
                score += 1.0
                reasons.append("transparent screen cut-out available")
            longest = max(a["width"], a["height"])
            if longest >= cfg["min_longest_side"]:
                score += 1.0
                reasons.append(f"resolution OK ({longest}px)")
            elif longest < 600:
                score -= 2.0
                reasons.append(f"low resolution ({longest}px)")
            if a.get("license") not in (None, "", "unknown"):
                score += 0.5
                reasons.append(f"licence recorded: {a['license']}")
            if score >= cfg["min_match_score"] and overlap:
                ranked.append({"score": round(score, 2), "reasons": reasons, "asset": dict(a)})
        ranked.sort(key=lambda r: -r["score"])
        return ranked[: (limit or cfg["max_per_project"])]


def load_registry() -> dict:
    return load_json(CONFIG_DIR / "mockup_sources.json")


def online_sources(category_id: str | None = None) -> dict:
    """Registry-only. Returns official homepages for MANUAL browsing; never constructs search/deep URLs."""
    reg = load_registry()
    tags = []
    if category_id:
        tags = get_category(category_id).get("mockup_tags", [])
    return {"policy": reg["policy"], "suggested_search_terms": tags, "sources": reg["sources"]}


def licence_summary(matches: list[dict]) -> list[dict]:
    out = []
    for m in matches:
        a = m["asset"]
        out.append({"mockup": a["name"], "source": a.get("source"), "license": a.get("license", "unknown"),
                    "commercial_use_verified": a.get("commercial_use_verified", False),
                    "warning": None if a.get("commercial_use_verified") else
                    "Licence not verified for commercial use - confirm before publishing."})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scan local mockups, match to a category, or list online sources.")
    ap.add_argument("--dir", action="append", default=[], help="local mockup folder (repeatable)")
    ap.add_argument("--category", default=None)
    ap.add_argument("--aspect", type=float, default=None, help="design aspect ratio w/h")
    ap.add_argument("--online", action="store_true", help="print the online source registry")
    a = ap.parse_args(argv)
    try:
        if a.online:
            print(json.dumps(online_sources(a.category), ensure_ascii=False, indent=2))
            return 0
        lib = MockupLibrary(a.dir)
        lib.scan()
        if a.category:
            res = lib.match(a.category, a.aspect)
            print(json.dumps({"matches": res, "licences": licence_summary(res),
                              "fallback": None if res else "No suitable mockup: clean presentation layout will be used."},
                             ensure_ascii=False, indent=2))
        else:
            print(json.dumps(lib.assets, ensure_ascii=False, indent=2))
    except InvalidInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
