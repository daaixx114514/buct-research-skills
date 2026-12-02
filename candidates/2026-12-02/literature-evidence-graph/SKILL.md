---
name: literature-evidence-graph
description: "Build and validate contract-complete directed literature graphs with evidence per entity/edge, conservative alias decisions and reproducible queries."
---

# 文献知识图谱构建

## 快速开始

先用示例确认有向路径、证据链接和交换文件。 见[最小可运行示例](references/output-contract.md#最小可运行示例)。

先读 `/input/case.json`、`task.md` 和语料，以实际 `output_contract` 为准。立即写早期结果：

```bash
python scripts/contract_tools.py scaffold /input/case.json --input-root /input --out /app/output/result.json
```

随后填充 `entities`（或 `nodes`）、`edges`、`aliases`、`queries`、`claims`、`evidence`、`coverage`。终检并导出可编辑图：

```bash
python scripts/audit_graph.py /app/output/result.json --graphml /app/output/graph.graphml --report /app/output/graph-audit.json
python scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/output/contract-validation.json
```

## 建图规则

1. 从题目查询反推最小实体类型与有向关系，不先造庞大本体。每篇来源记录文件、题名、版本和 DOI（若有）；段落、图表和补充材料使用稳定定位。
2. 实体保留原始提及、规范名、类型、别名和证据。只在正式标识或上下文明示全称/缩写时 merge；条件、版本、亚型、材料牌号或数据集划分改变就 keep_separate/do_not_merge。每个 alias 记录 decision 和 basis。
3. 边保留 source、relation、target、direction、conditions、数值/单位、极性、确定性和最短支持摘录。否定关系不覆盖正向边；跨论文冲突保留各自条件。共现不能自动变成作用关系。
4. 至少给三条可复现查询，写 question、result/answer、node/edge IDs 与约束。多跳路径只能作为查询解释，不升级为直接实验边。无命中时记录检查过的类型、方向和条件。
5. 抽查跨论文合并、否定边、条件敏感边和每条查询路径。导出会重读 GraphML，检查方向、标识、条件和证据。打开已有导出用 `--verify-graphml /app/output/graph.graphml`，可配合 `--path SOURCE TARGET --relation RELATION --conditions '{"humidity": 30}'` 复跑条件查询。按题目把查询结果写入 `result.json`。

字段约束见 [references/output-contract.md](references/output-contract.md)。存在悬空边、无证据实体/边、别名无理由或查询引用未知边时不得标 complete。
