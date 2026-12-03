"""Brief validation + project-data assembly.

Golden rule: the case study text comes ONLY from what the user supplied. Anything measurable
(palette, image sizes) is computed. Nothing else is invented: no research, personas, metrics,
test results or business outcomes. Missing information => question or omitted section.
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

from .common import InvalidInputError, get_category, get_logger, load_json, load_settings

log = get_logger("caseflow.content")

TEXT_FIELDS = ["description", "background", "objectives", "audience", "creative_direction", "concept", "typography",
               "problem", "goals", "users", "research_insights", "journey", "architecture", "interaction",
               "usability_testing", "results", "conclusion", "credits", "design_system_notes"]
SCALAR_FIELDS = ["name", "tagline", "role", "timeline", "client", "year", "prototype_url", "client_type",
                 "language", "depth", "style", "quality", "category", "hint"]
LIST_FIELDS = ["tools", "highlights", "deliverables", "recommendations", "mockup_dirs"]
VALID_ROLES = {"hero", "logo", "artwork", "application", "screen", "wireframe", "flow", "detail"}
FILENAME_ROLE_TOKENS = {"logo": "logo", "wireframe": "wireframe", "wire": "wireframe", "flow": "flow", "userflow": "flow",
                        "application": "application", "applications": "application", "detail": "detail",
                        "hero": "hero", "cover": "hero", "screen": "screen"}

QUESTIONS = {
    "name": "What is the project name?",
    "description": "What is the project about (1-3 sentences)?",
    "audience": "Who is the target audience?",
    "objectives": "What was the main objective of the project?",
    "client_type": "Is this a real client project or a concept project?",
    "problem": "What problem does the product solve?",
    "goals": "What were the main goals of the project?",
    "highlights": "Are there specific design decisions you want highlighted?",
}
ESSENTIAL = ["name", "description"]
OPTIONAL_BY_FAMILY = {"graphic": ["audience", "objectives", "client_type", "highlights"],
                      "uiux": ["problem", "audience", "goals", "client_type", "highlights"]}


def _clean_text(v):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        return v or None
    if isinstance(v, (list, tuple)):
        items = [str(i).strip() for i in v if str(i).strip()]
        return items or None
    raise InvalidInputError(f"Text fields must be a string or a list of strings, got {type(v).__name__}")


def validate_brief(brief: dict, settings: dict | None = None) -> dict:
    """Return a normalised copy of the brief; raise InvalidInputError on bad values."""
    settings = settings or load_settings()
    if not isinstance(brief, dict):
        raise InvalidInputError("The brief must be a JSON object.")
    out: dict = {}
    for k in TEXT_FIELDS:
        v = _clean_text(brief.get(k))
        if v:
            out[k] = v
    for k in SCALAR_FIELDS:
        v = brief.get(k)
        if v is not None and str(v).strip():
            out[k] = str(v).strip() if k != "year" else str(v).strip()
    for k in LIST_FIELDS:
        v = brief.get(k)
        if v:
            out[k] = [str(i).strip() for i in (v if isinstance(v, (list, tuple)) else [v]) if str(i).strip()]
    if brief.get("personas"):
        personas = []
        for p in brief["personas"]:
            if isinstance(p, str):
                personas.append({"name": p.split(":")[0].strip(), "description": p.split(":", 1)[-1].strip()})
            elif isinstance(p, dict) and (p.get("name") or p.get("description")):
                personas.append({"name": str(p.get("name", "")).strip(), "description": str(p.get("description", "")).strip()})
            else:
                raise InvalidInputError("Each persona must be a string or an object with name/description.")
        if personas:
            out["personas"] = personas
    out["include_recommendations"] = bool(brief.get("include_recommendations", False))
    imgs = brief.get("images")
    if imgs is not None:
        if not isinstance(imgs, list):
            raise InvalidInputError("'images' must be a list of {path|file, role?, caption?}.")
        norm = []
        for i in imgs:
            if isinstance(i, str):
                i = {"path": i}
            if not isinstance(i, dict) or not (i.get("path") or i.get("file")):
                raise InvalidInputError("Each image entry needs a 'path' (or 'file').")
            role = i.get("role")
            if role and role not in VALID_ROLES:
                raise InvalidInputError(f"Unknown image role '{role}'. Valid: {', '.join(sorted(VALID_ROLES))}")
            norm.append({"path": str(i.get("path") or i.get("file")), "role": role, "caption": (i.get("caption") or "").strip() or None})
        out["images"] = norm

    out.setdefault("language", "en")
    out.setdefault("depth", settings["default_depth"])
    out.setdefault("quality", settings["default_quality"])
    if out["language"] not in ("en", "ar"):
        raise InvalidInputError("language must be 'en' or 'ar'.")
    if out["depth"] not in settings["depths"]:
        raise InvalidInputError(f"depth must be one of {settings['depths']}.")
    if out["quality"] not in settings["quality_presets"]:
        raise InvalidInputError(f"quality must be one of {list(settings['quality_presets'])}.")
    if out.get("client_type") and out["client_type"] not in ("real", "concept"):
        raise InvalidInputError("client_type must be 'real' or 'concept'.")
    if out.get("category"):
        get_category(out["category"])  # raises on unknown
    if out.get("prototype_url") and not re.match(r"^https?://", out["prototype_url"]):
        raise InvalidInputError("prototype_url must start with http:// or https://")
    return out


def load_brief(path: Path | str) -> dict:
    return load_json(path)


def missing_info(brief: dict, family: str) -> dict:
    essential = [k for k in ESSENTIAL if not brief.get(k)]
    optional = [k for k in OPTIONAL_BY_FAMILY[family] if not brief.get(k)]
    return {"essential": essential, "optional": optional,
            "questions": {k: QUESTIONS[k] for k in essential + optional}}


def assign_roles(assets: list[dict], analyses: list[dict], brief_images: list[dict] | None, family: str) -> list[dict]:
    """Build the ordered image list with roles. Explicit brief roles win; then file-name tokens; then family default."""
    by_key = {}
    for bi in brief_images or []:
        p = Path(bi["path"])
        by_key[p.name.lower()] = bi
        by_key[p.stem.lower()] = bi
    default_role = "screen" if family == "uiux" else "artwork"
    out = []
    for a, an in zip(assets, analyses):
        src = Path(a["source"])
        bi = by_key.get(src.name.lower()) or by_key.get(src.stem.lower()) or {}
        role = bi.get("role")
        if not role:
            toks = set(re.split(r"[^a-z]+", src.stem.lower()))
            for t, r in FILENAME_ROLE_TOKENS.items():
                if t in toks:
                    role = r
                    break
        role = role or default_role
        out.append({"id": a["id"], "path": a["path"], "role": role, "caption": bi.get("caption"),
                    "name": a.get("name") or src.stem, "width": an["width"], "height": an["height"],
                    "aspect": an["aspect"], "source": a["source"]})
    if out and not any(i["role"] == "hero" for i in out):
        out[0]["hero"] = True  # cover uses the first file unless a hero was tagged
    return out


def build_project_data(brief: dict, analysis: dict, classification: dict, assets: list[dict],
                       warnings: list[str] | None = None) -> dict:
    cat = get_category(classification["category"])
    images = assign_roles(assets, analysis["images"], brief.get("images"), cat["family"])
    if cat["family"] == "uiux" and brief.get("audience") and not brief.get("users"):
        brief = {**brief, "users": brief["audience"]}  # UI/UX template calls the audience "Target Users"
    provided = {k: True for k in list(TEXT_FIELDS) + SCALAR_FIELDS + LIST_FIELDS + ["personas"] if brief.get(k)}
    name = brief.get("name") or "Untitled Project"
    warns = list(warnings or [])
    if not brief.get("name"):
        warns.append("No project name supplied - using 'Untitled Project'. Ask the user for the name.")
    if cat["family"] == "uiux":
        for f, label in (("research_insights", "research"), ("usability_testing", "usability testing"),
                         ("personas", "personas"), ("results", "results")):
            if not brief.get(f):
                warns.append(f"No {label} supplied - that section is omitted (never invented).")
    return {
        "name": name, "brief": brief, "language": brief["language"], "depth": brief["depth"],
        "quality": brief["quality"], "style_request": brief.get("style"),
        "category": classification["category"], "category_label": classification["label"],
        "family": cat["family"], "template": cat["template"], "subcategory": classification.get("subcategory"),
        "classification": classification, "images": images,
        "project_palette": analysis["project_palette"],
        "analysis_summary": analysis["summary"],
        "provided": provided, "missing": missing_info(brief, cat["family"]), "warnings": warns,
    }


def as_blocks(value) -> tuple[str, list[str]]:
    """Normalise a text field into ('paragraphs'|'bullets', items)."""
    if isinstance(value, list):
        return "bullets", [str(v) for v in value]
    paras = [p.strip() for p in re.split(r"\n\s*\n", str(value)) if p.strip()]
    return "paragraphs", paras


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate a brief and report missing information.")
    ap.add_argument("brief")
    ap.add_argument("--family", default="graphic", choices=["graphic", "uiux"])
    a = ap.parse_args(argv)
    try:
        b = validate_brief(load_brief(a.brief))
        print(json.dumps({"brief": b, "missing": missing_info(b, a.family)}, ensure_ascii=False, indent=2))
    except InvalidInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
