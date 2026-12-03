# CaseFlow AI

**From Design to Professional Case Study.**
A Claude Skill (plus a standalone Python toolkit) that turns graphic-design and UI/UX projects into a case-study PDF and Behance-ready JPG/PNG pages.

## Product vision
Designers lose hours turning finished work into a presentable case study. CaseFlow AI analyses the submitted files, determines the project type, asks only for what is missing, plans an adaptive structure, renders original layouts and validates the output - without inventing a single fact about the project.

## Features
- Intake: PNG/JPG/WebP/GIF/BMP/TIFF, multi-image sets, PDFs (pages rasterised), PSD (flattened composite only).
- Measured analysis: palette, aspect classes, brightness/contrast/saturation, UI top-bar detection, image grouping.
- Heuristic classification (13 categories + subcategories, English/Arabic keywords) with an explicit low-confidence clarification path.
- Adaptive structure: 9 templates (JSON), 4 depths (short/standard/detailed/premium), sections appear only when supported by real input.
- 7 style systems, accent colour taken from the project's own palette.
- Layout engine with page-by-page plan, adaptive page heights, pagination, 1400px Behance width, 1x/2x export.
- Mockups: local library (transparent-screen PNG/WebP), procedural phone/browser/laptop frames, licence tracking, online source registry (manual use only).
- PDF (ReportLab) with bookmarks + invisible text layer; JPG and PNG pages; reusable `project-data.json` + `rebuild`.
- Arabic / RTL (Pillow + libraqm shaping).
- Automated validation incl. rendered-PDF comparison and overlap/clipping checks.
- Canva: adapter interface + graceful fallback (not a working integration).

## Supported design categories
branding (logo, visual identity), social-media, advertising, print (poster, brochure, menu), packaging, editorial, presentation, motion-storyboard, website (landing page), e-commerce, mobile-app, dashboard, generic graphic-design. Add more in `config/categories.json`.

## Architecture
```
config/      settings, categories, i18n labels, mockup + reference source registries
templates/   <category>/template.json (sections, requirements, depth) + _styles/styles.json
scripts/     extract_assets -> analyze_design -> classify_design -> prepare_content
             -> mockup_manager/processor -> generate_layout (plan) -> render_pages (Pillow/raqm)
             -> export_images (JPG/PNG) -> generate_pdf (ReportLab) -> validate_output ; main.py orchestrates
integrations/ base adapter interface + Canva interface (no vendor SDK in the core)
tests/       unittest suite (103 tests) + run_tests.py -> TEST_REPORT.md
examples/    make_samples.py: 4 synthetic sample projects + synthetic mockup library
```
Content, layout recipes, typography/colour, image placement, page dimensions and rendering are separate; add a template/style/category by adding data, a layout recipe via `register_layout`.

**Why pages are rendered with Pillow:** ReportLab cannot shape Arabic or run bidi. Rendering pages with Pillow+raqm gives correct Arabic/Latin typography and pixel-exact Behance pages; ReportLab assembles them into the PDF. Trade-off: the PDF is raster-based (searchable, not editable).

## Installation
```bash
python -m pip install -r requirements.txt     # Pillow, numpy, reportlab, pypdf, pypdfium2
```
Pillow needs libraqm for Arabic (`python -c "from PIL import features; print(features.check('raqm'))"`). Fonts: no fonts are bundled; the engine finds Inter / Liberation / DejaVu / Noto (Naskh/Sans Arabic) / Amiri on the system or in `assets/fonts/`. DejaVu Sans covers Arabic and is the fallback.

**As a Claude Skill:** zip the `CaseFlow-AI` folder (or use the packaged `caseflow-ai.skill`) and add it in Claude (Settings > Capabilities > Skills) or place the folder under `~/.claude/skills/caseflow-ai/` for Claude Code. The folder name should match the skill name in `SKILL.md` (`caseflow-ai`).

## Usage
```bash
python examples/make_samples.py                      # optional: create sample inputs
python scripts/main.py build --brief examples/branding-project/brief.json \
       --inputs examples/branding-project/designs --mockup-dir examples/mockup-library --output-root output
python scripts/main.py rebuild output/lumen-coffee-roasters --style creative-editorial --quality high
python scripts/main.py validate output/lumen-coffee-roasters
python scripts/classify_design.py designs/*.png --hint "mobile app screens"     # exit 2 => needs clarification
```
Exit codes: 0 ok, 1 error, 2 clarification needed. Output root: `--output-root`, else `$CASEFLOW_OUTPUT`, else `./output`.

### Invoking the Skill (sample prompts)
- Branding: "Create a case study for my brand identity project for *Lumen Coffee* (logo, card, pattern attached). It's a concept project."
- UI/UX: "Make a case study from these app screens. Problem: casual exercisers quit trackers. Goal: weekly plan in under a minute."
- Social media: "Turn these 5 Instagram posts into a campaign case study, bold style."
- Website: "Case study for my furniture studio website redesign (3 desktop screens). Prototype link: https://..."
- Mobile app: "Build a detailed case study with phone mockups from the screens in this folder."
- Arabic: "اعمل دراسة حالة بالعربي للتصميمات دي، المشروع تصوري."

## Example workflow
1. Upload files -> Claude views them and classifies (asks if unsure).
2. Claude asks for name/description (and a few optional details) if absent.
3. Direction proposed (category, depth, style); `build` runs.
4. Claude inspects pages, fixes issues with `rebuild`, reports omitted sections/warnings.
5. PDF + JPG/PNG delivered; Canva question asked; modifications offered.

## Output formats
`case-study.pdf`, `pages/page-XX.jpg`, `png/page-XX.png`, `assets/`, `mockups/`, `project-data.json`, `layout-plan.json`, `render-report.json`, `validation-report.json`, project `README.md`. Quality: draft 1x/q80, standard 1x/q92, high 2x (2800px)/q95.

## Mockup resource policy
Local library and procedural frames are the only automated paths. Online sources (Mockup World, LS Graphics, Freepik, Placeit, Dynamic Mockups) are listed in `config/mockup_sources.json` for manual use: no scraping, no login/paywall/CAPTCHA bypass, no assumed API, no invented URLs. Licences are tracked per asset (`unknown` unless a sidecar says otherwise) and unverified licences are flagged in the output README.

## Visual research references
Behance, Dribbble, Pinterest, Mobbin, Awwwards are configured in `config/reference_sources.json`. `main.py references <category>` produces a research plan; `reference_manager.py record` logs only what was truly viewed. **In the build/test environment there was no network access, so no reference site was analysed**; the engine's layout principles are general design practice (see `references/visual-storytelling.md`).

## Canva (future)
Interface only (`integrations/`). See `references/canva-integration.md`. Manual route: import `case-study.pdf` or the PNGs in Canva; pages arrive as flat images.

## Testing
```bash
python tests/run_tests.py          # writes TEST_REPORT.md (103 tests)
python -m unittest discover -s tests -t .
```
Classification tests marked SIMULATED use fixtures and verify decision logic only; they do not prove real-world AI accuracy. Pipeline tests render real PDFs and validate them.

## Troubleshooting
- *Arabic looks disconnected*: Pillow lacks libraqm (a warning is recorded) - install a Pillow wheel/build with raqm.
- *"No font found"*: copy a `.ttf` (e.g. DejaVuSans.ttf, DejaVuSans-Bold.ttf, a Noto Arabic font) into `assets/fonts/`.
- *Exit code 2*: answer the printed question and pass `--category`.
- *Sections missing*: expected - nothing was supplied for them (see project README "Sections omitted").
- *Low-resolution warning*: supply larger source images; slots upscale at most 1.6x.
- *PDF text extraction warning on Arabic*: the text layer is in logical order and uses a generic font; visual rendering is unaffected.

## Limitations
- Classification is heuristic (aspect, simple image statistics, keywords); it cannot read semantics, fonts or brands. Claude's vision supplies that context.
- PDF is raster (not editable). No PSD smart-object rendering. No Canva integration. No online mockup downloading.
- No exact font or colour-spec identification; palette is median-cut approximation.
- Arabic text layer is approximate; no automatic translation of user content (labels are bilingual).
- Online reference sites were not analysed by the toolkit.

## Roadmap
Advanced PSD smart-object processing (with a verified tool), real Canva/Figma adapters, editable vector PDF/PPTX export, portfolio-website generation, Behance publishing assistance, AI design critique, more templates/styles, OCR-assisted text detection.

## Credits
Built by Claude (Anthropic) for the CaseFlow AI brief. Sample artwork is synthetic and original. Fonts used at render time (DejaVu, Liberation, Noto) belong to their respective licences. MIT licensed (`LICENSE`).
