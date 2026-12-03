from .helpers import *  # noqa: F401,F403  (sets sys.path)
from scripts.classify_design import classify
from scripts.analyze_design import analyze_set
from scripts.common import InvalidInputError


class RealImageClassification(TmpCase):
    """Heuristic classifier on REAL synthetic images (measures features). Not a proof of AI accuracy."""

    def _cls(self, kind, hint=""):
        files = make_set(self.tmp, kind)
        return classify(analyze_set([str(f) for f in files]), hint, [f.name for f in files])

    def test_mobile_screens(self):
        r = self._cls("mobile")
        self.assertEqual(r["category"], "mobile-app")
        self.assertFalse(r["needs_clarification"])

    def test_website_screens(self):
        self.assertEqual(self._cls("web")["category"], "website")

    def test_social_posts(self):
        self.assertEqual(self._cls("social")["category"], "social-media")

    def test_print_proportions(self):
        self.assertEqual(self._cls("print")["category"], "print")

    def test_filename_keywords_help(self):
        files = [make_image(self.tmp / "dashboard-overview.png", (1600, 1000))]
        r = classify(analyze_set([str(files[0])]), "", [files[0].name])
        self.assertEqual(r["category"], "dashboard")


class SimulatedClassification(unittest.TestCase):
    """[SIMULATED] deterministic fixtures standing in for model output; they test DECISION LOGIC only."""

    def test_hint_beats_weak_image_signals(self):
        r = classify(fake_analysis({"square-ish": 2}), "poster for a film festival")
        self.assertEqual(r["category"], "print")

    def test_no_signal_asks_user(self):
        r = classify(fake_analysis({}, count=1), "")
        self.assertTrue(r["needs_clarification"])
        self.assertIn("What type of project", r["question"])
        self.assertLess(r["confidence"], 0.20)

    def test_near_tie_asks_user(self):
        r = classify(fake_analysis({}, count=1), "poster website")
        self.assertTrue(r["needs_clarification"])

    def test_same_template_pair_is_not_ambiguous(self):
        r = classify(fake_analysis({}, count=1), "ecommerce website shop")
        self.assertFalse(r["needs_clarification"])
        self.assertEqual(r["template"], "website")

    def test_user_override(self):
        r = classify(fake_analysis({}, count=1), "", override="packaging")
        self.assertEqual((r["category"], r["confidence"], r["method"]), ("packaging", 1.0, "user-override"))

    def test_unknown_override_raises(self):
        with self.assertRaises(InvalidInputError):
            classify(fake_analysis({}, count=1), "", override="hologram")

    def test_confidence_is_labelled_heuristic(self):
        r = classify(fake_analysis({"tall-mobile": 3}, chrome_band_share=1.0), "")
        self.assertIn("not a calibrated probability", r["note"])
        self.assertEqual(r["threshold"], 0.2)

    def test_arabic_keywords(self):
        r = classify(fake_analysis({}, count=1), "تصميم لوجو وهوية بصرية")
        self.assertEqual(r["category"], "branding")


class ReferenceRegistry(unittest.TestCase):
    def test_plan_is_plan_only(self):
        from scripts.reference_manager import plan
        p = plan("mobile-app")
        self.assertIn("PLAN ONLY", p["status"])
        self.assertTrue(any(s["id"] == "mobbin" for s in p["sources"]))

    def test_record_requires_notes_and_is_logged(self):
        from scripts.reference_manager import record
        import tempfile, json
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(InvalidInputError):
                record(f"{t}/log.json", "behance", "https://www.behance.net/", "  ", "web_fetch")
            e = record(f"{t}/log.json", "behance", "https://www.behance.net/", "cover uses large type", "web_fetch")
            self.assertEqual(json.load(open(f"{t}/log.json"))["entries"][0]["source"], "behance")
            self.assertIn("inspiration only", e["usage"])

    def test_probe_never_raises_offline(self):
        from scripts.reference_manager import probe
        r = probe("http://127.0.0.1:9/", timeout=1)
        self.assertFalse(r["reachable"])
