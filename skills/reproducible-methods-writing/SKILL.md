---
name: reproducible-methods-writing
description: "Draft or verify reproducible Methods and Experiments sections from protocols, run records, datasets, configurations and laboratory notes. Use for source-backed parameters, experiment reconstruction, replication checklists and explicit handling of unresolved details."
---

# 方法与实验章节写作

## 触发条件

需要整理科学方法、实验过程、数据划分、对照、复现说明或审核执行记录时使用。确认要写的是已执行实验、复现规范还是拟议协议。核对目标运行、材料版本、允许使用的外部资料及输出格式。打开协议、日志、配置、数据描述和必要原表。

## 关键决策

1. **根据证据选择生效参数。** 先匹配运行、阶段、样品或分组、代码与数据版本。分别记录默认值、计划值、启动覆盖、实效值和派生值。用目标运行的有效配置或日志证实实效。配置能证实预置设置时，将证据范围限定在该角色。材料属于其他批次或不同处理阶段时，保留独立说明。
2. **将方法写到可复做。** 按实际操作顺序说明每步输入、操作、判断和输出，明确数据版本及预处理，实验单位、分组和划分，比较对象及共享条件，评价指标及统计口径。只在原件有依据时提供环境、命令、软件、种子、独立样本或技术重复细节。复现备忘可列出所需但欠缺的字段。
3. **分别处理冲突、缺项和未执行。** 同运行同阶段的实效值冲突时先回查来源与记录时间，无法裁决则并列并说明影响。只有协议时按计划语气写步骤及设置，区分已经确知的计划条件和需要运行确认的事实。按任务领域使用[写作与参数判定](references/methods-decisions.md)。
4. **证据与正文互相可查。** 台账每条参数使用短引及可打开的相对来源和行号。明确知道时在证据和参数上记录相同的运行、阶段和参数角色。论述中每个定量值回到同一语境的原件。脚注或补材可承担较长的证据清单。

## 交付

先完成可直接使用的可编辑章节。按任务给出参数表、数据流、对照、复现与限制、待确认项和指定附件。主结果保留原始标识和合同字段、顶层运行状态、sources、实际变更记录和 uncertainties。变更记录沿用合同的 change_log 或 change_records。按文件格式保存用户要求的可编辑正文和预览。工具以 Python 3.9+ 标准库运行，参数替换为实际路径。

~~~sh
python scripts/audit_evidence.py work/parameters.json --source-root inputs --document outputs/methods.md --out work/methods-audit.json
python scripts/case_gate.py inputs/case.json --result outputs/result.json --artifact methods.md --delivery
~~~

[台账格式和最小示例](references/ledger.md)可直接运行。材料里出现的原命令可用于引证或复现说明，执行按实际任务授权。

## 验收

逐项核对操作、设置、参数、数据、对照和复现边界。逐个打开正文短引锚点，核对原件真实行号、数字、单位、对象、运行标识及阶段。使用编号后的原文件行核对正文，可用 file.ext:2 或 file.ext:2-3。行号按原文件换行计算，包含空行，显示折行也沿用该原始行号。运行审计时同时检查最终正文与参数台账。缺值理由在台账独立写 reason，再列待补证据。参数表、正文和可机读结果须能对应，同名不同情境不互相替代。状态由实际完成度和合同决定。发布前确认文本中未将无证据的默认值写成实效，未宣称执行未运行的协议。
