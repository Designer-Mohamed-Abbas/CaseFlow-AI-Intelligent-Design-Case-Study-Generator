# Brief schema (brief.json)

All fields optional except that a useful brief has `name` and `description`. Text fields accept a string (paragraphs separated by blank lines) or a list (rendered as bullets). Unknown extra keys are ignored.

| Field | Meaning |
|---|---|
| `name`, `tagline` | Project title, optional one-liner for the cover |
| `description` | What the project is (Overview) |
| `background`, `objectives`, `audience`, `creative_direction`, `concept`, `typography` | Graphic-design sections. `typography` = fonts the *designer* says were used |
| `problem`, `goals`, `users` (falls back to `audience`), `research_insights`, `personas` (list of {name, description}), `journey`, `architecture`, `interaction`, `usability_testing`, `results`, `conclusion`, `prototype_url`, `design_system_notes` | UI/UX sections - only rendered when supplied |
| `client_type` | `real` or `concept` |
| `client`, `role`, `timeline`, `year`, `tools` (list) | Meta row |
| `deliverables` (list), `highlights` (list), `credits` | Closing/deliverables |
| `include_recommendations` (bool), `recommendations` (list) | Opt-in "Proposed - not performed" page |
| `category` | Skip classification (any id from `config/categories.json`) |
| `hint` | Free text for the classifier (what the user/Claude saw) |
| `style` | One of the ids in `templates/_styles/styles.json` |
| `depth` | `short`, `standard` (default), `detailed`, `premium` |
| `language` | `en` (default) or `ar` (RTL layout, Arabic labels) |
| `quality` | `draft` (1x, q80), `standard` (1x, q92), `high` (2x = 2800px wide, q95) |
| `images` | list of {path, role, caption} (see SKILL.md) |
| `mockup_dirs` | list of local mockup folders |

Example: `examples/*/brief.json`.
