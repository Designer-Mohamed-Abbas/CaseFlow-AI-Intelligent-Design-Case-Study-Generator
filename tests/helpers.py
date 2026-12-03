"""Shared fixtures. All images are synthetic and generated on the fly (no binary fixtures stored)."""
from __future__ import annotations

import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from examples.make_samples import mockup_library
from scripts.analyze_design import analyze_set
from scripts.classify_design import classify
from scripts.extract_assets import extract_assets
from scripts.prepare_content import build_project_data, validate_brief


class TmpCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


def make_image(path: Path, size, color=(200, 80, 60), chrome=False, blocks=3, mode="RGB") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new(mode, size, color + ((255,) if mode == "RGBA" else ()))
    d = ImageDraw.Draw(im)
    w, h = size
    if chrome:
        d.rectangle((0, 0, w, int(h * 0.08)), fill=(20, 24, 44))
    for k in range(blocks):
        d.rectangle((w * 0.1, h * (0.2 + 0.2 * k), w * 0.9, h * (0.3 + 0.2 * k)), fill=(255 - 40 * k, 255 - 20 * k, 255))
    im.save(path)
    return path


def make_set(directory: Path, kind: str, n: int = 3) -> list[Path]:
    spec = {"mobile": ((585, 1266), True), "web": ((960, 600), True), "social": ((540, 675), False),
            "print": ((600, 849), False), "wide": ((1600, 500), False), "square": ((800, 800), False)}[kind]
    return [make_image(directory / f"{kind}-{i + 1}.png", spec[0], color=(30 + 40 * i, 90, 160 - 30 * i), chrome=spec[1]) for i in range(n)]


def fake_analysis(classes: dict | None = None, count: int | None = None, **summary) -> dict:
    """[SIMULATED] hand-written analysis dict for deterministic classification tests (no real images)."""
    classes = classes or {}
    n = count if count is not None else sum(classes.values())
    s = {"count": n, "aspect_classes": classes, "mean_brightness": 0.6, "mean_saturation": 0.3,
         "mean_edge_density": 0.05, "chrome_band_share": 0.0}
    s.update(summary)
    return {"images": [], "groups": [], "project_palette": [], "summary": s}


def make_project(tmp: Path, kind: str, category: str, brief: dict | None = None, n: int = 3) -> dict:
    """Real extraction + analysis, category forced (so layout tests don't depend on the heuristic)."""
    files = make_set(tmp / "in", kind, n)
    ex = extract_assets([str(f) for f in files], tmp / "assets")
    an = analyze_set([a["path"] for a in ex["assets"]])
    cls = classify(an, override=category)
    b = validate_brief({"name": "Test Project", "description": "A test project.", **(brief or {})})
    return build_project_data(b, an, cls, ex["assets"], ex["warnings"])


def make_mockups(tmp: Path) -> Path:
    d = tmp / "mockups"
    mockup_library(d)
    return d
