# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/notes_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

在 `notes.md` 找到 `7.2 min`，在 `result.json` 追到 `paper.txt` 第一行。核对 `condition A` 同时出现在结论和证据里。

## 字段和验收

Preserve every key and type declared by `case.json.output_contract`.

- Common keys: `case_id`, `case_identifiers`, `paper_card`, `summary`, `sections`, `knowledge_points`, `anchors`, `findings`, `coverage`, `status`, `uncertainties`.
- The paper card explicitly covers title, authors, year, question, data, methods, conditions, main findings, limitations and conclusions; use `not_reported` only after searching relevant sections.
- Section order is unique and 1-based. Every material knowledge point links to a fine-grained anchor with source, locator and short quote.
- Calculated values remain distinguishable from author-reported values. Conflicts need two independently located records.
- Keep a valid early `result.json`, source hashes and `change_records`; run notes and contract audits before delivery.
