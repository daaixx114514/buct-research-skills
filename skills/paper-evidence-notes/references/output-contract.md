# Output contract checklist

Preserve every key and type declared by `case.json.output_contract`.

- Common keys: `case_id`, `case_identifiers`, `paper_card`, `summary`, `sections`, `knowledge_points`, `anchors`, `findings`, `coverage`, `status`, `uncertainties`.
- The paper card explicitly covers title, authors, year, question, data, methods, conditions, main findings, limitations and conclusions; use `not_reported` only after searching relevant sections.
- Section order is unique and 1-based. Every material knowledge point links to a fine-grained anchor with source, locator and short quote.
- Calculated values remain distinguishable from author-reported values. Conflicts need two independently located records.
- Keep a valid early `result.json`, source hashes and `change_records`; run notes and contract audits before delivery.
