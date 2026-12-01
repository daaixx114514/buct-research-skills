# Output contract and local example

## Case-driven output

Treat `/input/case.json.output_contract` and `/input/task.md` as authoritative. Preserve every required key, value type and enum. Keep `case_id`, source identifiers, requested answer fields, evidence, status, uncertainties and change records. Do not replace structured output with a prose-only report.

The parser's primary artifacts are `/app/output/result.json`, `document-structure.json` and `validation.json`; the detailed coordinate ledger is `/app/work/layout-ledger.json`. If a case names another editable artifact, create it at the exact required relative path under `/app/output` and validate that it exists.

## Minimal synthetic example

From an environment where PyMuPDF is installed:

~~~sh
python /skills/weekly-skill/examples/make_demo.py /app/work/sample.pdf
python /skills/weekly-skill/scripts/build_result.py /skills/weekly-skill/examples/case.json /app/work/sample.pdf --input-root /app/work --work-root /app/work --output-root /app/output --tables
python /skills/weekly-skill/scripts/contract_tools.py verify /skills/weekly-skill/examples/case.json /app/output/result.json --input-root /app/work --output-root /app/output --report /app/work/contract-validation.json
~~~

The generated fixture is synthetic and is not an official case. It contains a two-column page, a vector table, an equation and a small plotted figure. The plotted points come from the same synthetic table values (10, 7 and 5 mg/L at 0, 5 and 10 minutes). The parser should preserve the table/caption and page geometry; the original page and a block-box overlay can be compared during local verification.

## Evidence fields

Each text block should retain a stable block ID, one-based physical page, PDF-point bounding box, kind and exact extracted text. Evidence should link back to these block IDs. Tables should preserve page fragments, headers, rows, units and cell coordinates; unresolved values remain explicitly unresolved. Figures and formulas remain candidates until their regions and labels have been visually checked.
