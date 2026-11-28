---
name: evidence-led-introduction
description: "Write a complete introduction and related work from source-linked claims, shared-axis comparisons, bounded research gaps and contributions tied to manuscript evidence."
---

# 引言与相关工作写作

## 快速开始

先运行示例看相关工作、研究空白和稿内贡献如何逐条对应。 见[最小可运行示例](references/output-contract.md#最小可运行示例)。

先读合同、作者稿和所给文献。先落盘，再按完整示例填写四部分成稿、证据、比较矩阵和依赖关系。比较轴先从实际材料里找，再确认适用条件是否可比。

```bash
S=/skills/weekly-skill
python3 $S/scripts/introduction_workbench.py scaffold /input/case.json
```

读材料：列出 `/input` 下除 case.json、task.md 外的每个文件，逐个打开。PDF 用 `pdftotext -layout file.pdf /app/work/file.txt` 抽文本，扫描页另用渲染图回看；把抽出的 `.txt` 路径写进证据的 `text_path`，`source` 保留原文件名，`locator` 写页码或节号。每份文献在正文中至少出现一次，或在 `uncertainties` 说明为何不用（重复、不相关、无法读取）。

草稿写到 `/app/work/introduction.json`（结构同 `examples/input.json`），不要放进 `/input` 或 `/app/output`。执行：

```bash
python3 $S/scripts/introduction_workbench.py finalize /input/case.json /app/work/introduction.json --input-root /input --output-root /app/output
```

输出包括完整 `introduction.md`、`claim-evidence-map.json`、`comparison-matrix.tsv`、`intro-audit.json` 和合同完整的 `result.json`。审计报错时按 `intro-audit.json` 的 `errors` 改草稿后再跑一次；`uncited_materials` 列出的文件要补引用或写明排除理由。脚本异常时也会先写出 `introduction.md` 和 `result.json`，不要留空交付。

## 论证规则

1. 背景具体到研究对象、任务和重要条件；相关工作按问题或方法路线分组，并在共享轴上比较对象、假设、数据、结果、条件和局限。
2. 每条外部实质性论断绑定最接近的来源、定位和短引。数字、显著性、方法名称和适用范围不从摘要或主题相似自行推断。
3. 空白使用“目标场景 → 已有覆盖 → 未解决约束”的链，`depends_on` 指向比较论断，并用 `scope` 将结论限定在所给材料和条件内。
4. 贡献逐项对应作者稿中的方法、数据、图表或结果。其证据标记 `source_kind: manuscript|author_material`，贡献标记 `work_status: completed|planned`，不得把计划写成已验证结果。
5. 四部分必须为可发表的连贯成稿，而非提纲；同时保留比较表和论断—证据表供复核。
6. 引用沿用作者稿或任务指定的格式（编号制或作者–年份制）；作者、年份、题名只取材料中真实给出的元数据，缺项写入 `uncertainties`，不补造 DOI 或期刊名。

合同规则见 [references/output-contract.md](references/output-contract.md)。缺节、无证据的外部论断、无比较依赖的空白或无稿内证据的贡献都不得标记成功。
