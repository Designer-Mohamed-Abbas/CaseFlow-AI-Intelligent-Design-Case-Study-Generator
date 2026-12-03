# Design classification

**Method** (`scripts/classify_design.py`, `heuristic-v1`): additive score per category from (1) user hint keywords (strongest; English + Arabic), (2) file-name keywords, (3) measurable image features from `analyze_design.py`: aspect-ratio class (tall-mobile 0.40-0.62, portrait-print 0.62-0.80, square-ish 0.80-1.25, landscape-screen 1.25-2.05, ultra-wide), UI top-bar detection, brightness, edge density, count. `confidence = top score / sum of scores`.

**Decision rule**: ask the user when `confidence < 0.20` or when the top two categories are within 0.04 *and* use different templates (website vs e-commerce share a template and never count as a tie). The 0.20 value is a decision threshold requested by the product owner, not a calibrated probability. Unit tests cover the decision logic with fixtures ([SIMULATED]) and the feature measurements with generated images; they do **not** prove accuracy on real-world designs. Claude's own visual reading should be passed via `--hint` or `--category`.

**Categories**: branding (+logo, visual-identity), social-media (+carousel, stories), advertising, print (+poster, brochure, menu), packaging, editorial, presentation, motion-storyboard, website (+landing-page), ecommerce, mobile-app, dashboard, graphic-design (generic fallback). Add more in `config/categories.json`: `id`, `label`, `label_ar`, `family` (graphic|uiux), `template`, `keywords`, `subcategories`, `mockup_tags`.

**Low-confidence behaviour**: print the question, never guess. Re-run with `--category`.

**What is NOT determined**: exact fonts, exact colour specs beyond measured palette, semantic content of artwork. State such things only if the user supplies them.
