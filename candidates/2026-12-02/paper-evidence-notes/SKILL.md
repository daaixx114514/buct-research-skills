---
name: paper-evidence-notes
description: "Convert papers into section-aligned, searchable research notes and answer evidence-grounded reading questions, preserving experimental conditions, results and limitations."
---

# 文献总结与结构化笔记

## 先恢复论文骨架，再压缩论证

1. 盘点论文实际章节以及任务问题，保留源作者的组织方式。给摘要、背景、方法、结果、讨论、结论、补充材料记录原页码和定位。摘要可用于导航，具体值和条件优先核对方法、结果、图表及补充材料。综述或理论论文沿其真实结构记录论证与适用假设。
2. 制作与原章节对应的卡片。每张按实际材料写研究问题、目标体系、人群或数据、方法与对照、条件、结果、作者限制和可比性。数值记为指标、取值、单位、样本或条件、误差类型、比较基线、证据位置的组合。分清方法输出、测量结果和作者解释。作者总结与图表冲突时保留两个出处并说明影响。
3. 对问题逐条给直接答案及最贴近它的证据。对可从原文数据计算的值写算式、输入及其单位，不把计算所得当作者原报值。用 missing、not_reported、conflict、inference 等标签区分证据状况。每个关键点有细粒度锚点，关键定量陈述优先配表号、行列或图号及面板。
4. 出一份可浏览笔记和任务指定的 JSON/表格。段落、数值、引文和关键词应该可检索。保留论文自身的局限与另列的读者判断。结尾用简明对照索引支撑后续复用，比如对象、条件、指标、主发现和差距。
5. 建 `{evidence:[{id,source,locator,excerpt,text_path?}],items:[{id,statement,status,evidence_ids,reason?}]}`。执行 `python scripts/audit_evidence.py /app/work/notes-evidence.json --source-root /input`。用 `physical page 3`、`lines 8-10` 锚定原件对应的页或行。图像页的审阅项回到原页核对。证据冲突应记录足以独立复核的不同位置。抽查数值和不确定条目，检查是否覆盖用户所问与各个实质章节。

**最小示例（自建）** Table 2 第 3 行给实验组 7.2 min。把“实验组 7.2 min”放入记录 N1，链接 E1，E1 包含文件、Table 2 row 3 和该行摘录。删掉 E1 后脚本应报告断链。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
