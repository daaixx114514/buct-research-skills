---
name: citation-integrity
description: "Insert, audit, deduplicate, synchronize or convert scientific citations and bibliographies in supplied manuscripts. Match claims to original sources, preserve protected manuscript syntax, and retain unresolved citations at their original locations."
---

# 参考文献与引用管理

## 触发条件

用户提供稿件、文献库或来源材料，并要求插入、核查、归并、重排或转换引用。打开原稿与现有文献库，确定允许使用的知识库、外部核验、体例、原生格式及实际交付文件。先保留可编辑副本及原稿引文映射。

## 关键决策

1. **先匹配论断与来源。** 检查正文、题注、脚注和附件的引文位置及句子范围。按具体结论关联实际文献和支持位置，区分完整支持、部分支持、二手来源和待核。核对正文中的数据、符号及文稿结构。
2. **先确认身份，再合并。** DOI 规范化后结合题名、首作者、时间、刊名、卷期、页码或文章号确认文献。相同 DOI 却伴随关键元数据冲突时并列两记录，找到原始记录证实身份后才决定归并。预印本、最终版、勘误和不同实证结果使用各自记录与稳定 ID。
3. **确认引用语法和位置。** 数字引文按首次出现同步正文、题注、脚注与书目。未知号、同号不同文献和部分确认的引文组保留原位置及待核标记。Markdown 链接、引用式链接标签、内联代码、围栏代码及显式转义方括号保留。裸数字矩阵或公式周围需人工划定适用范围。
4. **按约定体例输出。** 作者—年份、指定 CSL、引用域或其他原生格式使用相应工具和原稿副本。书目格式渲染使用核实后的元数据，不补写未报告内容。参照[核验决策](references/citation-decisions.md)和[工作台接口](references/output-contract.md)。

## 交付

交付实际可编辑正文、同步书目、引用位置与来源映射、去重记录，以及合同要求的结果文件、交换格式和预览。使用原始输入标识、顶层运行状态、来源、实际变更和不确定项。数字路径从 Skill 目录执行，替换路径为实际输入和输出。

~~~sh
python scripts/citation_workbench.py scaffold inputs/case.json --input-root inputs --out outputs/result.json
python scripts/citation_workbench.py finalize inputs/case.json work/citations.json --input-root inputs --output-root outputs
~~~

## 验收

核对原始与最终引文位置、顺序及书目双向对应。核对正文事实、数字、题注、非引文语法及重要元数据。每个未决身份或原编号有具体位置和待核材料。便携的独立文稿须保留原稿明确链接的本地文件及相对位置。复制实际原件内容，并在输出目录打开链接。实际打开可编辑结果及所需附件，检查字段、编号、可读性和状态。写入变更记录后以交付文件的真实内容为准。
