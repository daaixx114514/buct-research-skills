# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python examples/make_demo.py demo-work/sample.pdf
python scripts/build_result.py examples/case.json demo-work/sample.pdf --input-root demo-work --work-root demo-work --output-root demo-output --tables
```

查看 `result.json` 的 Results 和两栏文本。左栏 A 应在右栏 B 之前。两处读数必须各自保留物理页与证据定位。生成示例需要 PyMuPDF。

## 字段和验收

Preserve every key and type declared by `case.json.output_contract`; never substitute a prose report for `result.json`.

- Common reading-task keys: `case_id`, `case_identifiers`, `sections`, `text_blocks`, `tables`, `figures`, `formulas`, `claims`, `evidence`, `coverage`, `status`, `uncertainties`.
- Every extracted block needs a 1-based physical page, stable ID, PDF-point bounding box, kind and text.
- A table needs page geometry, headers, rows and unresolved cells; a formula or figure candidate needs a visual-review status until checked.
- Keep `result.json` valid after every phase. Record source hashes and `change_records`; do not use machine-absolute paths as evidence locators.
- Run `contract_tools.py verify` last and inspect warnings rather than treating an empty list as success.
