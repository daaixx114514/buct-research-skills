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

阅读材料，把断言账本存为 `/app/work/atomic.json`。首次使用可先跑[最小示例](references/schema-and-vocabulary.md#最小可运行示例)。

## 选取和拆分断言

1. 对照题目先找结果段、表格或图面板，再找对应的方法和样本范围。先覆盖题目指定的发现、限制和相反结果。元数据取自实际输入。
2. 用“其中一半是否可以单独为假”判断是否拆句。一句话报告了两个结果，就分别记录。把主语、比较组、数值单位、时间和条件留在各自记录里。将推论单列并写出推导依据。
3. 逐条找最短足够的原文片段，标注页、段、表格行列或图面板。确认片段支持断言的方向、否定、条件和语气。例如，原文报告“未检出差异”时，记录这一检测结果。需要选谓词、处理冲突或核对图表时，查[字段和边界例子](references/schema-and-vocabulary.md)。

## 导出并核对

```bash
python scripts/nanopub_workbench.py finalize /input/case.json /app/work/atomic.json --input-root /input --output-root /app/output
```

查看 `qa-report.json` 中的错误、警告和导出条数。脚本能检查短引是否出现在文本中，逐条确认科学含义仍由 Agent 完成。修订账本后重跑，并按本案例的字段和类型核对 `result.json`。部分可核实时保留通过的记录，在不确定项写明缺少的材料或无法定位的结论。

交付包含 `result.json`、完整记录 JSON、四层具名图 TriG 和 JSON-LD 索引。按题面提供必需文件，并核对引用的文件真实存在。单独导出已有账本时可用 `scripts/nanopub.py`。
