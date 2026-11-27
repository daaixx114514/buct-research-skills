---
name: academic-edit-audit
description: "Polish academic prose into a complete editable manuscript with sentence-level change reasons and guards for facts, hedging, negation, directions, numbers, units and citations."
---

# 学术语言润色

## 直接产出并审计

先读 `/input/case.json`、题面和全部指定稿件。立即保存合同字段齐全的早期结果，再把段句整理为：

```json
{"source":[{"id":"S1","text":"At 25 °C, signal may increase [4].","locator":"Methods P2"}],"target":[{"id":"S1","text":"At 25 °C, the signal may increase [4].","edit_type":"grammar","reason":"Added the required article without changing the claim."}],"glossary":[{"source":"signal","target":"signal","disallowed":[]}]}
```

运行：

```bash
python scripts/edit_workbench.py finalize /input/case.json /app/work/edits.json --input-root /input --output-root /app/output
```

它会输出 `result.json`、可编辑 `polished.md`、逐句 `revision-log.md` 与 `edit-audit.json`。每个改句必须有具体 `edit_type` 和 `reason`；需保留原句的修改用 `status: rejected`。

## 修改准则

1. 完整覆盖题面指定章节、语言、期刊体例、术语表、缩写和双语要求，不只给建议或少量示例。
2. 先修语法、句构、搭配、衔接和学术语域，再统一真正同义且角色一致的术语。不得靠删句解决表达问题。
3. 保持实验主语、对象、时间点、比较基准、方向、否定范围、统计显著性和结论强度。`may/suggest/associated with` 不得升格为 `will/prove/cause`。
4. 数字、单位、公式、图表号、引文和样品标识逐句守恒。语义护栏也检查“数字未变但对应组写反”的方向风险。
5. Word 等格式敏感材料以原稿副本修改，并核对上下标、域、交叉引用、表格和特殊符号；条件允许时导出真实预览。

合同与交付清单见 [references/output-contract.md](references/output-contract.md)。若审计出现强度、否定、方向或受保护标记漂移，结果保持 `partial`，修正后重跑；不要删掉告警冒充通过。
