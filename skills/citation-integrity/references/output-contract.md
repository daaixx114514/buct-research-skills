# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/citation_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

可编辑稿件中的三个引用按顺序为 `[1]`、`[2]`、`[1]`。第一条和第三条同指 A，书目应只有 A、B 两条，映射用 `citation-map.json` 核对。

## 字段和验收

- Preserve `case_id` and every runtime `output_contract` key; save the scaffold before reading the citation manifest.
- `deliverable` points to an editable synchronized manuscript and bibliography. `evidence_map` links each marker/claim to stable record IDs and locations.
- `change_log` records insertions, deletions, renumbering and every merge/keep-separate/pending decision. `preserved_facts` snapshots supplied identifiers and publication fields.
- Only explicit merge decisions collapse records. First-mention numbering must be contiguous and identical in body, structured bibliography and rendered list.
- Keep `manuscript-cited.md`, `bibliography.md`, `references.bib`, `bibliography.json`, `citation-map.json` and `dedup-report.json`; unresolved markers or candidates remain uncertainties.
