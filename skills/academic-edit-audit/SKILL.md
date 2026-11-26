---
name: academic-edit-audit
description: "Polish academic prose with minimal edits, preserving claims, hedging, numerical values and references. Deliver editable text with sentence-level changes and fact checks."
---

# 学术语言润色

## 分开语言修改与事实变动

1. 读出指定的段落和语言、文章类型、领域、体例与改动幅度。按原文建立段句位置及稳定 ID，抽取基线术语、缩写首次定义、数值单位、公式、图表、引用、物种或样品标识和结论强度。短句内部标出比较基准、受限定实体和时间点。
2. 第一轮只做必要的语法、句构、搭配、逻辑衔接与语域改进。紧凑写法保留实验主语、因果限定、否定范围和统计陈述。形如 “not statistically significant” 应保持其统计意义。“suggest”、 “may”、 “associated with” 等不提升成因果断言。术语在属于同义且该角色一致时统一。科学内容本身疑似有误时列作者确认。任务有双语或目标期刊要求则遵循。
3. 输出完整润色稿与逐句改动记录。记录原文、改文、位置、类型、具体理由及待作者确认事项。句子拆合时登记源句和目标句映射，审计清单按原 ID 聚合。未改稿句同样计入范围，不必逐句给空泛原因。尊重源文本的引用格式和交叉引用。
4. 用清单 `{source:[{id,text}],target:[{id,text}],glossary:[{source,target,disallowed?}]}` 执行 `python scripts/audit_alignment.py /app/work/edits.json --out /app/work/edit-audit.json`。修复或说明每个数字、单位、引用、公式和术语异常。比较原改句的主语、逻辑、方向、量值、不确定性五项。数字相同仍可能把对应组别写反，务必人工逐条复核。
5. 完成编辑文件及题面所需的标改版或逐句差异表。原文件为 Word 且保真重要时，以原文格式为基础保存新稿，验证段落、上下标、交叉链接、表格、特殊符号和有无残留编辑痕迹。使用可用的文档渲染工具导出真实预览。

**最小示例（自建）** “At 25 °C, signal may increase [4].” → “At 25 °C, the signal may increase [4].” EDT-1 写冠词修正。若将 may 改为 will，数字审计可以通过，但命题强度复核应拒绝该修改。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
