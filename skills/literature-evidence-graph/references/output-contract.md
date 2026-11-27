# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/audit_graph.py examples/input.json --graphml demo-output/graph.graphml --report demo-output/graph-audit.json --path a c --hops 2
```

报告应找到 `ab → bc`，两条边分别指向独立短引。把查询换成 `--path c a --hops 2` 后应无路径。

## 字段和验收

Preserve every key and type declared by `case.json.output_contract`.

- Common keys: `case_id`, `case_identifiers`, `entities`, `edges`, `aliases`, `queries`, `claims`, `evidence`, `coverage`, `status`, `uncertainties`.
- Each entity and directed edge has a stable ID and evidence. Edges retain conditions, polarity/certainty when relevant, source, target and relation.
- Alias records need `alias`, `canonical`, `decision` and `basis`; rejected merges are first-class records, not silent omissions.
- Provide at least three reproducible queries with questions, answers/results and referenced edge IDs. Do not present multi-hop inference as a direct experimental edge.
- Keep a valid early `result.json`, source hashes and `change_records`; run graph and contract audits before delivery.
