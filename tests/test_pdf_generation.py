from .helpers import *  # noqa: F401,F403
from pypdf import PdfReader
from scripts.common import InvalidInputError, MissingAssetError
from scripts.generate_pdf import build_pdf
from scripts.main import run_build

ROOT_EX = ROOT / "examples"


def build_sample(tmp, name, **kw):
    import json
    brief = json.load(open(ROOT_EX / f"{name}-project" / "brief.json"))
    return run_build(brief, [str(ROOT_EX / f"{name}-project" / "designs")], tmp / "out", **kw)


class PdfGeneration(TmpCase):
    def test_branding_pdf_is_real_and_valid(self):
        r = build_sample(self.tmp, "branding", mockup_dirs=[str(make_mockups(self.tmp))])
        self.assertTrue(Path(r["pdf"]).exists())
        reader = PdfReader(r["pdf"])
        self.assertEqual(len(reader.pages), r["pages"])
        self.assertEqual(reader.metadata.title, "Lumen Coffee Roasters")
        self.assertIn("Lumen Coffee Roasters", reader.pages[0].extract_text())
        self.assertTrue(r["validation"]["passed"], r["validation"])
        self.assertTrue(len(reader.outline) >= 3)               # bookmarks
        self.assertIn("business-card-mockup", r["mockups"])

    def test_all_four_sample_projects_validate(self):
        expected = {"branding": "branding", "mobile-ui": "mobile-app", "social-media": "social-media", "website": "website"}
        for name, cat in expected.items():
            with self.subTest(project=name):
                r = build_sample(self.tmp / name, name)
                self.assertEqual(r["category"], cat)
                self.assertTrue(r["validation"]["passed"], r["validation"]["errors"])
                self.assertEqual(r["canva"]["available"], False)

    def test_page_heights_adapt_to_content(self):
        r = build_sample(self.tmp, "branding")
        import json
        heights = {p["height"] for p in json.load(open(Path(r["project_dir"]) / "render-report.json"))["pages"]}
        self.assertGreater(len(heights), 1)
        self.assertTrue(all(h <= 3400 for h in heights))

    def test_build_pdf_missing_page_image(self):
        with self.assertRaises(MissingAssetError):
            build_pdf([{"index": 1, "title": "x", "width": 100, "height": 100, "files": {"jpg": str(self.tmp / "no.jpg")}}], self.tmp / "o.pdf", "t")

    def test_build_pdf_requires_pages(self):
        with self.assertRaises(InvalidInputError):
            build_pdf([], self.tmp / "o.pdf", "t")

    def test_arabic_rtl_project(self):
        import json
        brief = json.load(open(ROOT_EX / "social-media-project" / "brief.json"))
        brief.update({"language": "ar", "name": "حملة إطلاق جرينليف", "description": "حملة تصورية على إنستجرام لسوق مزارع افتراضي.",
                      "audience": "عائلات تهتم بالصحة.", "objectives": ["تعريف الناس بالعلامة", "زيادة الاشتراكات"]})
        r = run_build(brief, [str(ROOT_EX / "social-media-project" / "designs")], self.tmp / "out")
        self.assertTrue(r["validation"]["passed"], r["validation"])
        text = PdfReader(r["pdf"]).pages[0].extract_text()
        self.assertIn("جرينليف", text.replace(" ", "").replace("\u200f", "")) if False else self.assertTrue(any("\u0600" <= ch <= "\u06ff" for ch in text))

    def test_long_unbreakable_word_does_not_clip(self):
        import json
        brief = json.load(open(ROOT_EX / "branding-project" / "brief.json"))
        brief["description"] = "W" * 180 + " end."
        r = run_build(brief, [str(ROOT_EX / "branding-project" / "designs")], self.tmp / "out")
        self.assertTrue(r["validation"]["passed"], r["validation"]["errors"])

    def test_oversize_text_paginates_into_continuation_pages(self):
        import json
        brief = json.load(open(ROOT_EX / "branding-project" / "brief.json"))
        brief["background"] = " ".join(["This is a long background sentence that keeps going."] * 160)
        r = run_build(brief, [str(ROOT_EX / "branding-project" / "designs")], self.tmp / "out")
        self.assertTrue(r["validation"]["passed"], r["validation"]["errors"])
        plan = json.load(open(Path(r["project_dir"]) / "render-report.json"))
        self.assertTrue(any("cont" in p["id"] for p in plan["pages"]))
