---
name: bilingual-paper-alignment
description: "Translate scientific papers and excerpts into evidence-linked bilingual paragraphs with a glossary and an audit of numbers, units, formulas and references. Use for academic translation and translation QA."
---

# 文献翻译

## 用段落清单和事实标记控制整篇

1. 先确定目标语言、译文使用场景、用户指定范围与实际文献语言。为范围内的标题、摘要、正文、图表标题和要求的表头、脚注等建立按原文顺序的 ID，例如 S01-P02，并保存物理页、节名与段首特征。使用真实图像核对多栏、跨页段落及当作图像存放的文本。除非有任务要求，参考文献题名和期刊名保留原样。
2. 从原文和提供的术语表提炼常用术语、首次全称、缩写及禁用误译。按含义与对象锁定译法，为确实多义的术语按 sense 分配，用小而明确的词条。药品、材料、基因、统计量、设备和版本用领域惯例及源文本记号。对未给定的语言遵循任务语言。
3. 每次按自然章节或少量连续段落翻译，把共享术语和前后一句作为上下文。产出仍严格按 ID 对齐，只译相应单元。完整保留数字、符号、单位、公式、引用、图表编号及集合边界。保留逻辑算子、否定范围、限定对象、让步和因果关系。把证据层与译文层分开。原文歧义只在说明中列出。
4. 建清单 JSON，`source` 与 `target` 均为有序 `[{id,text}]`，`glossary` 为 `[{source,target,disallowed?}]`，然后 `python scripts/audit_alignment.py /app/work/aligned.json --out /app/work/alignment-audit.json`。逐项解释或修复报告中的漏段、重号、乱序、数字/单位、公式、引用、术语异形。`quantity_entity_drift` 指明明确的 A/B 标签与数值单位绑定发生变化，可定位到表行或 respectively/分别陈述。合法格式替换需人工定位确认。二读否定和比较对象，含不规则句式的对象绑定回原文核对。
5. 给出可以编辑的双语对照，给每段 source_locator 和译文。附术语表、疑难段与核验说明，另按任务保存单语译稿。只有指定需要的内容出现在最终文件。

**最小示例（自建）** source 的 S1 为 “At 5 mg/L, no increase was detected [2].”，target 的 S1 为 “在 5 mg/L 下，未检测到升高 [2]。” 运行审计应无受保护标记变更。把 5 改为 50 应报 number，并由译者回查原段。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
