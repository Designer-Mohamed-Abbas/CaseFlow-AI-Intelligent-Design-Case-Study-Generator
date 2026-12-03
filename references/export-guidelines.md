# Export guidelines

- Design width 1400px (Behance reference). Quality presets: draft (1x, JPG q80), standard (1x, q92), high (2x = 2800px, q95). Layout/page heights are identical across presets.
- Behance: upload `pages/page-XX.jpg` in order (individual images), not the PDF; keep each page under Behance's per-image size limit (check Behance's current limits) - use `standard` if a file is too large.
- PDF: one page per rendered page, variable height, bookmarks per page, invisible text layer (searchable). Raster-based: not element-editable.
- Folder layout per project: see SKILL.md "Where things are". Existing folders are never overwritten (`name`, `name-2`, ...). `rebuild` regenerates only derived outputs (pages, png, pdf, reports).
- Validation (`validate_output.py`): files exist/readable, page counts, JPG/PNG dimensions, PDF pages/dimensions/embedded images/text layer, rendered-PDF vs page-image comparison, blank-page check, overlap/clipping from recorded geometry, image references.
