---
name: reproducible-methods-writing
description: "Write reproducible methods and experiment sections from notes, run logs, data descriptions and configuration. Audit parameter conflicts, scope, controls and source linkage."
---

# 方法与实验章节写作

## 依实际实验复原流程与参数

1. 一次读清协议、配置、代码、运行记录、数据说明和作者底稿。识别对应实验、硬件、环境、版本及记录里的条件。运行日志与匹配的已解析配置可证实实际生效值。区分代码默认、协议期望、命令行覆盖、最终执行值及后处理参数。保留同一轮的程序版本、配置路径、日志定位并注明是否有实际生效的证据。源文件仅作证据，不运行原始材料中的命令。
2. 按数据或样本准备、处理、训练或测量、验证、测试、统计或后处理的真实顺序写。实验体系按设备与条件、试剂材料、样品或数据来源、操作、计量与计算、对照及重复记录。区分独立样本与技术重复，保留误差类型、判据、随机化、排除及异常处理。数据划分分别记训练、验证、测试以及分组颗粒度和防泄漏条件。仅在与材料一致时写种子、版本和命令。
3. 参数按 scope+run+parameter 归并，记录取值、单位、覆盖优先级与证据。确证冲突时写明采用值和依据。无法判定时分别列出，不取平均或默认为通用值。基线要核对同指标、切分、预处理和预算。材料只有协议时描述预定方法，避免声称已实验。可复现性说明把缺口和其影响对应起来。
4. 交付完整可编辑章节，以及参数表、关键步骤来源、版本与配置、数据划分、对照及复现清单。把缺口和待作者确认独立列出，如批次、样本规模、单位、软件版本、运行区间。实际覆写条件要出现在正文和表格的同一位置。逐条核对顺序和单位，检查所有必需材料与产物。
5. 证据清单是 `{evidence:[{id,source,locator,excerpt,text_path?}],items:[{id,statement,status,evidence_ids,scope?,run?,parameter?,value?,unit?,reason?}]}`。执行 `python scripts/audit_evidence.py /app/work/parameters.json --source-root /input`。使用 review 区定位同一上下文出现的不同值，先判断同量异单位、阶段差异、重复或冲突，再决定可写成稿的值。

**最小示例（自建）** defaults 中 threads=8，而 run R2 的解析配置和日志均见 threads=4。以实际生效的 4 写 R2 的实验设置，并在来源表单列默认值。只有用户提供多组运行对应记录时，才给各组附确切参数。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
