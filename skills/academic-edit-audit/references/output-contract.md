# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/edit_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

查看 `polished.md`、`revision-log.md` 和 `edit-audit.json`。冠词修订可通过。将 `may` 改成 `will`，再运行时应出现结论强度告警。

## 字段和验收

- Preserve `case_id` and every runtime `output_contract` key. Write an early `result.json` before opening the edit manifest.
- Deliver the complete `polished_text`, accepted `changes`, `rejected_changes`, terminology, abbreviation definitions and sentence-level protection evidence.
- Each changed segment records locator, original, edited text, edit type and a specific reason. Split/merge operations keep all source IDs.
- A successful result has no number, unit, citation, formula, cross-reference, negation, direction or claim-strength drift.
- Keep editable `polished.md`, `revision-log.md` and `edit-audit.json`; report unresolved author decisions under uncertainties.
