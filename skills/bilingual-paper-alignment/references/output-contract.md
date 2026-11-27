# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/translation_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

打开 `translation.md`。句子仍写“未检测到升高”，并保留 `5 mg/L` 与 `[2]`。再核对 `translation-audit.json` 中没有数值、单位和引用差异。

## 字段和验收

Preserve every key and type declared by `case.json.output_contract`.

- Common keys: `case_id`, `case_identifiers`, `translation_result`, `translated_segments`, `glossary`, `findings`, `evidence`, `coverage`, `status`, `uncertainties`.
- Each translated segment keeps `segment_id`, exact source, translation, status, protected tokens, used glossary terms, basis and source locator.
- Translation is not complete while segment IDs are missing or reordered, protected tokens drift, a required term is absent, or negation/comparison scope remains unresolved.
- Keep a valid early `result.json`, source hashes and `change_records`. Run both alignment and contract audits before delivery.
