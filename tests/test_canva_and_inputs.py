from .helpers import *  # noqa: F401,F403
import json
from integrations import CANVA_QUESTION, get_adapter, handoff
from integrations.canva.adapter import CanvaAdapter
from scripts.common import InvalidInputError, NeedsClarification
from scripts.main import run_build
from scripts.prepare_content import validate_brief

EX = ROOT / "examples"


class CanvaFallback(TmpCase):
    def test_unavailable_by_default_with_manual_fallback(self):
        ad = get_adapter("canva")
        self.assertFalse(ad.is_available())
        r = ad.import_pdf(self.tmp / "x.pdf")
        self.assertFalse(r.ok); self.assertIn("Manual import", r.message); self.assertIn("flat images", r.message)

    def test_handoff_question_text(self):
        h = handoff("canva")
        self.assertEqual(h["question"], CANVA_QUESTION); self.assertFalse(h["available"]); self.assertTrue(h["if_unavailable"])

    def test_fake_connector_proves_contract_only(self):
        class Fake:
            def import_file(self, p): return {"id": "design-1", "path": p}
        pdf = self.tmp / "a.pdf"; pdf.write_bytes(b"%PDF-1.4")
        r = CanvaAdapter(Fake()).import_pdf(pdf)
        self.assertTrue(r.ok)

    def test_connector_failure_degrades_gracefully(self):
        class Boom:
            def import_file(self, p): raise RuntimeError("401")
        pdf = self.tmp / "a.pdf"; pdf.write_bytes(b"x")
        r = CanvaAdapter(Boom()).import_pdf(pdf)
        self.assertFalse(r.ok); self.assertIn("Manual import", r.message)

    def test_unknown_adapter(self):
        with self.assertRaises(KeyError):
            get_adapter("figma")

    def test_build_result_offers_canva_question(self):
        brief = json.load(open(EX / "branding-project" / "brief.json"))
        r = run_build(brief, [str(EX / "branding-project" / "designs")], self.tmp / "o")
        self.assertEqual(r["canva"]["question"], CANVA_QUESTION)


class ClarificationFlow(TmpCase):
    def test_ambiguous_upload_asks_instead_of_guessing(self):
        img = make_image(self.tmp / "in" / "untitled.png", (1000, 1000), blocks=0)
        with self.assertRaises(NeedsClarification) as cm:
            run_build({"name": "Mystery"}, [str(img)], self.tmp / "out")
        self.assertIn("What type of project", cm.exception.question)
        self.assertFalse(any((self.tmp / "out").glob("*")))           # temp folder cleaned up

    def test_user_answer_unblocks(self):
        img = make_image(self.tmp / "in" / "untitled.png", (1000, 1000), blocks=0)
        r = run_build({"name": "Mystery", "description": "Something."}, [str(img)], self.tmp / "out", category="graphic-design")
        self.assertTrue(r["validation"]["passed"], r["validation"])
        self.assertEqual(r["category"], "graphic-design")

    def test_existing_project_folder_never_overwritten(self):
        brief = json.load(open(EX / "social-media-project" / "brief.json")); ins = [str(EX / "social-media-project" / "designs")]
        a = run_build(brief, ins, self.tmp / "out"); b = run_build(brief, ins, self.tmp / "out")
        self.assertNotEqual(a["project_dir"], b["project_dir"]); self.assertTrue(Path(a["pdf"]).exists())


class BriefValidation(unittest.TestCase):
    def test_invalid_values(self):
        for bad in ({"depth": "epic"}, {"language": "fr"}, {"quality": "ultra"}, {"client_type": "maybe"},
                    {"prototype_url": "ftp://x"}, {"category": "hologram"}, {"images": [{"path": "a.png", "role": "wizard"}]},
                    {"images": "a.png"}, {"personas": [5]}, {"description": 5}):
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                validate_brief(bad)

    def test_non_dict_and_bad_json(self):
        import tempfile
        with self.assertRaises(InvalidInputError):
            validate_brief([])
        from scripts.common import load_json
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write("{oops")
        with self.assertRaises(InvalidInputError):
            load_json(f.name)

    def test_defaults_applied(self):
        b = validate_brief({"name": "x"})
        self.assertEqual((b["depth"], b["language"], b["quality"]), ("standard", "en", "standard"))

    def test_no_files_is_invalid(self):
        with self.assertRaises(InvalidInputError):
            run_build({"name": "x"}, [], "/tmp/caseflow-test-none")

    def test_missing_name_is_flagged_not_invented(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            img = make_image(Path(t) / "in" / "logo.png", (800, 800))
            r = run_build({"hint": "logo brand"}, [str(img)], Path(t) / "out")
            self.assertTrue(any("No project name" in w for w in r["warnings"]))
