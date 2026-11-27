---
name: bilingual-paper-alignment
description: "Translate scientific papers into contract-complete aligned segments with terminology control and audits of numbers, units, formulas, citations and references."
---

# 文献翻译

## 快速开始

先运行最小示例确认逐段交付格式。 见[最小可运行示例](references/output-contract.md#最小可运行示例)。

先读 `/input/case.json`、`task.md` 和可用资源，以实际 `output_contract` 为准。把源文整理成段落文本或 JSON 后执行：

```bash
python scripts/contract_tools.py scaffold /input/case.json --input-root /input --out /app/output/result.json
python scripts/translation_workbench.py prepare /input/source.txt /app/work/aligned.json
```

在 `target[].text` 中逐段翻译，在 `glossary` 记录 `source`、`target`、可选 `disallowed`，不改段落 ID 或顺序。然后执行：

```bash
python scripts/translation_workbench.py finalize /input/case.json /app/work/aligned.json --input-root /input --output-root /app/output
```

它会先保存合同完整的早期 `result.json`，再生成译文、段落对齐、术语、证据、覆盖率与两层审计。

## 翻译规则

1. 先锁定任务范围、源/目标语言和用途。标题、摘要、正文、指定图表标题/脚注按原顺序分段，附物理页、章节或稳定段首定位。参考文献题名和期刊名通常保留原样，除非题面另有要求。
2. 术语表按对象和 sense 锁定译法，材料牌号、基因/蛋白、设备、统计量、缩写首次全称和版本保持一致。合法的多译名必须说明适用上下文。
3. 保留数字、符号、单位、公式、引用和图表编号；尤其复核否定、比较对象、respectively、only、unless、显著性和因果范围。格式变化若触发审计，回查对应 ID 后再判定，而不是关闭检查。
4. 每段输出 `segment_id/source/translation/status/protected_tokens/glossary_terms/basis/source_locator`。歧义进入 `uncertainties`，不悄悄补成确定事实。
5. 最终同时提供可编辑译文与结构化 `result.json`；证据层保存原文，不把译文反向当证据。

合同字段见 [references/output-contract.md](references/output-contract.md)。若直接编辑过结果，追加执行：

```bash
python scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/output/contract-validation.json
```

存在漏段、顺序漂移、受保护标记差异或未解决术语时保持 partial，修复并重跑到审计清洁。
