from .helpers import *  # noqa: F401,F403
import json
from PIL import Image
from scripts.common import InvalidInputError
from scripts.export_images import export_pages, quality_params
from scripts.generate_layout import build_plan


class Export(TmpCase):
    def plan(self):
        return build_plan(make_project(self.tmp, "square", "branding", {"audience": "A."}))

    def test_jpg_and_png_exports_match(self):
        r = export_pages(self.plan(), self.tmp / "o", "standard")
        for m in r["pages"]:
            jpg, png = Path(m["files"]["jpg"]), Path(m["files"]["png"])
            self.assertTrue(jpg.exists() and png.exists())
            self.assertEqual(Image.open(jpg).size, Image.open(png).size)
            self.assertEqual(Image.open(jpg).width, 1400)                         # Behance reference width
        self.assertEqual(sorted(p.name for p in (self.tmp / "o" / "pages").glob("*.jpg"))[0], "page-01.jpg")

    def test_high_quality_is_2x(self):
        r = export_pages(self.plan(), self.tmp / "o", "high")
        self.assertEqual(Image.open(r["pages"][0]["files"]["jpg"]).width, 2800)
        self.assertEqual(r["scale"], 2)

    def test_draft_smaller_than_standard(self):
        plan = self.plan()
        a = export_pages(plan, self.tmp / "d", "draft", formats=("jpg",))
        b = export_pages(plan, self.tmp / "s", "standard", formats=("jpg",))
        size = lambda r: sum(Path(m["files"]["jpg"]).stat().st_size for m in r["pages"])  # noqa: E731
        self.assertLess(size(a), size(b))

    def test_layout_identical_across_qualities(self):
        plan = self.plan()
        a = export_pages(plan, self.tmp / "d", "draft", formats=("jpg",))
        b = export_pages(plan, self.tmp / "h", "high", formats=("jpg",))
        self.assertEqual([m["height"] for m in a["pages"]], [m["height"] for m in b["pages"]])

    def test_formats_subset(self):
        export_pages(self.plan(), self.tmp / "o", "draft", formats=("jpg",))
        self.assertFalse((self.tmp / "o" / "png").exists())

    def test_unknown_quality(self):
        with self.assertRaises(InvalidInputError):
            quality_params("ultra")

    def test_text_not_clipped_horizontally(self):
        r = export_pages(self.plan(), self.tmp / "o", "draft", formats=("jpg",))
        for m in r["pages"]:
            for b in m["boxes"]:
                if b["kind"] == "text":
                    self.assertGreaterEqual(b["x"], 95); self.assertLessEqual(b["x"] + b["w"], 1305)
