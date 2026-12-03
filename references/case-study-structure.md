# Case study structure & depth

| Depth | What is included |
|---|---|
| short | cover, overview, key visuals, palette, closing |
| standard (default) | + background/objectives/audience/direction/concept (merged onto shared pages when short), applications, mockups, UI/UX sections that have supplied content |
| detailed | + deliverables contact sheet, final-screens/posts galleries, extra device screens |
| premium | + one full-page presentation per artwork (`detail_pages`) |

Templates (`templates/<name>/template.json`) list sections with `layout`, `requires` (e.g. `brief:audience`, `images:role:flow`, `palette`, `mockups`, `flag:include_recommendations`) and `min_depth`. A section appears only when all requirements are met. Page rhythm (base/alt backgrounds) and numbering are applied automatically; consecutive short text sections are merged onto one page to avoid sparse pages. Long content paginates onto "(continued)" pages (max page height 3400 design px).
