# PDF Layout Evidence

An agent Skill for reading scientific PDFs with page-level evidence. It combines coordinate-aware extraction with a review workflow for columns, tables, figures, formulas and scanned regions. It is designed to help answer a case task from the actual supplied PDF, not to substitute a prepared answer for reading the source.

## Install and use

Install the contents of this directory as the `pdf-layout-evidence` Skill. The platform runtime places it at `/skills/weekly-skill`. Read `SKILL.md`, then inspect `/input/task.md`, `/input/case.json`, the real input files and the declared resources before parsing.

The parser requires Python 3.9 or newer. PyMuPDF 1.25.x is the primary backend; Poppler `pdftotext -bbox-layout` is an optional text-coordinate fallback. Table detection and OCR depend on PyMuPDF and the runtime's available OCR language data. No network access is required by the parser itself.

~~~sh
python /skills/weekly-skill/scripts/case_gate.py /input/case.json
python /skills/weekly-skill/scripts/contract_tools.py inspect /input/case.json --input-root /input
python /skills/weekly-skill/scripts/build_result.py /input/case.json /input/<actual-paper-filename>.pdf --input-root /input --work-root /app/work --output-root /app/output --tables
python /skills/weekly-skill/scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/work/contract-validation.json
~~~

The parser produces `result.json`, `document-structure.json` and `validation.json` under `/app/output`. It keeps intermediate page geometry in `/app/work/layout-ledger.json`. Agents must still answer the requested questions, create any case-specific deliverables and visually verify source regions before declaring completion.

## Demonstration

`examples/make_demo.py` generates a small synthetic two-column PDF. It is illustrative only and contains no official evaluation answers. The corresponding `examples/case.json` shows a minimal contract. See `examples/example_call.md` for the full invocation.

## Limits and recovery

- Text extraction and bounding boxes do not establish scientific meaning.
- Automatic heading and formula classification is heuristic; visually review consequential items.
- OCR requires an installed Tesseract integration and matching language data. Missing OCR must be reported with page coordinates; do not guess.
- Poppler fallback does not recover table or image geometry. Use a rendered page and preserve unresolved areas.
- Encrypted or malformed PDFs may stop extraction. Preserve the case contract and explain the failure instead of returning invented content.
- A mixed article or journal page may contain material outside the task's requested scope. Keep it traceable in the ledger and limit the answer to the requested source range.

The local verification script and fixture outputs live outside this Skill directory and are not included in a platform submission.
