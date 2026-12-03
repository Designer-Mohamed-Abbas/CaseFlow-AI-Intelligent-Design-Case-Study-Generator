from .helpers import *  # noqa: F401,F403
import json
import shutil
from scripts.common import MissingAssetError
from scripts.main import run_build, run_rebuild
from scripts.validate_output import validate_project

EX = ROOT / "examples"


class Validation(TmpCase):
    def build(self):
        brief = json.load(open(EX / "website-project" / "brief.json"))
        return run_build(brief, [str(EX / "website-project" / "designs")], self.tmp / "out")

    def test_good_project_passes_with_all_checks(self):
        r = self.build()
        v = validate_project(r["project_dir"])
        self.assertTrue(v["passed"], v["errors"])
        names = {c["name"] for c in v["checks"]}
        for n in ("PDF readable", "PDF page count", "PDF embedded images", "PDF render: no blank pages", "layout geometry (overlap/clipping)", "image references"):
            self.assertIn(n, names)

    def test_missing_pdf_fails(self):
        d = Path(self.build()["project_dir"]); (d / "case-study.pdf").unlink()
        self.assertFalse(validate_project(d)["passed"])

    def test_truncated_pdf_fails(self):
        d = Path(self.build()["project_dir"]); data = (d / "case-study.pdf").read_bytes()
        (d / "case-study.pdf").write_bytes(data[: len(data) // 3])
        self.assertFalse(validate_project(d)["passed"])

    def test_missing_page_image_fails(self):
        d = Path(self.build()["project_dir"]); next((d / "pages").glob("page-02.jpg")).unlink()
        v = validate_project(d)
        self.assertFalse(v["passed"]); self.assertTrue(any("page count" in e or "readable" in e for e in v["errors"]))

    def test_injected_overlap_is_detected(self):
        d = Path(self.build()["project_dir"]); rr = json.load(open(d / "render-report.json"))
        t = next(b for b in rr["pages"][1]["boxes"] if b["kind"] == "text")
        rr["pages"][1]["boxes"].append({**t, "x": t["x"] + 5, "y": t["y"] + 3})
        json.dump(rr, open(d / "render-report.json", "w"))
        v = validate_project(d)
        self.assertFalse(v["passed"]); self.assertTrue(any("overlap" in e for e in v["errors"]))

    def test_out_of_bounds_detected(self):
        d = Path(self.build()["project_dir"]); rr = json.load(open(d / "render-report.json"))
        rr["pages"][0]["boxes"].append({"kind": "image", "x": 1300, "y": 10, "w": 400, "h": 50})
        json.dump(rr, open(d / "render-report.json", "w"))
        self.assertFalse(validate_project(d)["passed"])

    def test_broken_image_reference_detected(self):
        d = Path(self.build()["project_dir"]); next((d / "assets").glob("*")).unlink()
        v = validate_project(d)
        self.assertFalse(v["passed"]); self.assertTrue(any("image references" in e for e in v["errors"]))

    def test_blank_pdf_page_detected(self):
        from PIL import Image
        d = Path(self.build()["project_dir"]); rr = json.load(open(d / "render-report.json"))
        p = Path(rr["pages"][1]["files"]["jpg"]); w, h = Image.open(p).size
        Image.new("RGB", (w, h), (255, 255, 255)).save(p)           # page image no longer matches the PDF
        v = validate_project(d)
        self.assertFalse(v["passed"]); self.assertTrue(any("matches" in e or "blank" in e for e in v["errors"]))

    def test_missing_project_dir(self):
        with self.assertRaises(MissingAssetError):
            validate_project(self.tmp / "nothing")

    def test_rebuild_applies_small_changes_without_restart(self):
        d = Path(self.build()["project_dir"])
        before = len(list((d / "pages").glob("*.jpg")))
        r = run_rebuild(d, style="creative-editorial", quality="draft", overrides={"tagline": "A calmer way to browse."})
        self.assertEqual(r["style"], "creative-editorial"); self.assertTrue(r["validation"]["passed"], r["validation"])
        self.assertEqual(len(list((d / "pages").glob("*.jpg"))), r["pages"])
        self.assertIn("A calmer way to browse.", json.dumps(json.load(open(d / "layout-plan.json")), ensure_ascii=False))
        self.assertTrue((d / "assets").exists())                      # inputs untouched
