---
name: scientific-pdf-parser
description: >
  Parse a scientific or academic PDF (paper, report, thesis, preprint) into a
  structured, verifiable representation with correct multi-column reading
  order, section hierarchy, tables, formulas, figures, footnotes and
  references, each element keyed to page number and bounding box. Use when a
  task requires reading, extracting, translating, question-answering,
  verifying, or structuring content from a scientific PDF and every answer
  must point back to original page evidence. Do not use for editing PDFs,
  rendering charts from numeric data, or non-PDF document formats.
---

# Scientific PDF Parser

Read scientific PDFs into grounded, re-checkable structured text. The goal is
not to produce text that "looks like" the paper, but text whose every paragraph,
table and figure can be traced back to a page and a block location.

## When to use

- The task supplies a scientific PDF and asks to parse, translate, extract,
  answer questions, verify, or build knowledge structures from it.
- The input describes multi-column papers, tables, formulas, scanned pages, or
  requires page/paragraph citations.
- You must distinguish body text from running headers/footers, or preserve
  reading order across columns.

Do **not** use for editing the PDF, for plotting numeric data, or when the
source is HTML/DOCX instead of a PDF.

## Input discovery

1. Read the task file first (commonly `/input/task.md`). It defines the
   requested action and the output contract fields.
2. Read the case file (commonly `/input/case.json`). Record `case_id`, the PDF
   path, and any task-specific constraints.
3. Treat the PDF as the only source of truth for content. Do not infer text
   from filenames, labels, or the case description. If the PDF path is missing,
   search the input directory for `*.pdf` and use the one referenced by the
   case.

Work under a scratch directory (`/app/work` by convention) and write final
results under `/app/output`.

## Core workflow

### Step 1 — parse the PDF once

Run the bundled engine:

```bash
python scripts/parse_pdf.py "<pdf_path>" --out-dir /app/work
```

If it reports "no usable backend" (PyMuPDF/pdfplumber missing), install the
primary backend first and retry once:

```bash
python -m pip install pymupdf
python scripts/parse_pdf.py "<pdf_path>" --out-dir /app/work
```

Do not retry the same failing install more than twice.

This writes two files:

- `/app/work/result.json` — full structured result: metadata, per-page blocks
  with `id`, `bbox`, `column`, `type`, ordered reading order, sections, tables,
  formulas, figures, references, and an honest `status`.
- `/app/work/document.md` — the full text in reconstructed reading order, with
  a `[pN·block-id]` marker at the end of every paragraph for citation.

Resolve the script path relative to the Skill directory (the location of this
`SKILL.md`), not the process working directory. If `parse_pdf.py` is missing or
crashes, see Fallbacks below.

### Step 2 — read the structured output

Read `document.md` first for the full text in order. Then open `result.json` to
get precise evidence: block ids, bounding boxes, columns, section levels, table
rows, formula text, figure captions, and references.

Verify the parse before answering:

- Check `result.status.code`. `success` means a text layer was found and parsed.
  `partial` usually means a scanned PDF (no text layer) — handle with OCR (see
  Scanned PDFs). `failure` means the file is encrypted or unreadable; report
  that and stop rather than guessing.
- Skim the section list and confirm the paper's major headings are present and
  in order.
- If a two-column page shows interleaved sentences, treat the parsed reading
  order as suspect and re-inspect that page with the fallback procedures.

### Step 3 — complete the task

Use the parsed text as the evidence base. When the task is question-answering,
extraction, or verification:

- Answer from the parsed text, not from memory or the paper's abstract alone.
- For each key claim, record the page and block id (`p3-b12`) and, when
  relevant, the bounding box from `result.json`.
- For "translate" tasks, translate the selected spans and keep the source
  `[pN·block-id]` with each translated segment.
- For "extract" or "structure" tasks, emit the requested fields and attach
  their source locations.

### Step 4 — write the result

Write `/app/output/result.json` containing:

- `case_id` — copied from the case file.
- Every field named in the task's output contract, populated with the actual
  result (not a placeholder, not a prepared answer).
- `sources` / `evidence` — for each key result, the page, block id, and when
  available the bbox, so a reviewer can re-open the PDF and confirm.
- `status` — one of `success`, `partial`, `unable_to_judge`, or `refused`, with
  a reason for anything not `success`.
- `uncertainty` — items that are ambiguous, not reported in the paper, or
  conflicting, stated explicitly instead of being guessed.
- `change_log` — brief record of what was run and any corrections.

Do not fabricate page numbers, block ids, table cells, formula symbols, or
benchmark scores. A partial result that states its limits is preferable to an
invented complete one.

## What the engine does (method)

- **Backends**: PyMuPDF (`fitz`) primary; pdfplumber then `pdftotext -layout`
  as fallbacks.
- **Header/footer separation**: repeated top/bottom text across pages is treated
  as running header/footer; positional short page-number-like elements are also
  separated, so page numbers and running titles are not mixed into body text.
- **Reading order**: body blocks are split into full-width "span" blocks and
  column blocks; a vertical split is detected from the x-center gap, confirmed
  by vertical overlap of the two groups, and the order is reconstructed
  column-by-column (left column, then right column, with spanning elements
  inserted at their vertical position). Cross-page continuation is handled by
  page order.
- **Structure**: numbered/un-numbered headings are detected from font size and
  numbering patterns; tables come from ruled-line grids with a false-positive
  filter; figures come from raster images plus caption-anchored vector figures;
  formulas are detected from math-symbol density; references are split from
  concatenated `[n]` runs.
- **Verifiability**: every block carries `page`, `bbox`, and `id`; uncertain
  classifications are flagged with a `note`.

## Fallbacks

If `parse_pdf.py` cannot run (no Python, no PyMuPDF, or the file is unusual):

1. `pdftotext -layout "<pdf>" out.txt` — preserves visual layout but not
   column reading order. Mark the output as `order=uncertain` and note that
   multi-column pages may interleave.
2. `pdftotext "<pdf>" out.txt` — raw text; suitable for single-column or simple
   layouts.
3. Reconstruct tables manually from the `-layout` text and record the page.

When a fallback is used, add a `change_log` entry naming the backend and the
limitation.

## Scanned PDFs (no text layer)

1. Confirm with `parse_pdf.py`: `result.has_text_layer == false` and
   `status.code == "partial"`.
2. Render pages to images: `pdftoppm -r 300 -png "<pdf>" /app/work/page` or
   `python scripts/render_pages.py "<pdf>" --out-dir /app/work`.
3. Run OCR if available: `tesseract page-1.png out -l eng` (or `chi_sim` for
   Chinese). If tesseract/paddleocr is absent, report exactly that as the
   blocker and return `status=partial` with a note "OCR engine unavailable";
   do not pretend to have read the text.
4. Post-correct OCR output against the rendered image where possible; mark
   low-confidence spans.

## Encrypted / damaged PDFs

If the PDF is password-protected or fails to open, report `status=failure` with
the exact error and stop. Do not attempt to bypass passwords.

## Hard rules

1. The PDF text is the ground truth. Never substitute memory, the paper title,
   or the case label for actual page content.
2. Every key result must be traceable to a page (and block, when available).
3. State "not reported", "cannot determine", or "conflicting" explicitly; never
   turn a gap into a fact.
4. Preserve formula symbols, Greek letters, and sub/superscripts as extracted;
   do not silently "repair" them. If a symbol is garbled, mark it uncertain.
5. Save early, save honestly. Partial deliverables beat late fabricated ones.
