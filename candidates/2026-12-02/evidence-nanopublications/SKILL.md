---
name: evidence-nanopublications
description: "Use when a research task asks for nanopublications, atomic claims, or a machine-readable claim–evidence ledger from supplied papers, figures, or tables. Export each supported claim with its qualifiers and source provenance."
---

# Nanopublication

## 快速开始

在赛题环境先读 `/input/case.json` 和题面，从 Skill 目录运行以下命令，保留原始 `case_id` 与 `output_contract` 字段。使用 Python 3.9+，无需联网。

```bash
python scripts/nanopub_workbench.py scaffold /input/case.json
```

从每篇材料的结果表、图注和结果段逐一读出可独立判真的变化，随读随写入 `/app/work/atomic.json`。同一行可以给出两个独立终点。给每个终点留下数值单位、方向、分组、条件与对应的源句。讨论中的理由另列，保留假设语气。最后回到问题核对尚未覆盖的结果、解释和缺失资料。

账本形状为 `{"records":[...],"uncertainties":[]}`。每条填 `id, subject, predicate, object, statement, conditions, atomicity, evidence, confidence`。前四个科学陈述字段用原义明确的短文本；带单位的测量也可写 `"object":{"value":2.6,"unit":"mm"}`。证据给输入内真实 `source.path`、`source.title`、原文 `excerpt`、原位置 `locator` 与 `support`。使用[实际词表与字段枚举](references/schema-and-vocabulary.md#记录字段)，如 `has_value` 与 `increases`，confidence.level 取 direct/supported/inference/conflict。遇到缺项就在账本的 uncertainties 记录未报告的内容。[最小示例](references/schema-and-vocabulary.md#最小可运行示例)可独立运行。

## 选取和拆分断言

1. 对照题目先找结果段、表格或图面板，再找对应的方法和样本范围。先覆盖题目指定的发现、限制和相反结果。元数据取自实际输入。
2. 用“其中一半是否可以单独为假”判断是否拆句。一句话报告了两个结果，就分别记录。把主语、比较组、数值单位、时间和条件留在各自记录里。将推论单列并写出推导依据。
3. 逐条找最短足够的原文片段，标注页、段、表格行列或图面板。确认片段支持断言的方向、否定、条件和语气。例如，原文报告“未检出差异”时，记录这一检测结果。需要选谓词、处理冲突或核对图表时，查[字段和边界例子](references/schema-and-vocabulary.md)。

## 导出并核对

```bash
python scripts/nanopub_workbench.py finalize /input/case.json /app/work/atomic.json --input-root /input --output-root /app/output
```

查看 `qa-report.json` 中的错误、警告和导出条数。JATS 证据填原始 XML 的 `source.path`、`paragraph_id` 和一致的 `locator`，例如 `paragraph results-3`。脚本在指定段落中匹配短引，并保留段内的斜体等标记所包裹的文字。逐条确认科学含义，修订账本后重跑，按本案例的字段和类型核对 `result.json`。部分可核实时保留通过的记录，在不确定项写明缺少的材料或无法定位的结论。

打开完整记录 JSON，任选一条，用 `nanopub_iri` 找到 TriG 的 head，再循 assertion、provenance、pubinfo 读回陈述、来源和本地记录 ID。JSON-LD 的同一 @id 可用于连接整条记录。最后按实际合同同步 `result.json` 和所需产物。单独导出已有账本时可用 `scripts/nanopub.py`。
