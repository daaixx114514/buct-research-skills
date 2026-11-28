---
name: evidence-led-introduction
description: "Write a complete introduction and related work from source-linked claims, shared-axis comparisons, bounded research gaps and contributions tied to manuscript evidence."
---

# 引言与相关工作写作

## 快速开始

先读合同、作者稿和文献，在同一张比较表中区分“可直接比较的测量量”和“只能并列说明的设计差异”。先为每项外部工作分配稿内引文标记，再写相关工作；比较统计量、分母、时段或条件不同时，只写材料支持的差异。作者稿中的已完成工作靠图、表或方法位置落地。

```bash
python scripts/introduction_workbench.py scaffold /input/case.json
```

执行：

```bash
python scripts/introduction_workbench.py finalize /input/case.json /app/work/introduction.json --input-root /input --output-root /app/output
```

输出包括完整 `introduction.md`、`claim-evidence-map.json`、`comparison-matrix.tsv`、`intro-audit.json` 和合同完整的 `result.json`。

稿件使用编号制时为每个引用补一条 `references` 记录，例如 `{"label":"1","entry":"Author (year). Title as supplied.","evidence_ids":["E1"]}`，正文写 `[1]` 或 `[1,2]`。作者年份制可沿用其原始标记。用输入文件真实提供的元数据；多项来源即使来自同一 TSV，也按其中的行区分。作者稿位置可直接写图表号。将影响比较或空白判断的证据不足写入 `uncertainties`，注明缺什么、影响哪一结论；证据为空时，先完成作者稿可支撑的部分。示例与接口见[最小可运行示例](references/output-contract.md#最小可运行示例)。

## 论证规则

1. 背景具体到研究对象、任务和重要条件；相关工作按问题或方法路线分组，并在共享轴上比较对象、假设、数据、结果、条件和局限。
2. 每条外部实质性论断绑定最接近的来源、定位和短引。数字、显著性、方法名称和适用范围不从摘要或主题相似自行推断。
3. 空白使用“目标场景 → 已有覆盖 → 未解决约束”的链，`depends_on` 指向比较论断，并用 `scope` 将结论限定在所给材料和条件内。
4. 贡献逐项对应作者稿中的方法、数据、图表或结果。其证据标记 `source_kind: manuscript|author_material`，贡献标记 `work_status: completed|planned`，不得把计划写成已验证结果。
5. 四部分必须为可发表的连贯成稿，而非提纲；同时保留比较表和论断—证据表供复核。

合同规则见 [references/output-contract.md](references/output-contract.md)。缺节、无证据的外部论断、无比较依赖的空白或无稿内证据的贡献都不得标记成功。
