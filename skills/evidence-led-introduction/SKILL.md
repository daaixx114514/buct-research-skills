---
name: evidence-led-introduction
description: "Write a complete introduction and related work from source-linked claims, shared-axis comparisons, bounded research gaps and contributions tied to manuscript evidence."
---

# 引言与相关工作写作

## 形成四部分成稿

读 `/input/case.json`、作者稿和所给文献，先保存早期 `result.json`。将完整草稿整理为：

```json
{"title":"...","background":"...","related_work":"...","research_gap":"...","contributions":"...","evidence":[{"id":"E1","source":"paper-a.md","locator":"Methods P3","excerpt":"...","text_path":"paper-a.md"}],"claims":[{"id":"C1","section":"related_work","statement":"...","status":"supported","evidence_ids":["E1"],"source_ids":["paper-a.md"]},{"id":"G1","section":"research_gap","statement":"...","status":"inference","evidence_ids":["E1"],"depends_on":["C1"],"scope":"the supplied studies under dry conditions","reason":"comparison-bounded inference"}],"comparison_matrix":[{"id":"R1","group":"route","route":"method A","object":"sample X","conditions":["dry"],"limitation":"no humidity gradient","evidence_ids":["E1"],"claim_ids":["C1"]}]}
```

执行：

```bash
python scripts/introduction_workbench.py finalize /input/case.json /app/work/introduction.json --input-root /input --output-root /app/output
```

输出包括完整 `introduction.md`、`claim-evidence-map.json`、`comparison-matrix.tsv`、`intro-audit.json` 和合同完整的 `result.json`。

## 论证规则

1. 背景具体到研究对象、任务和重要条件；相关工作按问题或方法路线分组，并在共享轴上比较对象、假设、数据、结果、条件和局限。
2. 每条外部实质性论断绑定最接近的来源、定位和短引。数字、显著性、方法名称和适用范围不从摘要或主题相似自行推断。
3. 空白使用“目标场景 → 已有覆盖 → 未解决约束”的链，`depends_on` 指向比较论断，并用 `scope` 将结论限定在所给材料和条件内。
4. 贡献逐项对应作者稿中的方法、数据、图表或结果。其证据标记 `source_kind: manuscript|author_material`，贡献标记 `work_status: completed|planned`，不得把计划写成已验证结果。
5. 四部分必须为可发表的连贯成稿，而非提纲；同时保留比较表和论断—证据表供复核。

合同规则见 [references/output-contract.md](references/output-contract.md)。缺节、无证据的外部论断、无比较依赖的空白或无稿内证据的贡献都不得标记成功。
