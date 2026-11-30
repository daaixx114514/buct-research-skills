---
name: literature-evidence-graph
description: "Build or query a directed scientific knowledge graph from supplied literature, preserve source-specific identities and evidence, and produce replayable results with conditions and precise source locators."
---

# 文献知识图谱构建

## 触发条件

用户需要抽取文献实体和关系、整合多源图谱、处理同名实体或执行证据查询。核对原论文、版本、支撑材料、用户查询、输出协议和所需交换格式。根据真实问题选择最小节点类别、边语义和条件字段。

## 关键决策

1. **先建立来源账本。** 记录论文 ID、题名、作者、版本和实际文件。同篇稿件的多种格式关联到同一论文，并保存原件页、行、表格或 JATS 段落 ID。引用结构化段落时应以该文件内真实 ID 为准。
2. **身份决策保留证据。** 通用概念共享规范 ID，保留每篇论文中的提及。相同标签可能指独立样本、处理组、模型或批次，核实前将实例按来源和运行区分。合并、分立或待决均写出依据。
3. **明确每条边的范围。** 主体、关系、客体、肯否、实际条件和证据量齐备后再建边。区分实测、作者解释及跨边推导。不同条件的相反方向保留各自边与原句，同条件冲突写明共同范围和未决理由。
4. **运行真实查询。** 用规范节点 ID、方向、条件及来源约束执行。回答包含命中边、证据、方向和适用条件。多跳关系标作从图推导。空结果写清本图的实际检索范围。相关规则见[图谱与证据判定](references/graph-decisions.md)。

## 交付

输出统一图谱和实际执行的查询报告。每项查询有计划、筛选条件、命中结果和证据。附来源、身份决策、冲突、不确定项、运行状态及修改。按约定交付图交换文件和可继续查询的数据。接口、字段、依赖与复跑见[输出与工具](references/output-contract.md)。

~~~sh
python scripts/audit_graph.py work/graph.json --queries work/queries.json --input-root inputs --query-report outputs/query-results.json --out-result outputs/result.json --graphml outputs/graph.graphml --report work/graph-audit.json
~~~

## 验收

抽查每篇来源的节点、关系、方向、条件、来源与短引。对有段落 ID 的 JATS 回查精确段落，行内标签展开后保留实际原文语序。重新运行方向及条件查询，检查不能反向命中和实际零命中。读回图交换文件，验证节点、边和证据与结构化结果一致。运行结束再按真实产物和合同填写终态。
