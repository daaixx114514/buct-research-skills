---
name: pdf-layout-evidence
description: "Read scientific PDFs into page-anchored text, tables, figures and formulas; restore multi-column order; answer paper questions with evidence; and handle scanned or mixed text/image pages."
---

# Scientific PDF reading with page evidence

Use this Skill when a task asks an agent to read, extract, check, translate or answer questions from a scientific PDF and the answer must be traced to the source pages.

## Start from the actual case

1. Read `/input/task.md` and `/input/case.json` before opening the paper. Preserve the task's scope, requested files, output field names and value types. Read `environment/resources.yaml` when it is present and use only the tools and packages it declares.
2. Inspect the case contract and real input inventory:

~~~sh
python /skills/weekly-skill/scripts/case_gate.py /input/case.json
python /skills/weekly-skill/scripts/contract_tools.py inspect /input/case.json --input-root /input
~~~

3. Select the PDF from the case metadata and input inventory. Open the selected file itself. Do not infer paper contents, parameters or a PDF path from a filename, topic label or prepared answer. If the task or case does not identify one PDF among several, inspect the listed materials and resolve the ambiguity before extraction.
4. Keep PDF physical page numbers (one-based) separate from printed page labels. Record the source filename and SHA-256 in the working evidence when available.

## Extract the source document

Create `/app/work` and `/app/output` if they do not exist. Run the bundled parser with the actual case and PDF paths discovered above; replace the placeholder with the selected path:

~~~sh
python /skills/weekly-skill/scripts/build_result.py /input/case.json /input/<actual-paper-filename>.pdf --input-root /input --work-root /app/work --output-root /app/output --tables
~~~

The parser writes `/app/output/result.json`, `/app/output/document-structure.json` and `/app/output/validation.json`, plus `/app/work/layout-ledger.json`. The ledger retains page-level blocks, stable block IDs, bounding boxes, candidate sections, image regions, table fragments and extraction warnings. The builder uses PyMuPDF when available and falls back to Poppler text coordinates when PyMuPDF cannot be imported.

Read the result and ledger; do not treat extraction as a completed answer. Follow the task's actual question, required artifact names and output contract. Add requested answers or editable files while preserving every required field and type. Keep case identifiers, sources, evidence locations, status, uncertainty and change records. Use `/app/work` for intermediate files and `/app/output` for final deliverables.

## Resolve layout and scientific details

The figure output links a raster and its caption when each has a single nearby match on the same page. Check the caption anchor and the raster bounding box together. Inspect the rendered page for unresolved matches, panels, and vector artwork.

- **Reading order:** Render pages at column transitions and inspect the first and last block in each column. Treat full-width titles, figures, tables, footnotes, headers and footers as separate regions. Keep the original block IDs when ordering changes. Do not join unrelated column tails or silently repair broken words across pages.
- **Tables:** Check each page's table caption, header, units, row/column assignment, empty cells and footnotes against the rendered page. Join adjacent pages only when the table number or continuation label, compatible headers and page sequence support the match. Preserve physical fragments and their own coordinates after joining. Distinguish a blank cell, a dash and a missing value.
- **Figures and formulas:** Keep figure regions, captions, panels and equations as structural elements with page anchors. Verify formula signs, subscripts, superscripts and Greek letters visually before using them as facts. If asked to reproduce a numeric figure, extract the plotted values, units and conditions from source text or tables, write reproducible plotting code, and compare the rendered result with the original figure. Never invent values from a caption or redraw unsupported data.
- **Scans and mixed pages:** A page with selectable text can still contain scanned regions. Review image coverage and native text by region. Use the OCR or page-render tools named in `environment/resources.yaml` when available. Mark OCR or visual transcription as such and recheck decimals, minus signs, units and labels against the rendered source. If OCR is unavailable or unclear, retain the native text and mark only the unresolved page boxes for review.
- **Evidence:** Link each material statement to the smallest useful source block, table cell, figure or equation. Record source filename, physical page, stable block ID and PDF-point bounding box where available. Use short exact quotations only when they help distinguish the evidence. Do not cite a whole paper for a value found in one table cell.

## Validate and finish

After editing the result, check the declared artifacts and required fields again:

~~~sh
python /skills/weekly-skill/scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/work/contract-validation.json
python /skills/weekly-skill/scripts/case_gate.py /input/case.json --result /app/output/result.json
~~~

If the contract names additional artifacts, pass each required relative path with `--artifact PATH` to `case_gate.py`. Reopen every declared file and inspect representative source pages, all conclusion-bearing values and symbols, table continuation boundaries, figure captions and unresolved scan regions. Correct errors and rerun validation after the final edit.

Use the status values and enums required by the case. Report `partial` or the contract's equivalent when a material region is unreadable, a requested artifact is missing, or a critical formula/table cell remains unverified. State the exact page and box and the next manual check. Never claim complete coverage from a successful script exit alone. Do not include prewritten answers for the platform's fixed cases in this Skill.
