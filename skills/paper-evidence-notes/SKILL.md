---
name: paper-evidence-notes
description: "Build contract-complete, section-aligned paper cards and searchable notes with fine-grained evidence anchors, conditions and conflict handling."
---

# 文献总结与结构化笔记

## 快速开始

先用示例看一条结论如何回到原文。 见[最小可运行示例](references/output-contract.md#最小可运行示例)。

先读 `/input/case.json`、`task.md` 和材料，以实际 `output_contract` 为准。立即创建可持续更新的结果：

```bash
python scripts/notes_workbench.py scaffold /input/case.json --input-root /input --out /app/output/result.json
```

直接在 `/app/output/result.json` 中填写 paper card、summary、sections、knowledge_points、anchors、findings 和 coverage；随后执行：

```bash
python scripts/notes_workbench.py finalize /input/case.json /app/output/result.json --input-root /input --output-root /app/output
```

命令输出结构化结果、可浏览 `notes.md`、证据审计和合同审计。

## 阅读与记录规则

1. 恢复论文真实骨架和任务问题。摘要用于导航；方法参数、定量结果与限制回到正文、图表和补充材料核对。综述或理论论文沿作者真实论证结构记录。
2. Paper card 明确标题、作者、年份、研究问题、数据、方法、条件、主发现、限制和结论。确实未报告才写 `not_reported`，不能以空串逃过检查。
3. 每个实质知识点链接细粒度 anchor：来源、页/节/图表/行列定位和最短支持摘录。数值同时记录指标、值、单位、样本/条件、误差类型和基线。计算值写公式与输入并标 inference。
4. 保持 supported、inference、conflict、missing、not_reported 的区别。冲突项需两条独立定位证据及影响说明；作者解释与实测结果不可混成同一层。
5. 节顺序唯一且 1-based，关键点可检索；回答用户问题时给直接结论并链接最贴近的 anchor，而非只给全篇摘要。

合同字段见 [references/output-contract.md](references/output-contract.md)。若结果继续编辑，终检：

```bash
python scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/output/contract-validation.json
```

只有问题覆盖、关键章节和数值均有可回查证据时才标 complete；其余具体缺口进入 `uncertainties`。
