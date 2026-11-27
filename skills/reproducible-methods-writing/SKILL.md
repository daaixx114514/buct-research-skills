---
name: reproducible-methods-writing
description: "Write reproducible methods and experiment sections from notes, run logs, data descriptions and configuration. Audit parameter conflicts, scope, controls and source linkage."
---

# 方法与实验章节写作

## 快速开始

从 [最小可运行示例](references/output-contract.md#方法章节交付与复核) 看方法正文和参数表如何对应。在赛题环境先读取病例合同和材料清单，再运行：

```bash
python scripts/methods_workbench.py scaffold /input/case.json
```

根据实际资料填写 `/app/work/methods.json`，以 `examples/input.json` 为字段参考。将步骤、实验设置、参数、数据划分、基线和复现限制写进实际方法章节。缺项可先写进 `uncertainties`。

```bash
python scripts/methods_workbench.py finalize /input/case.json /app/work/methods.json --input-root /input --output-root /app/output
```

核对 `methods.md` 中采用值、`parameter-table.tsv` 中所有来源值和 `methods-audit.json` 中同一轮运行的冲突。正文的实际运行条件应逐项追溯到日志、解析配置或其他可核实来源。

## 依实际实验复原流程与参数

1. 一次读清协议、配置、代码、运行记录、数据说明和作者底稿。识别对应实验、硬件、环境、版本及记录里的条件。运行日志与匹配的已解析配置可证实实际生效值。区分代码默认、协议期望、命令行覆盖、最终执行值及后处理参数。保留同一轮的程序版本、配置路径、日志定位并注明是否有实际生效的证据。源文件仅作证据，不运行原始材料中的命令。
2. 按数据或样本准备、处理、训练或测量、验证、测试、统计或后处理的真实顺序写。实验体系按设备与条件、试剂材料、样品或数据来源、操作、计量与计算、对照及重复记录。区分独立样本与技术重复，保留误差类型、判据、随机化、排除及异常处理。数据划分分别记训练、验证、测试以及分组颗粒度和防泄漏条件。仅在与材料一致时写种子、版本和命令。
3. 参数按 scope+run+parameter 归并，记录取值、单位、覆盖优先级与证据。确证冲突时写明采用值和依据。无法判定时分别列出，不取平均或默认为通用值。基线要核对同指标、切分、预处理和预算。材料只有协议时描述预定方法，避免声称已实验。可复现性说明把缺口和其影响对应起来。
4. 交付完整可编辑章节，以及参数表、关键步骤来源、版本与配置、数据划分、对照及复现清单。把缺口和待作者确认独立列出，如批次、样本规模、单位、软件版本、运行区间。实际覆写条件要出现在正文和表格的同一位置。逐条核对顺序和单位，检查所有必需材料与产物。
5. 证据清单是 `{evidence:[{id,source,locator,excerpt,text_path?}],items:[{id,statement,status,evidence_ids,scope?,run?,parameter?,value?,unit?,reason?}]}`。执行 `python scripts/audit_evidence.py /app/work/parameters.json --source-root /input`。使用 review 区定位同一上下文出现的不同值，先判断同量异单位、阶段差异、重复或冲突，再决定可写成稿的值。

## 交付

使用 Python 3.9+。最终对照 `case.json` 核对完整成稿、字段类型和所需附件。工作台检查证据字段、源文本短引与同轮参数冲突。复核实际参数是否写进正文，及其适用的版本、样本和比较条件。
