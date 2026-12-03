---
name: caseflow-ai
description: Turns uploaded graphic design and UI/UX projects (logos, brand identities, social posts, posters, packaging, website/app/dashboard screens, PDFs) into a professional, publication-ready case study - PDF plus Behance-ready 1400px JPG/PNG pages. Use whenever the user wants a case study, portfolio presentation, Behance project, project write-up or "present my design work", even if they only upload images and say "make this look professional" or "make a case study" (also Arabic requests such as "دراسة حالة" or "اعمل كيس ستادي لشغلي"). Classifies the project, asks only for missing essentials, picks an adaptive structure and style, adds mockups from a local library, renders and validates the files. Never invents research, metrics or results.
license: MIT
compatibility: Needs Python 3.10+ with Pillow (built with libraqm for Arabic), numpy, reportlab, pypdf, pypdfium2 and a code-execution environment (Claude Code, Claude Desktop with code execution, claude.ai with code execution). Without code execution the Skill falls back to planning-only mode. No network or paid service is required.
---

# CaseFlow AI - From Design to Professional Case Study

You orchestrate a multi-stage workflow. **Do not jump straight to a PDF.** Understand, classify, ask (only if needed), plan, build, validate, then present.

Scripts live in `scripts/` (run from the skill folder: `python scripts/main.py ...`). Pass `--output-root` (or set `CASEFLOW_OUTPUT`) to a writable folder; in Claude.ai use `/mnt/user-data/outputs/caseflow`. The skill folder itself may be read-only.

## Honesty rules (non-negotiable)
- Case-study **text comes only from the user** (brief, answers, files). Never invent research, personas, user tests, metrics, conversion rates, business outcomes, client names or dates. If a stage was not performed, omit it. Recommendations appear only when the user opts in (`include_recommendations`) and are labelled "Proposed - not performed".
- Measured facts (palette, pixel sizes) are computed by `analyze_design.py`. **Do not claim exact fonts or brand specs** unless the user supplied them (`typography` field).
- The classifier score is a heuristic, **not a calibrated probability**. Below 0.20 (or a near tie) you must ask the user for the design type.
- Never present a mockup as commercially licensed without evidence (`licence` sidecar). No scraping, no bypassing logins/paywalls/CAPTCHAs, no invented URLs.
- Say a reference site was "studied" only if you actually fetched/viewed it in this session and logged it with `scripts/reference_manager.py record`.
- Canva is **not integrated**; never imply editable element-by-element output. The PDF is made of rendered page images (searchable text layer, not editable).
- Never report success before `validate_output` passes. State failures and fixes plainly.

## Workflow
1. **Receive files.** Look at every image yourself (you have vision). Note: what it is, visible text/brand name, how many related screens/assets, your best category guess. Files: PNG/JPG/WebP/GIF/BMP/TIFF, PDF (pages rasterised), PSD (flattened composite only).
2. **Classify.** `python scripts/classify_design.py <files> --hint "<what you saw + user words>"`. Exit code 2 = needs clarification: ask the printed question verbatim (offer the category list), then re-run with `--category <id>`. Categories and subcategories live in `config/categories.json`; see `references/design-classification.md`.
3. **Ask only what is missing.** Essentials: project name and what it is about. Useful extras (ask max 2-3 at once, skip anything the files/user already answered): audience, main objective, real vs concept project, decisions to highlight (UI/UX also: problem, goals). If the user wants speed, build with what you have; empty sections are omitted, not faked.
4. **Propose a direction in 3-4 lines**: category, depth (short / standard / detailed / premium - default standard), style (auto-selected, see `scripts/generate_layout.py select_style`; options in `templates/_styles/styles.json`), language (`en`/`ar`), mockups yes/no. Proceed unless the user objects.
5. **Write the brief JSON** (schema: `references/brief-schema.md`) into the output folder, then build:
   ```
   python scripts/main.py build --brief brief.json --inputs <files or folder> \
       [--category ID] [--mockup-dir DIR] [--style ID] [--depth short|standard|detailed|premium] \
       [--quality draft|standard|high] [--language en|ar] --output-root <writable dir>
   ```
   Exit 2 + JSON question = clarification needed. Exit 1 = error: read the message, fix, retry.
6. **Inspect the result yourself.** Open `pages/page-01.jpg` ... (view each, or a contact sheet). Check `validation-report.json`, `README.md` (omitted sections, warnings, mockup licences). If a page looks wrong (sparse, clipped, low-res), fix the cause (brief text, image roles, depth, style) and run `python scripts/main.py rebuild <project-dir> [--style ..] [--depth ..] [--quality ..] [--set '{"tagline":"..."}']`. Do not restart the whole workflow for small edits.
7. **Present** the PDF and a few key pages, say which sections were omitted and why, list warnings (mockup licences, low-res images). Then ask exactly: *"Your Case Study is ready. Would you like to continue with Canva integration to edit your design?"* If yes: check whether a Canva connector is genuinely available in this session; if not, give the manual import steps from `references/canva-integration.md` and state that imported pages are flat images.
8. **Offer modifications**: content, page order (edit `layout-plan.json` or rebuild), style, colours, typography text, mockups, export quality.

## Image roles
Tag images in the brief (`images: [{"path": "...", "role": "logo|artwork|application|screen|wireframe|flow|detail|hero", "caption": "..."}]`) or name files with those words (`wireframe-home.png`). Roles drive section placement (e.g. only `flow`/`wireframe` images fill those UI/UX sections). First image is the cover hero unless one is tagged `hero`.

## Mockups
Local library only: `--mockup-dir` folder of PNG/WebP mockups with a **transparent screen/area**; optional sidecar `name.json` {tags, license, source, commercial_use_verified, screen:[x,y,w,h]}. PSD files are listed but never used (no reliable smart-object renderer). For online sources run `python scripts/main.py mockup-sources <category>` and point the user to the official sites to download authorised files themselves. If nothing fits, the builder uses clean framed presentation (procedural phone/browser/laptop frames) - never an unrelated mockup. Details: `references/mockup-resources.md`.

## Visual research
`python scripts/main.py references <category>` prints which configured sources (Behance, Dribbble, Pinterest, Mobbin, Awwwards) to study and what to look at. Study only with tools you really have (web fetch/search); log with `reference_manager.py record`. Use as inspiration; never copy layouts, artwork or text. See `references/visual-storytelling.md` for the layout principles built into the engine.

## Fallback without code execution
Produce: detected category + confidence caveat, questions, a page-by-page plan (purpose per page), the section texts drawn only from the user's input, and instructions to run the scripts later. Say clearly that no files were generated.

## Where things are
- Output folder per project: `case-study.pdf`, `pages/*.jpg`, `png/*.png`, `assets/`, `mockups/`, `project-data.json`, `layout-plan.json`, `render-report.json`, `validation-report.json`, `README.md`.
- Extend: new category -> `config/categories.json` (+ `templates/<name>/template.json`); new style -> `templates/_styles/styles.json`; new layout recipe -> `generate_layout.register_layout`; new platform -> `integrations/base.py` adapter.
- More docs: `references/` (classification, graphic and UI/UX guidelines, case-study structure, visual storytelling, mockups, export, Canva, brief schema).
