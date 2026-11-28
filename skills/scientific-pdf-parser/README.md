# Scientific PDF Parser — usage and method

A Skill + engine that turns a scientific/academic PDF into structured, verifiable
text: correct multi-column reading order, section hierarchy, tables, formulas,
figures, footnotes and references, with every element keyed to a page and block
location.

## Scope

This submission targets the "文献文档解析" (literature document parsing) problem:
read a fixed scientific PDF and complete parse / translate / QA / extract /
verify / structure tasks whose key conclusions must be traceable back to the
original page evidence. It focuses on one high-value capability — **layout-aware
extraction with verifiable reading order and structure** — rather than a full
PDF system.

## Files

```
scientific-pdf-parser/
├── SKILL.md                      # agent-facing skill: workflow, fallbacks, hard rules
├── scripts/
│   ├── parse_pdf.py              # main engine: PDF -> result.json + document.md
│   └── render_pages.py           # scanned-PDF rendering + optional OCR
├── references/
│   └── output_schema.md          # field-by-field meaning of result.json
├── examples/
│   └── example_call.md           # minimal call example
└── README.md                     # this document
```

## Installation and dependencies

The engine requires Python 3.8+ and one of these backends (in preference order):

1. **PyMuPDF** — `pip install pymupdf` (recommended; gives block coordinates,
   ruled-line table detection, and font info).
2. **pdfplumber** — `pip install pdfplumber` (fallback).
3. **poppler `pdftotext`** — system binary (final fallback).

OCR for scanned PDFs additionally needs **tesseract** (`tesseract-ocr` package)
and, for the Python path, `pytesseract`. OCR is optional; without it, scanned
pages are reported honestly instead of guessed.

```bash
pip install pymupdf
```

## Usage

```bash
python scripts/parse_pdf.py INPUT.pdf --out-dir ./out
```

Produces:

- `./out/result.json` — full structured result (blocks, reading order, sections,
  tables, formulas, figures, references, status).
- `./out/document.md` — full text in reading order with `[pN·block-id]` markers.

Options: `--json PATH`, `--markdown PATH`, `--min-header-pages N`
(repeated-text confirmation threshold for running headers, default 2).

For scanned PDFs:

```bash
python scripts/render_pages.py INPUT.pdf --out-dir ./out --dpi 300 --lang eng+chi_sim
```

## Method

1. **Block extraction.** PyMuPDF `get_text("dict")` yields text blocks with
   bounding boxes, per-span font size and flags; image blocks are captured
   separately.
2. **Header/footer separation.** Text repeated in the top/bottom band across
   pages is marked as running header/footer; positional short page-number-like
   elements are also separated. The first-page title and authors are protected
   by font-size and position heuristics.
3. **Column detection.** Body blocks are split into full-width "span" blocks and
   column blocks. The vertical split is found from the largest x-center gap in
   the middle of the page and confirmed by vertical overlap of the two groups,
   which avoids misclassifying a stacked single-column page.
4. **Reading order.** Left column is read top-to-bottom, then the right column;
   full-width spanning elements are inserted at their vertical position, which
   preserves the correct flow around mid-page tables and figures.
5. **Structure detection.** Headings from numbering patterns and font size;
   tables from ruled-line grids (with a false-positive filter for figure axes);
   figures from raster images plus caption-anchored vector figures; formulas
   from math-symbol density; references by splitting concatenated `[n]` runs
   after the References heading.
6. **Verifiability.** Every block records `page`, `bbox`, and `id`; heuristic
   classifications carry `uncertain` and `note`.

## Applicable scenarios and limits

Works well for: single- and two-column journal papers, arXiv preprints, reports,
and theses with a text layer.

Known limits (reported honestly in the output, not silently fixed):

- **Vector-only figures** are detected via their captions; the figure region is
  an estimate (no raster image to bound it exactly).
- **Three-column or irregular layouts** may be treated as single/two column.
- **Mid-page full-width elements** are placed by y-position; rare exotic
  re-orderings are flagged `uncertain`.
- **Scanned PDFs** require an OCR engine; without one, the result is `partial`
  with a clear "OCR unavailable" note.
- **Encrypted PDFs** fail cleanly with `status=failure`.
- **Garbled fonts / broken text encodings** are preserved as extracted and
  flagged, not auto-corrected.

## Self-check checklist

1. `result.status.code` is `success` (or `partial`/`failure` with a reason).
2. Section list contains the paper's major headings in order.
3. Two-column pages have `layout == "two_column"` and non-interleaved
   `reading_order`.
4. Spot-check one table, one formula, and one reference against the original PDF.
5. `change_log` names the backend actually used.

## Notes on the evaluation contract

The platform installs this Skill and runs it on three fixed cases; the engine
here performs the deterministic parsing, while the agent follows `SKILL.md` to
complete the task-specific answer and write `/app/output/result.json` with the
case's `output_contract` fields plus `case_id`, sources, status, uncertainty and
change log. No prepared answers or hidden tests are included.
