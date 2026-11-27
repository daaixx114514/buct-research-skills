# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/introduction_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

`introduction.md` 包含四部分。`claim-evidence-map.json` 中 G1 指向比较论断 R1，K1 指向作者稿。删除 G1 的依赖后，审计应报出缺失项。

## 字段和验收

- Preserve `case_id` and all runtime `output_contract` keys; save an early `result.json` before reading the draft.
- `deliverable` contains the full background, related work, gap and contributions text, not just a filename or outline.
- `evidence_map` links every substantive claim to source, locator and short excerpt. `change_log` records composition and review actions; `preserved_facts` retains the cited source facts.
- Every gap has evidence, explicit scope and dependencies on comparison claims. Every contribution has manuscript evidence and completed/planned status.
- Keep editable `introduction.md`, `claim-evidence-map.json`, `comparison-matrix.tsv` and `intro-audit.json`; unsupported claims keep the result partial.
