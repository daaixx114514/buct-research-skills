---
name: academic-edit-audit
description: "Polish academic prose into a complete editable manuscript with sentence-level change reasons and guards for facts, hedging, negation, directions, numbers, units and citations."
---

# 学术语言润色

## 快速开始

先读 `/input/case.json`、题面和原稿。按作者指定的顺序保留章节标题、段落、图注及各语言版本。逐句直接改写，原句与修改理由共用定位。遇双语稿，将对应论断的对象、数值、否定范围和图表指向放在一起读；两个原文不一致时，依据指定的权威底稿处理。若材料无法定夺，保留双方读数，把两处句号 ID 和具体差异交给作者。

```bash
python scripts/edit_workbench.py scaffold /input/case.json
```

运行：

```bash
python scripts/edit_workbench.py finalize /input/case.json /app/work/edits.json --input-root /input --output-root /app/output
```

使用 [manifest 示例](examples/input.json)。`source` 和 `target` 用相同的 id 顺序，保留独立标题行。每个改句填写 `edit_type` 与 `reason`。仅同语替换规则放入 `glossary`（字段 `source,target`）；跨语言术语对应放入 `terminology`。若原稿要求解释缩写而材料缺失，保留符号并在 `abbreviations` 标记待确认，向作者索取全称。每项待确认事实在 `uncertainties` 填入 `source_ids`、`query`，写清两处读法或缺少的材料；它会连同原文定位写入交付稿的逐句修改说明。运行后打开 `result.json`、`polished.md`、`revision-log.md` 核对请求的实际内容。[最小可运行示例](references/output-contract.md#最小可运行示例)。

## 修改准则

1. 完整覆盖题面指定章节、语言、期刊体例、术语表、缩写和双语要求，不只给建议或少量示例。
2. 先修语法、句构、搭配、衔接和学术语域，再统一真正同义且角色一致的术语。不得靠删句解决表达问题。
3. 保持实验主语、对象、时间点、比较基准、方向、否定范围、统计显著性和结论强度。`may/suggest/associated with` 不得升格为 `will/prove/cause`。
4. 数字、单位、公式、图表号、引文和样品标识逐句守恒。语义护栏也检查“数字未变但对应组写反”的方向风险。
5. Word 等格式敏感材料以原稿副本修改，并核对上下标、域、交叉引用、表格和特殊符号；条件允许时导出真实预览。

合同与交付清单见 [references/output-contract.md](references/output-contract.md)。若审计出现强度、否定、方向或受保护标记漂移，结果保持 `partial`，修正后重跑；不要删掉告警冒充通过。
