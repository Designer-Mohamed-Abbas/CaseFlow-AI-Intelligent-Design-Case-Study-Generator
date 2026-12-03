"""Shared helpers for CaseFlow AI: paths, logging, errors, settings, small utils."""
from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = SKILL_ROOT / "config"
TEMPLATES_DIR = SKILL_ROOT / "templates"
ASSETS_DIR = SKILL_ROOT / "assets"

SUPPORTED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
FLATTENED_ONLY_EXT = {".psd"}  # only the flattened composite is read; layers/smart objects are NOT processed
PDF_EXT = {".pdf"}


class CaseFlowError(Exception):
    """Base class for all expected CaseFlow errors."""


class InvalidInputError(CaseFlowError):
    """User input (brief, options, paths) is invalid."""


class UnsupportedFormatError(CaseFlowError):
    """A file format is not supported."""


class MissingAssetError(CaseFlowError):
    """A referenced file does not exist or cannot be read."""


class LayoutError(CaseFlowError):
    """The layout engine could not build a valid layout."""


def get_logger(name: str = "caseflow") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def load_json(path: Path | str) -> Any:
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise MissingAssetError(f"File not found: {p}") from exc
    except json.JSONDecodeError as exc:
        raise InvalidInputError(f"Invalid JSON in {p}: {exc}") from exc


def save_json(path: Path | str, data: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def load_settings(overrides: dict | None = None) -> dict:
    settings = load_json(CONFIG_DIR / "settings.json")
    if overrides:
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(settings.get(key), dict):
                settings[key].update(value)
            else:
                settings[key] = value
    return settings


def load_categories() -> list[dict]:
    return load_json(CONFIG_DIR / "categories.json")["categories"]


def get_category(category_id: str) -> dict:
    for cat in load_categories():
        if cat["id"] == category_id:
            return cat
    raise InvalidInputError(
        f"Unknown category '{category_id}'. Known: {', '.join(c['id'] for c in load_categories())}")


def slugify(text: str, fallback: str = "project") -> str:
    """Filesystem-safe slug that keeps Unicode letters (e.g. Arabic)."""
    slug = re.sub(r"[^\w\-]+", "-", (text or "").strip().lower(), flags=re.UNICODE).strip("-_")
    return slug[:60] or fallback


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*[max(0, min(255, int(c))) for c in rgb[:3]])


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if len(v) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", v):
        raise InvalidInputError(f"Invalid hex colour: {value!r}")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    def lin(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def natural_key(path: Path | str) -> list:
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(path))]


def has_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]", text or ""))


class NeedsClarification(CaseFlowError):
    """Raised when the design category cannot be determined confidently; carries the question for the user."""

    def __init__(self, question: str, payload: dict | None = None):
        super().__init__(question)
        self.question = question
        self.payload = payload or {}
