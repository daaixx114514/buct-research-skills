# Output contract checklist

Preserve every key and type declared by `case.json.output_contract`.

- Common keys: `case_id`, `case_identifiers`, `translation_result`, `translated_segments`, `glossary`, `findings`, `evidence`, `coverage`, `status`, `uncertainties`.
- Each translated segment keeps `segment_id`, exact source, translation, status, protected tokens, used glossary terms, basis and source locator.
- Translation is not complete while segment IDs are missing or reordered, protected tokens drift, a required term is absent, or negation/comparison scope remains unresolved.
- Keep a valid early `result.json`, source hashes and `change_records`. Run both alignment and contract audits before delivery.
