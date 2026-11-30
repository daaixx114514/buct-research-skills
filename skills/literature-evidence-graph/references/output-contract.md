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

## 实际执行精确边查询

把查询另存为 JSON 数组，每项提供唯一 `id`、`question`、`filters`。过滤键可用 `source`、`target`、`relation`、`polarity`、`source_id` 和 `conditions`。条件采用原图中的精确键与标量值。多跳用 `audit_graph.py --path SOURCE TARGET [--relation RELATION] [--hops N]`。把所执行命令与查询结果保留供复验。

```bash
python scripts/audit_graph.py examples/input.json --queries examples/queries.json --query-report demo-output/query-results.json --out-result demo-output/result.json --graphml demo-output/graph.graphml
```

示例预期前两条分别命中 `ab` 和 `bc`，第三条反向查询有记录且无命中。命中项返回节点和边 ID、边条件及证据。若使用 `--input-root` 并提供 `corpus-manifest.json` 的 `sources[]`（含 `source_id`、文本文件 `path`、可选 `paragraph_id`），还可校验短引归属。其他索引、PDF 或图表须回查实际源位置。筛选结果表达当前图谱支持范围；条件缺失不能认作匹配。

设计参考借鉴保留短引、记录来源分歧和显式弃权。查询语义由本题的结构化输入和有向边决定。 [SciWay evidence-graph](https://github.com/SciWay-platform/evidence-graph/blob/91e167d0649b9e540d95fad7e63d01a0233b6b7a/README.md)


来源账本的 corpus-manifest.json 可声明 source_id 与真实原件 path。JATS 使用 paragraph_id 定位一段，合法的行内标签按原文展平。出现同文不同段错误、找不到的来源或不唯一的段 ID 时，审计会记录确切原因。
