from .helpers import *  # noqa: F401,F403
import numpy as np
from PIL import Image
from scripts.analyze_design import analyze_image, extract_palette
from scripts.common import InvalidInputError, MissingAssetError, UnsupportedFormatError
from scripts.extract_assets import extract_assets, load_image
from scripts.mockup_processor import (composite_into_mockup, contain, crop_to_aspect, detect_screen_rect,
                                      fit_size, prepare_for_pdf)


class Intake(TmpCase):
    def test_load_png_and_jpg(self):
        p = make_image(self.tmp / "a.png", (300, 200)); Image.open(p).convert("RGB").save(self.tmp / "b.jpg")
        self.assertEqual(load_image(p).size, (300, 200)); self.assertEqual(load_image(self.tmp / "b.jpg").mode, "RGB")

    def test_rgba_preserved(self):
        p = make_image(self.tmp / "t.png", (100, 100), mode="RGBA")
        self.assertEqual(load_image(p).mode, "RGBA")

    def test_multiple_images(self):
        files = make_set(self.tmp / "in", "web", 4)
        r = extract_assets([str(f) for f in files], self.tmp / "out")
        self.assertEqual([a["id"] for a in r["assets"]], ["asset-01", "asset-02", "asset-03", "asset-04"])
        self.assertTrue(all(Path(a["path"]).exists() for a in r["assets"]))

    def test_directory_input_and_originals_untouched(self):
        files = make_set(self.tmp / "in", "social", 3)
        before = [f.stat().st_mtime_ns for f in files]
        r = extract_assets([str(self.tmp / "in")], self.tmp / "out")
        self.assertEqual(len(r["assets"]), 3)
        self.assertEqual(before, [f.stat().st_mtime_ns for f in files])

    def test_pdf_input(self):
        pages = [Image.new("RGB", (400, 560), c) for c in ((250, 0, 0), (0, 250, 0))]
        pdf = self.tmp / "deck.pdf"
        pages[0].save(pdf, save_all=True, append_images=pages[1:])
        r = extract_assets([str(pdf)], self.tmp / "out")
        self.assertEqual([a["kind"] for a in r["assets"]], ["pdf-page", "pdf-page"])

    def test_unsupported_only_raises(self):
        f = self.tmp / "notes.docx"; f.write_text("x")
        with self.assertRaises(UnsupportedFormatError):
            extract_assets([str(f)], self.tmp / "out")

    def test_unsupported_mixed_is_skipped_with_warning(self):
        (self.tmp / "notes.docx").write_text("x")
        png = make_image(self.tmp / "a.png", (100, 100))
        r = extract_assets([str(self.tmp / "notes.docx"), str(png)], self.tmp / "out")
        self.assertEqual(len(r["assets"]), 1)
        self.assertTrue(any("unsupported" in s["reason"] for s in r["skipped"]))

    def test_missing_file(self):
        with self.assertRaises(MissingAssetError):
            extract_assets([str(self.tmp / "nope.png")], self.tmp / "out")

    def test_missing_mixed_with_good(self):
        png = make_image(self.tmp / "a.png", (100, 100))
        r = extract_assets([str(self.tmp / "nope.png"), str(png)], self.tmp / "out")
        self.assertEqual(len(r["assets"]), 1); self.assertEqual(r["skipped"][0]["reason"], "file not found")

    def test_corrupt_image_skipped(self):
        bad = self.tmp / "bad.png"; bad.write_bytes(b"not a png")
        good = make_image(self.tmp / "ok.png", (100, 100))
        r = extract_assets([str(bad), str(good)], self.tmp / "out")
        self.assertEqual(len(r["assets"]), 1)

    def test_empty_input_invalid(self):
        with self.assertRaises(InvalidInputError):
            extract_assets([], self.tmp / "out")

    def test_oversize_is_downscaled(self):
        big = make_image(self.tmp / "big.png", (5000, 1000))
        r = extract_assets([str(big)], self.tmp / "out", {"max_asset_dimension": 2000, "pdf_render_dpi": 72, "pdf_max_pages": 1})
        self.assertEqual(r["assets"][0]["width"], 2000)


class Geometry(unittest.TestCase):
    def test_contain_keeps_aspect_and_pads_transparent(self):
        im = Image.new("RGB", (400, 200), (255, 0, 0))
        out = contain(im, (300, 300))
        self.assertEqual(out.size, (300, 300))
        alpha = np.asarray(out.split()[-1])
        self.assertEqual(alpha[0, 0], 0)                    # padding transparent
        ys, xs = np.nonzero(alpha)
        self.assertAlmostEqual((xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1), 2.0, delta=0.05)

    def test_fit_size_respects_upscale_limit(self):
        self.assertEqual(fit_size((100, 100), (1000, 1000), 1.5), (150, 150))
        self.assertEqual(fit_size((400, 200), (200, 200)), (200, 100))

    def test_crop_to_aspect(self):
        for aspect in (1.0, 0.5, 2.0):
            c = crop_to_aspect(Image.new("RGB", (800, 600)), aspect)
            self.assertAlmostEqual(c.width / c.height, aspect, delta=0.01)

    def test_prepare_for_pdf_flattens_and_caps(self):
        out = prepare_for_pdf(Image.new("RGBA", (4000, 2000), (0, 0, 0, 0)), 1000)
        self.assertEqual(out.mode, "RGB"); self.assertEqual(max(out.size), 1000)
        self.assertEqual(out.getpixel((5, 5)), (255, 255, 255))


class Analysis(TmpCase):
    def test_palette_of_solid_colour(self):
        pal = extract_palette(Image.new("RGB", (100, 100), (255, 0, 0)))
        self.assertEqual(pal[0]["hex"], "#FF0000"); self.assertEqual(pal[0]["name"], "red")

    def test_analysis_fields(self):
        a = analyze_image(make_image(self.tmp / "m.png", (585, 1266), chrome=True))
        self.assertEqual(a["aspect_class"], "tall-mobile"); self.assertTrue(a["chrome_band"])
        self.assertIn("palette", a)

    def test_analysis_does_not_claim_fonts(self):
        from scripts.analyze_design import analyze_set
        r = analyze_set([str(make_image(self.tmp / "x.png", (200, 200)))])
        self.assertIn("exact fonts", r["not_determined"])
        self.assertNotIn("font", " ".join(r["images"][0].keys()))


class MockupCompositing(TmpCase):
    def test_screen_detection_and_composite(self):
        lib = make_mockups(self.tmp)
        mock = Image.open(lib / "iphone-phone-mockup.png")
        rect = detect_screen_rect(mock)
        self.assertIsNotNone(rect)
        self.assertAlmostEqual(rect[0], 60, delta=3); self.assertAlmostEqual(rect[2], 980, delta=8)
        design = Image.new("RGB", (400, 870), (10, 200, 120))
        out, info = composite_into_mockup(lib / "iphone-phone-mockup.png", design)
        x, y, w, h = info["screen_rect"]
        self.assertEqual(out.getpixel((x + w // 2, y + h // 2))[:3], (10, 200, 120))   # design visible in screen
        self.assertEqual(info["fit_policy"], "fill (minor crop)")

    def test_mismatched_aspect_is_contained_not_cropped(self):
        lib = make_mockups(self.tmp)
        _, info = composite_into_mockup(lib / "iphone-phone-mockup.png", Image.new("RGB", (1600, 900)))
        self.assertEqual(info["fit_policy"], "contain (no crop)")

    def test_no_screen_raises(self):
        p = self.tmp / "solid.png"; Image.new("RGBA", (500, 500), (1, 2, 3, 255)).save(p)
        with self.assertRaises(InvalidInputError):
            composite_into_mockup(p, Image.new("RGB", (100, 100)))
