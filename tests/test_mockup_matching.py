from .helpers import *  # noqa: F401,F403
import json
from PIL import Image
from scripts.mockup_manager import MockupLibrary, licence_summary, load_registry, online_sources


class Matching(TmpCase):
    def setUp(self):
        super().setUp()
        self.lib = MockupLibrary([make_mockups(self.tmp)])
        self.assets = self.lib.scan()

    def test_scan_counts_and_psd_flagged(self):
        usable = [a for a in self.assets if a["usable"]]
        self.assertEqual(len(usable), 3)
        psd = next(a for a in self.assets if a["path"].endswith(".psd"))
        self.assertFalse(psd["usable"]); self.assertIn("PNG", psd["reason"])

    def test_category_picks_right_device(self):
        top = lambda cat, asp=None: self.lib.match(cat, asp)[0]["asset"]["name"]  # noqa: E731
        self.assertEqual(top("mobile-app", 0.46), "iphone-phone-mockup")
        self.assertEqual(top("website", 1.5), "macbook-laptop-mockup")
        self.assertEqual(top("branding", 1.6), "business-card-mockup")

    def test_aspect_influences_ranking(self):
        near = self.lib.match("mobile-app", 0.46)[0]["score"]
        far = self.lib.match("mobile-app", 2.0)[0]["score"]
        self.assertGreater(near, far)

    def test_no_suitable_mockup_returns_empty(self):
        self.assertEqual(self.lib.match("packaging", 1.0), [])

    def test_psd_never_matched(self):
        names = [m["asset"]["name"] for c in ("branding", "print", "packaging") for m in self.lib.match(c, 1.0)]
        self.assertNotIn("tshirt-mockup", names)

    def test_licence_tracked_and_unverified_warns(self):
        d = self.tmp / "m2"; d.mkdir()
        Image.new("RGBA", (1600, 1200), (0, 0, 0, 0)).save(d / "poster-frame.png")   # no sidecar
        lib = MockupLibrary([d]); lib.scan()
        m = lib.match("print", 1.0)
        self.assertTrue(m)
        s = licence_summary(m)[0]
        self.assertEqual(s["license"], "unknown"); self.assertIn("not verified", s["warning"])
        ok = licence_summary(self.lib.match("mobile-app", 0.46))[0]
        self.assertTrue(ok["commercial_use_verified"]); self.assertIsNone(ok["warning"])

    def test_low_resolution_penalised(self):
        d = self.tmp / "m3"; d.mkdir()
        Image.new("RGBA", (300, 300), (0, 0, 0, 255)).save(d / "tiny-phone.png")
        lib = MockupLibrary([d]); lib.scan()
        m = lib.match("mobile-app", 0.5)
        self.assertTrue(any("low resolution" in r for r in m[0]["reasons"]) if m else True)
        good = self.lib.match("mobile-app", 0.5)[0]["score"]
        self.assertTrue(not m or m[0]["score"] < good)

    def test_missing_folder_does_not_crash(self):
        lib = MockupLibrary([self.tmp / "nope"]); self.assertEqual(lib.scan(), [])


class OnlineRegistry(unittest.TestCase):
    def test_only_registry_urls_and_no_automation(self):
        reg = load_registry()
        out = online_sources("mobile-app")
        urls = {s["url"] for s in reg["sources"]}
        self.assertEqual({s["url"] for s in out["sources"]}, urls)
        self.assertTrue(all(s["url"].count("/") == 3 for s in out["sources"]))   # homepages only, no invented deep links
        self.assertTrue(all(s["automation_allowed"] is False for s in out["sources"]))
        self.assertIn("No scraping", out["policy"])

    def test_registry_is_configurable_data(self):
        names = {s["name"] for s in load_registry()["sources"]}
        self.assertEqual(names, {"Mockup World", "LS Graphics", "Freepik", "Placeit", "Dynamic Mockups"})
