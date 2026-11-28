---
name: reproducible-methods-writing
description: "Write a reproducible methods section from experimental records, protocols, logs and configurations. Resolve run-specific values and connect the editable manuscript, parameter table and evidence."
---

# 从实验记录写方法章节

先打开案例任务、合同和原始材料。记下研究体系、读者、交付语言、实验或运行编号、哪些环节有执行记录。即使材料不齐，也先按本案字段在 /app/output/result.json 保存已有事实和缺项。程序示例中的文件名和状态只用于演示。

**先写核心成稿。** 在指定位置直接写可编辑的方法正文。把同一运行的数据版本、分组或样本、实验设置、步骤与判据、参数、对照及复现限制串成读者可跟做的顺序。用一段或一小节写清一个阶段的输入、操作和产出。正文突出与复做或比较有关的条件。协议中只出现“拟”“目标”的步骤写为计划，已执行的步骤注明对应运行。比较先对齐同一切分、预处理、指标、预算及独立重复单位，只讨论已有材料支持的差异。

**按运行定位数字。** 遇到覆写，先比运行编号、阶段、设备/组别、版本和记录类型。记录对象是哪个，再看该记录能证明哪个值。

| 记录 | 可支持的说法 |
| --- | --- |
| 默认设置或协议 | 配置默认值，实验计划 |
| 启动命令或作者预设 | 已请求的设置，单独记录覆盖来源 |
| 同一次运行的解析配置、原始测量或终态日志 | 该阶段的实际设置。另一运行、另一台设备和后处理各占自己的行 |
| 同一条件下两份不相容的生效记录 | 分别列原值和来源，将受影响的比较交作者确认 |

参数表保留 run、stage/scope、parameter、value、unit、role、source 和 locator。角色仅描述该值的证据性质。提交号、软件版本和日期属于运行标识或元数据；命令行里显式设定的参数才记为请求值，能证明它替换了默认值时记作 override。遇到未定义的单位保留原记法。对每个关键步骤和最终采用值，在证据表用实际文件名、行号或表格行键和原文短引定位。逐项回看该行是否属于同一运行，正文和表中的采用值是否一致。按需要在复现说明列版本、随机种子、数据获取、复现命令以及缺失条件对哪一步有影响。

**已有稿直接交付。** 输出合同要求正文内联时，将同一版正文写入指定字段。沿用原 case_id、状态枚举与附件名。最终状态反映题面所要的交付是否完成。若所有指定产物和必需结论均已据实交付，使用合同的完成枚举，即使方法仍有材料未报告的可选细节；将这些细节单列在 uncertainties。只有缺了所请求的必需结论、文件或关键证据时才使用部分完成，并说明受影响项。若任务是整理一份计划，完整写出已支持的计划也可完成；若要求重建已执行条件却只有协议，实际条件仍待确认。可用 Python 3.9+ 做独立核查（S 为本 Skill 安装目录，比赛环境通常为 /skills/weekly-skill）。

~~~sh
python "$S/scripts/audit_evidence.py" /app/work/ledger.json --source-root /input --out /app/work/audit.json
python "$S/scripts/case_gate.py" /input/case.json --result /app/output/result.json --artifact methods.md
~~~

按实际合同重复传附件路径。ledger 的 evidence 条目含 id、source、locator、excerpt，items 条目含 id、statement、evidence_ids。参数条目另填 run、scope、parameter、value、unit 和 value_role（default、planned、override 或 effective）。纯文本可用 line 12 或 lines 12–14 定位；PDF 引文可附 text_path 指向对应文字层，再人工复查原页。核查报告保留同角色的候选冲突，区分来源角色后写入最终结果。

日常重复生成固定格式的成稿、参数表和来源表时，可选用[工作台与可运行示例](references/output-contract.md)。运行前后核对实际合同中的字段类型、枚举、正文和文件名。
