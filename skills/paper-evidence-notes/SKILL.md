---
name: paper-evidence-notes
description: "Turn original research papers and supplementary material into section-aligned, searchable notes with precise source anchors. Use for evidence-grounded paper questions, structured literature cards, section summaries, and comparable research notes."
---

# 文献总结与结构化笔记

## 触发条件

需要按论文原有结构读解、做论文卡片、提取知识点或回答依赖原文的问题时使用。确认阅读对象、是否有补充材料、用户问题及输出形式。实际打开正文或 PDF，核对标题、版本、物理页和文档范围。长文先定位与问题直接相关的段、表或附件，再按原文导航补足上下文。

## 关键决策

1. **保留真实章节。** 沿原题名、层级与顺序建目录，每节用一到几条可检索笔记记录该节在论证中完成的工作。摘要性论文、有交叉引用的定理证明和综述沿用各自原结构。跨章节的结论保留独立的源锚点。
2. **按证据回答问题。** 先给简短、直接的答案，再补研究对象、指标、单位、时间、条件、比较组、重复和统计口径。对照 Results、图表和补充材料，以实际证据限定适用范围。从摘要摘到的宽泛结论有必要时回查方法和对应结果页。
3. **分清证据类别。** 标明作者实测、作者解释、由文献数值重算、研究计划及未完成。重算给出输入、公式、单位及约简方法。相对百分数与百分点分别处理。未报告的值保持空，未检出保留适用阈值，存在矛盾时分别记录两个位置与能否在当前材料内解释。
4. **写出最小回查点。** 数字层证据用原 PDF 的物理页与逐字短引，印刷页可另存。图表给编号、行列、面板及对应条件。纯文本可给 1 起算的原始行范围。补充材料使用独立文件路径。扫描页或跨栏定位先回看原页，标明转录方式。
5. 需设计可比较条目、判断冲突或处理长文时打开[字段与阅读规则](references/reading-decisions.md)，需写证据账本或复跑最小例时打开[证据账本与核验](references/evidence.md)。

## 交付

按用户顺序先保存已回答问题和待核项，再交付可检索笔记及指定机器可读结果。笔记保留原节名、简明内容及证据 ID。结构化结果保留原始输入标识及约定字段。写入顶层运行状态、sources、change_records 和 uncertainties。运行状态遵循交付枚举，未指定时按实际用 complete、partial 或 blocked。证据项里的 supported、inference 与 not_reported 只描述单项。sources 指向实际读过的原件，change_records 写本次实际完成的步骤。索引按实际文献轴组织，保留术语别名、指标和条件供后续查询。交付工件格式由任务决定。

~~~sh
python scripts/audit_evidence.py work/notes-evidence.json --source-root inputs --out work/evidence-audit.json
~~~

## 验收

按每项问题和原文目录检查覆盖。人工打开关键锚点，逐项核对身份、分组、方向、值、单位、门槛、生效条件和是否实际报告。核实每条冲突有可分别打开的原始位置，每条派生值可重算。字面量核验通过后仍需判断该证据是否支持所写结论。

~~~sh
python scripts/case_gate.py inputs/case.json --result outputs/result.json --artifact notes.md --delivery
~~~

合同附件用实际文件名。扫描证据、超长论文及缺失的补充文件写清已经完成及受影响的部分。
