# Visual storytelling principles used by the engine

These are general design principles implemented in code, **not** findings from analysing specific websites in this build (the build sandbox had no network access). Study live references with real tools and log them honestly.

1. One idea per page; every page has a stated purpose (`layout-plan.json -> purpose`).
2. Hierarchy: eyebrow number -> large heading -> accent rule -> body (measure <= 960px) -> media.
3. Vary composition: hero image, grid, pair, mosaic, strip, device frames; the gallery chooser picks by image count and aspect ratio so consecutive pages do not look identical.
4. Preserve originals: images are contained, never stretched; cropping only for tiny mockup-screen fills (<12% aspect difference).
5. Rhythm: alternate base/alt backgrounds; dark cover and closing; consistent margins (96px) and footer numbering.
6. Palette from the work: accent colour is taken from the submitted artwork (contrast-checked, style fallback otherwise) so the case study looks like the project, not like a template.
7. Restraint: no decorative clutter; one accent rule, soft shadows only on framed media.
8. Style selection (auto, overridable): minimal-professional, creative-editorial, modern-corporate, bold-experimental, luxury-branding, clean-technology, digital-product.

Research workflow: `python scripts/main.py references <category>` -> study with web tools -> `reference_manager.py record` -> reuse *principles*, never layouts/artwork/text.
