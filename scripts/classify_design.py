"""Heuristic design-category classification with an explicit clarification path.

HONEST NOTE: this is a transparent rule/score system over (a) user text + file names and
(b) measurable image features from analyze_design. The returned `confidence` is a
*decision heuristic* (share of total score), NOT a calibrated probability. Claude's own
visual judgement should be passed in as `hint` text or `--category` when it disagrees.
"""
from __future__ import annotations

import sys
import pathlib

if __package__ in (None, ""):  # allow `python scripts/<name>.py` without installing anything
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    __package__ = "scripts"

import argparse
import json
import re
import sys
from pathlib import Path

from .common import InvalidInputError, get_category, get_logger, load_categories, load_settings

log = get_logger("caseflow.classify")
PRIOR_DEFAULT = 0.03
PRIOR_GENERIC = 0.06  # graphic-design: mild fallback so "no signal" lands below the threshold


def _keyword_hits(text: str, keywords: list[str]) -> list[str]:
    text = (text or "").lower()
    hits = []
    for kw in keywords:
        k = kw.lower()
        if re.search(r"[\u0600-\u06FF]", k):
            if k in text:
                hits.append(kw)
            continue
        if re.search(r"(?<![\w])" + re.escape(k) + r"(?![\w])", text):
            hits.append(kw)
    return hits


def _add(scores: dict, signals: list, cat: str, weight: float, why: str) -> None:
    scores[cat] = scores.get(cat, 0.0) + weight
    signals.append({"category": cat, "weight": round(weight, 2), "why": why})


def classify(analysis: dict, hint: str = "", filenames: list[str] | None = None,
             settings: dict | None = None, override: str | None = None) -> dict:
    """Return the classification decision dict. Pure function => deterministic and testable."""
    settings = settings or load_settings()
    cfg = settings["classification"]
    cats = load_categories()

    if override:
        cat = get_category(override)
        return _result(cat, 1.0, 1.0, False, [], [], "user-override", cfg, "")

    scores = {c["id"]: (PRIOR_GENERIC if c["id"] == "graphic-design" else PRIOR_DEFAULT) for c in cats}
    signals: list[dict] = []

    # 1) user text hints (strongest)
    for c in cats:
        hits = _keyword_hits(hint, c["keywords"])
        if hits:
            _add(scores, signals, c["id"], min(2.0, 1.0 * len(hits)), f"hint keywords: {', '.join(hits[:4])}")
    # 2) file names (weaker)
    names = " ".join(filenames or [])
    for c in cats:
        hits = _keyword_hits(names, c["keywords"])
        if hits:
            _add(scores, signals, c["id"], min(1.2, 0.6 * len(hits)), f"file-name keywords: {', '.join(hits[:3])}")

    # 3) image features
    s = analysis.get("summary", {})
    n = max(1, s.get("count", 0))
    classes = s.get("aspect_classes", {})
    share = lambda name: classes.get(name, 0) / n  # noqa: E731
    chrome = s.get("chrome_band_share", 0)
    bright = s.get("mean_brightness", 0.5)
    edge = s.get("mean_edge_density", 0.05)

    if share("tall-mobile") >= 0.5:
        _add(scores, signals, "mobile-app", 0.8 * (0.6 + 0.4 * share("tall-mobile")), "phone-shaped (tall) screens")
        _add(scores, signals, "social-media", 0.15, "tall frames can be stories")
    if share("ultra-tall") >= 0.5:
        _add(scores, signals, "website", 0.35, "very tall full-page capture")
        _add(scores, signals, "mobile-app", 0.2, "very tall frames")
    if share("landscape-screen") >= 0.5:
        _add(scores, signals, "website", 0.5, "16:9-16:10 screen-shaped frames")
        _add(scores, signals, "dashboard", 0.3, "wide screen frames")
        _add(scores, signals, "presentation", 0.2, "slide-shaped frames")
    if share("square-ish") >= 0.5:
        _add(scores, signals, "social-media", 0.55, "square / 4:5 frames")
        _add(scores, signals, "branding", 0.25, "square artboards (logo / identity)")
    if share("portrait-print") >= 0.5:
        _add(scores, signals, "print", 0.6, "A-series / letter portrait proportions")
        _add(scores, signals, "editorial", 0.2, "portrait page proportions")
        _add(scores, signals, "advertising", 0.15, "portrait poster-like frames")
    if share("ultra-wide") >= 0.5:
        _add(scores, signals, "advertising", 0.45, "ultra-wide banner/billboard proportions")
        _add(scores, signals, "website", 0.2, "wide hero/banner capture")

    if chrome >= 0.5:
        for cid, wgt in (("website", 0.35), ("dashboard", 0.3), ("mobile-app", 0.3)):
            _add(scores, signals, cid, wgt, "uniform top bar (UI chrome) detected")
    if bright < 0.28 and share("landscape-screen") >= 0.5:
        _add(scores, signals, "dashboard", 0.25, "dark wide screens (common for dashboards)")
    if edge > 0.12 and share("landscape-screen") >= 0.5:
        _add(scores, signals, "dashboard", 0.2, "high detail density on wide screens")
    if s.get("count", 0) == 1 and s.get("mean_edge_density", 1) < 0.03 and share("square-ish") >= 1:
        _add(scores, signals, "branding", 0.3, "single low-detail square (looks like a logo/mark)")

    total = sum(scores.values())
    ranked = sorted(((v / total, k) for k, v in scores.items()), reverse=True)
    top_conf, top_id = ranked[0]
    second_conf = ranked[1][0]
    margin = top_conf - second_conf
    alternatives = [{"category": k, "confidence": round(v, 3)} for v, k in ranked[1:4]]

    # tie-break: UI categories that share a template pair (website vs ecommerce) never count as ambiguity
    same_template = get_category(top_id)["template"] == get_category(ranked[1][1])["template"]
    ambiguous = margin < cfg["min_margin"] and not same_template
    needs = top_conf < cfg["min_confidence"] or ambiguous

    reason = ""
    if needs:
        reason = ("low confidence" if top_conf < cfg["min_confidence"] else "two categories are nearly tied")
    return _result(get_category(top_id), top_conf, margin, needs, alternatives, signals, "heuristic-v1", cfg, reason,
                   hint=hint)


def _subcategory(cat: dict, hint: str, names: str = "") -> str | None:
    text = f"{hint} {names}"
    for sub, kws in cat.get("subcategories", {}).items():
        if _keyword_hits(text, kws):
            return sub
    return None


def _result(cat, conf, margin, needs, alts, signals, method, cfg, reason, hint="") -> dict:
    labels = ", ".join(f"{c['label']} ({c['id']})" for c in load_categories())
    question = None
    if needs:
        question = (f"I couldn't identify the design type with enough certainty ({reason}; best guess: "
                    f"{cat['label']}, heuristic score {conf:.2f}). What type of project is this? Options: {labels}.")
    return {
        "category": cat["id"], "label": cat["label"], "family": cat["family"], "template": cat["template"],
        "subcategory": _subcategory(cat, hint), "confidence": round(conf, 3), "margin": round(margin, 3),
        "needs_clarification": needs, "question": question, "alternatives": alts,
        "signals": signals, "method": method,
        "threshold": cfg["min_confidence"],
        "note": "confidence is a heuristic decision score, not a calibrated probability",
    }


def main(argv: list[str] | None = None) -> int:
    from .analyze_design import analyze_set
    ap = argparse.ArgumentParser(description="Classify a design project (heuristic).")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--hint", default="", help="free text: what the user said / what Claude saw")
    ap.add_argument("--category", default=None, help="user-confirmed category id (skips heuristics)")
    args = ap.parse_args(argv)
    try:
        analysis = analyze_set(args.images)
        res = classify(analysis, args.hint, [Path(p).name for p in args.images], override=args.category)
    except InvalidInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 2 if res["needs_clarification"] else 0


if __name__ == "__main__":
    sys.exit(main())
