---
name: literature-evidence-graph
description: "Build and validate contract-complete directed literature graphs with evidence per entity/edge, conservative alias decisions and reproducible queries."
---

# 文献知识图谱构建

## 快速开始

从语料清单识别每篇独立论文。读原始比较句时先画出胜方→比较对象，在这条边中保留终点、组别、样品批次、条件和来源。若采用 lower_than、高于等谓词，就依谓词的字面方向定端点。读到跨篇相反结果时先按这些字段查询，条件不同的结果可以同时成立。原文中的推测与报告的观测分开建边。

先读 `/input/case.json`、`task.md` 和语料，以实际 `output_contract` 为准。立即写早期结果：

```bash
python scripts/contract_tools.py scaffold /input/case.json --input-root /input --out /app/output/result.json
```

随后填充 `entities`（或 `nodes`）、`edges`、`aliases`、`queries`、`claims`、`evidence`、`coverage`。终检并导出可编辑图：

```bash
python scripts/audit_graph.py /app/output/result.json --graphml /app/output/graph.graphml --report /app/output/graph-audit.json --query-report /app/output/query-results.json
python scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/output/contract-validation.json
```

## 建图规则

1. 从题目查询反推最小实体类型与有向关系，不先造庞大本体。每篇来源记录文件、题名、版本和 DOI（若有）；段落、图表和补充材料使用稳定定位。
2. 实体保留原始提及、规范名、类型、别名和证据。只在正式标识或上下文明示全称/缩写时 merge；条件、版本、亚型、材料牌号或数据集划分改变就 keep_separate/do_not_merge。每个 alias 记录 decision 和 basis。
3. 边保留 source、relation、target、direction、conditions、数值/单位、极性、确定性和最短支持摘录。否定关系不覆盖正向边；跨论文冲突保留各自条件。共现不能自动变成作用关系。
4. 至少把三个科学问题写成可执行的 `queries[].selector`。其形状是单层字段到目标值的 AND 映射，可按点号读取嵌套信息。例如 `{"source":"specimen-7","relation":"outperforms","conditions.atmosphere":"dry"}`。键、值和节点 ID 都取自本图，布尔值和数值保留类型。脚本实际执行过滤并输出命中边、端点、证据 ID 及零命中。由返回值撰写答案；若已写 `edge_ids`，脚本逐项比对。没有对应条件时记录该条件下缺少图内证据。跨篇同义词核查和多跳推理可另作查询，并分别记录来源和推理步骤。路径回放另见[示例](references/output-contract.md#最小可运行示例)。
5. 抽查跨论文合并、否定边、条件敏感边和每条查询路径。GraphML 是交换产物，`result.json` 才是评分合同。

字段约束见 [references/output-contract.md](references/output-contract.md)。存在悬空边、无证据实体/边、别名无理由或查询引用未知边时不得标 complete。
