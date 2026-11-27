# Output contract checklist

Preserve every key and type declared by `case.json.output_contract`; never substitute a prose report for `result.json`.

- Common reading-task keys: `case_id`, `case_identifiers`, `sections`, `text_blocks`, `tables`, `figures`, `formulas`, `claims`, `evidence`, `coverage`, `status`, `uncertainties`.
- Every extracted block needs a 1-based physical page, stable ID, PDF-point bounding box, kind and text.
- A table needs page geometry, headers, rows and unresolved cells; a formula or figure candidate needs a visual-review status until checked.
- Keep `result.json` valid after every phase. Record source hashes and `change_records`; do not use machine-absolute paths as evidence locators.
- Run `contract_tools.py verify` last and inspect warnings rather than treating an empty list as success.
