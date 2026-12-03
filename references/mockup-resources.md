# Mockup resources

**Local library** (supported): PNG/JPG/WebP. For composition, a PNG/WebP with a **transparent screen/area** is required; detected automatically (largest enclosed transparent region) or given as `screen: [x, y, w, h]` in the sidecar JSON. PSD: listed, flagged unusable - export a PNG instead. Ordinary compositing is not PSD smart-object rendering and is never described as such.

**Sidecar** `name.json`: `{"tags": ["phone"], "license": "CC0", "source": "my-folder", "commercial_use_verified": true, "screen": [60,60,980,2080]}` or one `library.json` per folder mapping file names to the same keys.

**Matching** (`mockup_manager.py`): category `mockup_tags` overlap (+synonyms), screen/design aspect similarity, screen cut-out availability, resolution (>=1200px preferred; <600px penalised), licence recorded. Minimum score 2.0; otherwise clean framed presentation is used.

**Fit policy**: aspect within ~12% -> fill with minor crop; otherwise contain on an edge-sampled background (no crop).

**Online registry** (`config/mockup_sources.json`): Mockup World, LS Graphics, Freepik, Placeit, Dynamic Mockups. All flagged `api_verified: false`, `automation_allowed: false`. Use them for manual browsing/authorised downloads; verify each asset's licence; verify any official API/terms before ever automating. The tool returns registry homepages only - never constructed deep links.
