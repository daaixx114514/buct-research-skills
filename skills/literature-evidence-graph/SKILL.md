---
name: literature-evidence-graph
description: "Build a directed literature knowledge graph with evidence per entity and edge, conservative alias resolution, and answerable queries across papers."
---

# 文献知识图谱构建

## 从原文提取到可复做查询

1. 根据任务确定语料与查询，先定义最小类型体系及关系方向，以能回答查询为准。记录每篇来源的文件、题名、版本和 DOI（如有）。给段落和图表稳定 ID。把论文自己的结果、引用他人结果、推测和未证实关系分别编码。
2. 保留原始提及、规范标签、类型和原位置。仅在同义词映射、共同正式标识、上下文明示全称缩写等证据成立时合并同类型实体。材料牌号、条件、版本、蛋白亚型或数据集划分改变时保留独立节点。允许 `related_to` 等关系时明确其含义，不能用共现推出作用。保留每条合并及拒并的理由和证据，记录冲突与未解析简称。
3. 边记录 source、relation、target、方向、任务相关条件、数值和单位、极性、确定性、来源和最短支持摘录。比较需附基线及相同指标条件。否定结论独立于正向边，结论冲突保留各自前提。链式推论只出现在查询解释中，显式说明跨论文是否可比。
4. 对任务的每条问题运行图上的查询。直接回答，列节点和边 ID，附每段路径的证据。对无命中写检查过的节点、方向和约束。使用简单且可复现的查询条件。不要把推断路径当作直接实验证据。
5. 以 `{nodes:[{id,label,type,evidence_ids,...}],edges:[{id,source,target,relation,evidence_ids,...}],evidence:[{id,source,locator,excerpt}]}` 保存图谱，并执行 `python scripts/audit_graph.py graph.json --graphml graph.graphml --path <起点ID> <终点ID> --hops 2`。可加 --relation 限制所有跳的关系类型。脚本支持方向路径及每步 evidence_ids。图数据及查询结果至少以任务指定格式交付，附类型列表、合并记录及未解析项。另提供任务要求的可编辑图或可渲染局部视图。检查代表性边与原文，尤其是跨论文合并、否定和条件。

**最小示例（自建）** 一条记录报告 Alloy A 在 50 °C 下使用 method B 测得 mass loss。建 Alloy A → measured_by → method B，附条件与行锚。脚本应能从 A 查到 B，不生成 B 到 A 的反向边。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
