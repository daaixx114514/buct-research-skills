# Output schema — `result.json`

`scripts/parse_pdf.py` writes one JSON object. Field semantics are documented
here so an agent or reviewer can interpret and re-check the output.

Top-level fields:

| field | type | meaning |
| --- | --- | --- |
| `schema_version` | string | `"1.0"` |
| `source` / metadata | object | `has_text_layer`, `page_count`, and PDF `metadata` (title/author/subject, often empty in preprints) |
| `pages` | array | one entry per page |
| `blocks` | array | all blocks across pages (flat; deduplicated view) |
| `reading_order_full` | array | block ids in document reading order |
| `sections` | array | detected headings |
| `figures` | array | raster images and caption-anchored vector figures |
| `tables` | array | ruled-line tables (rows of cells) |
| `references` | array | bibliography items split from `[n]` runs |
| `status` | object | `code`, `message`, `warnings` |
| `change_log` | array | record of backend and steps |

## `pages[].blocks[]`

| field | meaning |
| --- | --- |
| `id` | stable block id, e.g. `p3-b12` (page 3, block 12) |
| `page` | 1-based page number |
| `bbox` | `[x0, y0, x1, y1]` in PDF points (top-left origin) |
| `type` | one of `title`, `author`, `heading`, `text`, `caption`, `table`, `formula`, `reference_item`, `header`, `footer` |
| `column` | `left` / `right` / `span` / `header` / `footer` / `null` |
| `order` | position in that page's reconstructed reading order |
| `text` | extracted text with line breaks preserved |
| `font` | `max_size`, `bold`, `italic` (best-effort) |
| `uncertain` | `true` when the classification is heuristic |
| `note` | reason for uncertainty |

`pages[].reading_order` lists block ids in the reconstructed order; `layout` is
`two_column`, `single_column`, or `empty`, and `column_split` is the vertical
split x-coordinate for two-column pages.

## `sections[]`

`page`, `title`, `block_id`, `level` (1 = top level, 2 = subsection, ...).

## `tables[]`

`page`, `bbox`, `row_count`, `col_count`, `rows` (list of row lists of cell
strings), `uncertain`.

## `figures[]`

`page`, `bbox`, `caption`, and `source` (`image` for raster figures, `caption`
for caption-anchored vector figures, with `caption_block_id`).

## `references[]`

`index` (`[n]` number string or null), `page`, `block_id`, `text`.

## `status`

- `success` — text layer found and parsed.
- `partial` — no text layer (scanned) or a fallback was used; see `message`.
- `failure` — encrypted or unreadable; see `message`.

`change_log` records which backend produced the result and any fallback or
correction, so reviewers can distinguish primary extraction from degraded
extraction.
