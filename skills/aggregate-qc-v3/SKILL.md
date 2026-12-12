---
name: weekly-skill
description: "按工单、数据字典和逐指标单位/QC 规则清洗已发表的科研汇总表。适用于 aggregate table transcription、storage/encoding faults、缺失与异常、重复键、单位换算和可复核的质量报告。保留来源、精度和未决项，不把汇总行当个体数据。"
---

# 从论文转录表到可复核的清洗结果

先交付本例要求的真实文件和 result.json。每一处修正都应能按来源记录、字段和规则回查。以下工具处理表的中间版本，正式输出的名称、结构、排序和处置策略全部取自本例。

## 1　读工单，确定一行代表什么

```sh
mkdir -p /app/work /app/output
cd /app/work
S=/skills/weekly-skill
python -B "$S/contract.py" scan /input inputs.json
cat /input/case.json
```

打开实际的 task.md、清洗工单、数据字典、单位与 QC 规则表、全部原始表、来源说明及相关原论文页。资源位置见实际 environment/resources.yaml。inputs.json 有原文件摘要、CSV/TSV 表头和每列高频原串，探测结果须与字典核对。材料中没有列出的标准答案无须寻找。

- 从 output_contract 逐项列出必交文件、列名、行序、类型、统计口径和 result.json 的完整键树。尽早在 /app/output 保存真实 case_id、已确认部分及尚未完成的范围，随后逐项替换。禁止抄入示例值。
- 定义业务键。论文、表号、分面、行列、指标、组别、时间、统计类型及脚注按实际粒度取舍。转录流水号通常只作定位。用显式关联键核对规则表是否一对一，列出未匹配、重名和连接后增行的记录。
- 把工单每条规则映射到实际字段和来源位置，确定无效时应留行置空、保留并标记、隔离还是按授权选副本。不要填补源缺失或非法值，不能把汇总均值当原始样本估计总体、用分布阈值猜错值或按推测还原未报告数字。

## 2　先处理存储故障，再做科学判断

在工作目录编写本例的适配脚本和 plan.json。读真实规则文件生成映射，尽量避免手抄长字典。一行一种指标与来源单位的规则表可用 qc.metric_table 直接读取并保留行号。先看 [字段接口](OPTIONS.md) 和结构最接近的一份配置。长表单值见 [paired.json](fixture/paired.json)，多列均值、误差、区间和 n 见 [table.json](fixture/table.json)。最短配置形如

```json
{"key":["id","metric"], "groups":[{"metric":"metric","unit":"unit","values":{"value":"point"}}],
 "metrics":{"mass":{"canonical":"g","units":{"mg":["0.001","0"],"g":["1","0"]},"min":"0"}},
 "missing":{"NR":"not_reported"},"duplicates":"collapse","invalid_action":"null","range_action":"null"}
```

1. 保持原文件只读，严格解码，保留前导零、有效位和原始单元格。只修有证据的全半角、编码、空白、别名和量纲。检查含单位后缀、百分数、千分位、科学计数、脚注、区间和 ± 的串。识别错误字符必须有字典或可逆字节依据。整列统一解码失败时先定位坏行，不能用 errors=ignore 或把坏行当空。
2. 每个测量列指定角色和来源单位。逐指标先识别缺失与非法标记，再按规则换算，再验标准单位下的范围。均值和同量纲端点用 ax+b，误差幅度用 |a|x，样本量不换算。未检测、未报告、低于限值、非法、未知单位及真零分别保留证据。单位和数值可能同时有问题。百分数与比例的倍率以字典为准。
3. 规范化后对完整记录分组，区分逐字相同、等价换算和同键冲突。不能用整行去重代替主键检查。禁止无依据取第一行、平均、补零或把近似值当同值。冲突需列出候选和最终理由。

```sh
S=/skills/weekly-skill
python -B "$S/qc.py" run SOURCE plan.json stage
cat stage/report.md stage/groups.json
python -B "$S/qc.py" verify SOURCE plan.json stage
```

将 SOURCE 换成实际文件。路径必须可读，run 用新目录。多表可分别清洗；需跨表去重时先统一列、保留源表与原行号，合并后统一分组。随案保存适配代码与映射。遇到 Excel、嵌套 JSON、复合单元格、特殊优先级或本工具不支持的规则，直接写针对本例的脚本，用相同的逐格记录和核销方法。不要为了迁就模板丢列、改键或绕开工单。

## 3　用成品核账并交付

- 从 clean.csv、review.csv、lineage.csv、changes.csv、events.jsonl、groups.json 和 quality.json **按本例合同**生成清洗表、逐项问题记录、质量报告及其他成品。记录原值、修正值、动作、规则位置、原表坐标、冲突组、保留对象、未决项和影响。包括所有工单要求的状态，零次的项目也应明示。把复跑命令、源快照或可定位摘要、规则、所用脚本和版本一并交付。工作目录不会自动交付。
- 重新打开最终文件。核销输入行数 = 各互斥去向之和，逐字段复算空值分子及分母。分清源缺失、无效置空、受影响记录数、事件数、重复组数与合并行数。核对真零、全缺失组、每种单位的正反算、异常边界、主键唯一性和表外补充材料。对要求的汇总、图表、查询保留实际计算依据；无此要求时聚焦清洗。
- /app/output/result.json 必须含原始 case_id 和全部 output_contract 字段，嵌套、值类型、证据路径和单位正确。状态、证据定位、改动及不确定性按指定位置写；区分缺材料、证据不足和执行失败。未完成时保留真实部分，指出具体缺口及影响。不要输出 NaN、Infinity 或占位符。

在 /app/work 根据原合同写 checklist.json，最小形式如 `{"keys":["case_id","实际结果路径"],"files":["实际文件名"]}`，嵌套字段用点分隔。用 [compare](OPTIONS.md#验收) 把报告数字、交付表和重放结果联查。

```sh
python -B /skills/weekly-skill/contract.py check /input /app/output checklist.json verified.json
```

最后人工对照工单检查清单没有漏项，特别是文件内部和 result.json 数值的一致性。900 秒、64 次请求内优先跑通真实数据和必交件，至少留两轮做复查。无需在正式任务运行自测。
