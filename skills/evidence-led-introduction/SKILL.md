---
name: evidence-led-introduction
description: "Write an academic introduction and related work with citation-grounded comparisons, bounded research gaps, and contribution claims tied to manuscript evidence."
---

# 引言与相关工作写作

## 按证据组织研究问题、比较、空白和贡献

1. 读清稿件主题、目标读者及目标文体。区分用户的原稿、作者贡献材料、源论文、摘要和二手材料。列出题面明确的篇幅、语言、引文体例与必须涉及的材料。为研究背景、比较、空白、贡献划出各自应依赖的证据，不把用户稿中的断言自行升格为事实。
2. 用资料搭建相关工作比较表。每篇记录路线、对象、假设、数据、结果、条件和局限，附最接近的来源。先按研究问题或方法分组，再选共享轴对比，明确哪些比较仅适用于同一条件。高频密集处将引用落在具体论断。避免无支撑的量化、显著性和普适性用语。
3. 写研究空白时用可审计的推导链：目标场景 → 已有证据覆盖范围 → 这个范围内未解决的具体约束。所给文献集合不足以覆盖全领域时把空白限定在该集合和条件。将直接记录与基于比较的判断分开。贡献按作者材料中的方法、数据、实验、图表或结果一项项对齐。只有计划而无结果的工作使用与其状态相符的表达。
4. 写完整引言和独立相关工作，若体例需要则合并，同时保持自然承接。读者应能从背景判断具体任务和重要条件。相关工作比较落到方法差异和适用范围。空白与贡献逐项对应，核对输出中的标题、引用方式和参考文献条目。附可编辑稿、论断—引用表、分组标准、空白推导和贡献—材料对照。
5. 建证据账本 `{evidence:[{id,source,locator,excerpt,text_path?}],items:[{id,statement,status,evidence_ids,depends_on?,reason?}]}`。用 `depends_on` 记录空白对应的比较或贡献对应的证据判断。执行 `python scripts/audit_evidence.py /app/work/claims.json --source-root /input`。再人工确认每条实质性外部主张有恰当引用，并回查贡献和研究空白的范围。

**最小示例（自建）** 输入两篇分别在干燥与饱和条件下测试的工作。将“两项所给工作均未比较湿度梯度”标为限定于材料的判断，绑定两条方法位置。只有当本稿数据确实包含湿度梯度时，才把该比较写成贡献。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
