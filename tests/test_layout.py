from .helpers import *  # noqa: F401,F403
from scripts.common import InvalidInputError, LayoutError, load_categories, TEMPLATES_DIR, load_json
from scripts.generate_layout import (DEPTH_ORDER, build_plan, load_i18n, register_layout, select_style, LAYOUTS)


def ids(plan):
    return [p["id"] for p in plan["pages"]]


class TemplateSelection(TmpCase):
    def test_every_category_has_a_template(self):
        for c in load_categories():
            self.assertTrue((TEMPLATES_DIR / c["template"] / "template.json").exists(), c["id"])

    def test_adaptive_structure_differs_by_category(self):
        seqs = {}
        for kind, cat in (("mobile", "mobile-app"), ("social", "social-media"), ("print", "print"), ("web", "website")):
            seqs[cat] = ids(build_plan(make_project(self.tmp / cat, kind, cat)))
        self.assertIn("ui_design", seqs["mobile-app"]); self.assertNotIn("campaign", seqs["mobile-app"])
        self.assertIn("campaign", seqs["social-media"]); self.assertNotIn("visual_identity", seqs["social-media"])
        self.assertIn("key_visual", seqs["print"])
        self.assertGreaterEqual(len({tuple(v) for v in seqs.values()}), 3)
        def frames(cat):
            plan = build_plan(make_project(self.tmp / ("f" + cat), "mobile" if cat == "mobile-app" else "web", cat))
            page = next(p for p in plan["pages"] if p["id"] == "ui_design")
            return {(b["type"], b.get("frame")) for b in page["blocks"] if b["type"] in ("strip", "image")}
        self.assertIn(("strip", "phone"), frames("mobile-app")); self.assertIn(("image", "browser"), frames("website"))

    def test_social_campaign_gets_no_identity_chapter(self):
        plan = build_plan(make_project(self.tmp, "social", "social-media"))
        self.assertNotIn("visual_identity", ids(plan))


class NoInvention(TmpCase):
    def test_uiux_without_research_has_no_research_pages(self):
        plan = build_plan(make_project(self.tmp, "mobile", "mobile-app"))
        for sid in ("research", "personas", "usability", "results", "journey"):
            self.assertNotIn(sid, ids(plan))
            self.assertIn(sid, [o["section"] for o in plan["omitted_sections"]])
        self.assertTrue(any("never invented" in w for w in plan["warnings"]))

    def test_supplied_research_appears_verbatim(self):
        proj = make_project(self.tmp, "mobile", "mobile-app", {"research_insights": "Five interviews showed X.",
                                                              "personas": [{"name": "Sara", "description": "Commuter."}]})
        plan = build_plan(proj)
        texts = [b.get("text") for p in plan["pages"] for b in p["blocks"]]
        self.assertIn("Five interviews showed X.", texts); self.assertIn("Sara", texts)

    def test_all_prose_comes_from_brief_or_labels(self):
        brief = {"audience": "Young adults.", "objectives": ["Be bold"], "concept": "One idea."}
        proj = make_project(self.tmp, "square", "branding", brief)
        plan = build_plan(proj)
        allowed = {proj["name"], proj["category_label"]}
        allowed |= {v for v in proj["brief"].values() if isinstance(v, str)}
        for v in proj["brief"].values():
            if isinstance(v, list):
                allowed |= {str(x) for x in v if isinstance(x, str)}
        labels = load_i18n("en")
        allowed |= set(labels["label"].values()) | set(labels["section"].values())
        for p in plan["pages"]:
            for b in p["blocks"]:
                for t in ([b["text"]] if b.get("text") else []) + b.get("items", []):
                    if isinstance(t, str) and not t[:2].isdigit():
                        self.assertTrue(t in allowed or t.startswith("Mockup") or " - " in t or "·" in t, f"unexpected prose: {t!r}")

    def test_recommendations_only_when_flagged_and_labelled(self):
        base = make_project(self.tmp / "a", "web", "website")
        self.assertNotIn("recommendations", ids(build_plan(base)))
        flagged = make_project(self.tmp / "b", "web", "website", {"include_recommendations": True})
        plan = build_plan(flagged)
        page = next(p for p in plan["pages"] if p["id"] == "recommendations")
        self.assertTrue(any("not performed" in (b.get("text") or "") for b in page["blocks"]))


class Depth(TmpCase):
    def test_page_count_monotonic_with_depth(self):
        counts = []
        for depth in DEPTH_ORDER:
            proj = make_project(self.tmp / depth, "square", "branding", {"depth": depth, "audience": "A.", "concept": "C."}, n=4)
            counts.append(len(build_plan(proj)["pages"]))
        self.assertEqual(counts, sorted(counts)); self.assertLess(counts[0], counts[-1])

    def test_short_has_no_background_or_deliverables(self):
        plan = build_plan(make_project(self.tmp, "square", "branding", {"depth": "short", "background": "B."}))
        self.assertNotIn("background", ids(plan)); self.assertNotIn("deliverables", ids(plan))


class StyleAndRtl(TmpCase):
    def test_style_selection_and_override(self):
        style, why = select_style("branding", {"mean_brightness": 0.2, "mean_saturation": 0.3})
        self.assertEqual(style["id"], "luxury-branding")
        style, why = select_style("social-media", {"mean_brightness": 0.5, "mean_saturation": 0.7})
        self.assertEqual(style["id"], "bold-experimental")
        self.assertEqual(select_style("website", {}, "minimal-professional")[1], "requested by user")
        with self.assertRaises(InvalidInputError):
            select_style("website", {}, "vaporwave")

    def test_all_seven_styles_exist(self):
        from scripts.generate_layout import load_styles
        self.assertEqual(len(load_styles()["styles"]), 7)

    def test_accent_comes_from_project_palette(self):
        plan = build_plan(make_project(self.tmp, "web", "website"))
        self.assertEqual(plan["style"]["accent_source"][:12], "from project")

    def test_rtl_flag(self):
        plan = build_plan(make_project(self.tmp, "web", "website", {"language": "ar"}))
        self.assertTrue(plan["rtl"])
        self.assertEqual(plan["pages"][1]["title"], load_i18n("ar")["section"]["overview"])


class Extensibility(TmpCase):
    def test_new_layout_can_be_registered(self):
        register_layout("test_banner", lambda ctx, sec: [{"type": "paragraph", "text": "banner", "size": "body"}])
        self.assertIn("test_banner", LAYOUTS)
        LAYOUTS.pop("test_banner")

    def test_unknown_layout_in_template_raises(self):
        proj = make_project(self.tmp, "square", "graphic-design")
        import scripts.generate_layout as gl
        orig = gl.load_template
        gl.load_template = lambda n: {"id": "x", "sections": [{"id": "cover", "layout": "does-not-exist"}]}
        try:
            with self.assertRaises(LayoutError):
                build_plan(proj)
        finally:
            gl.load_template = orig

    def test_plan_without_images_is_invalid(self):
        proj = make_project(self.tmp, "square", "graphic-design"); proj["images"] = []
        with self.assertRaises(InvalidInputError):
            build_plan(proj)
