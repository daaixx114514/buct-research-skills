---
name: weekly-skill
description: "清洗已发表科研汇总表的转录数据，按工单、字段字典和逐指标单位/QC 规则识别存储或编码错误、缺失、异常与重复记录。生成清洗表、逐格台账、质量报告和复跑证据。Use for aggregate data cleaning, unit normalization and reconciliation."
---

# 科研汇总表清洗

接到案例立即读文件并运行代码。产出本例指定的成品，所有列名、文件名、动作和结果结构均以本例为准。源表是发表后的汇总记录，**不得填补源缺失或无效值，不做总体推断**。不能把极值、重复出现的组名或原文未给出的数当作注入错误。

## 1　先读工单和真实数据

```sh
mkdir -p /app/work /app/output
cd /app/work
S=/skills/weekly-skill
python -B "$S/contract.py" scan /input inputs.json
cat /input/case.json
```

打开实际 task.md、清洗工单、数据字典、各指标的单位与 QC 表、原表、来源说明及相关论文页。检查附件目录和 case.json 内嵌材料。inputs.json 列出文件摘要、表头、常见及可疑原串，探测结果须与字典核实。无需查找隐藏答案。

1. 把 `output_contract` 的**每一个字段**及工单交付物抄成核对清单，区分 result.json 内联内容和实际文件，记下字段顺序、数据类型、状态枚举、精度、空值表示和排序。先保存真实 case_id、已完成部分及缺口，再逐步补齐。
2. 明确一行的粒度与唯一键。按需包含论文、表号、组、时点、分面、指标、统计量和脚注。转录 ID 往往只定位。工单若指定了主键、容差、保留顺序或冲突处置，严格执行。记录每条规则的文件、行或条款。
3. 按指标及适用条件关联规则，核对覆盖率、未知单位与一对多匹配，禁止连接增行。先统计各指标的单位原串、缺失码和重复候选。目标单位、倍率方向、合法范围、警告范围和阈值开闭分别确认。任务标签与实际材料冲突时据原件说明差异。

## 2　按真实结构选最短路径

**CSV/TSV 的长表或宽表**可直接写 plan.json。下例仅示意接口，换成实际字段和规则。多指标可用 `qc.metric_table` 从真实规则表读取，见 [OPTIONS.md](OPTIONS.md)。同一行有多个数值列可同时映射。按需启用 `decimal: either`（无千分位的混合小数）、`numeric_markers`（数值哨兵）、`warn_max`（保留报警）、`unit_whitelist`（严格来源单位）、`duplicate_priority`（等价项择优）。示例分别见 [单值](fixture/paired.json) 和 [宽表](fixture/table.json)。

```json
{"key":["group","metric"],"source_id":"row_id","ignore":["row_id"],
 "groups":[{"metric":"metric","unit":"unit","values":{"value":"point"}}],
 "metrics":{"mass":{"canonical":"g","units":{"mg":["0.001","0"]},"min":"0","basis":"units.csv:L2"}},
 "missing":{"NR":"not_reported"},"duplicates":"collapse","conflicts":"review",
 "invalid_action":"null","range_action":"null"}
```

```sh
python -B /skills/weekly-skill/qc.py run SOURCE plan.json stage
cat stage/report.md stage/groups.json
```

用实际路径替换 SOURCE。stage 须为新目录。`stage/ledger.csv` 每个输入测量格一行，包含原值、来源行、换算、阈值、状态、去向、保留对象和成品值。`flags.csv` 每个来源行一行，覆盖正常、修复、异常与重复。`quality.json` 提供各维度计数。先看未知指标、未匹配单位、空结果及所有 conflict，再决定是否须修正规则重跑。

**特殊工单**如复合串、嵌套数据、跨表、按记录指定修复、改动码、特定保留优先级或有独立状态体系，直接在 /app/work 编写适配脚本。用 `PYTHONPATH=/skills/weekly-skill python -B build.py` 可按需导入 `qc.read_table`、`engine.number` 和 `reconcile.same`。可只使用核验工具。不要把时间花在迁就中间格式，也不要以通用报告替代原工单。

### 处理顺序

- 只读原件，按字符串保留 ID、精度和原坐标。逐字段做有依据的编码、全半角、空白、别名、负号、小数点、指数和脚注处理。乱码须有可逆字节或字典证据。损坏文件定位到行并记录，不能忽略坏字节。小数逗号、千位逗号、百分号、比例与单位后缀先辨明语义，禁用全表正则删字符。
- 在源量纲区分空白、未报告、未测、未检出、检出限、非法哨兵、解析失败和真零。保留限值符号和原串。按指标换算点值和端点 `ax+b`，误差幅度 `|a|x`，样本量不换算。仅在规则允许时修复单位标签或按倍率转换，不能因超范围反推单位。**判界前值和最终值分列**。软警告保留，硬违规按工单置空、隔离或标记。无效单元格不要连带丢掉其余有效字段。记录同一行的多项问题。
- 按原定键分组，规范化后对比全部业务内容，区分完全重复、单位等价、缺失类别不同及同键冲突。列出候选 ID、差异、赢家和理由。无依据不取首条、不合并近似值、不用组均值补数。保留未决记录、可能影响和人工核对位置。

## 3　交付并从成品复核

先把真实清洗表、问题记录、工单报告和 `result.json` 写入 `/app/output`。字段如需内联数组，填完整记录，不能只给路径。按原合同保留 case_id、输入标识、主结果、来源定位、规则、动作、状态和不确定性。区别材料缺失、证据不足及运行失败。存在未决但符合工单的记录仍应如实交付。缺结果写明范围，不输出占位值或非有限数。

- 核对每个输入都有去向、保留对象存在且同键，成品可反查到原表。重新打开成品，按总体、指标和字段核对原始缺失、无效置空、真零、格式修复、单位转换、异常、重复组与去除行数。列出分子和分母、零次项目。问题数、问题行数、合并行数分别计算。对照原规则抽查每种单位、阈值两侧、冲突、未决和未修改样本。只按要求做描述统计、查询或图表，注明分析单元、排除口径和依据。
- 一并交付可重跑脚本、实际配置、版本、输入快照或定位摘要、日志和自检。按合同允许的路径保存证据。stage 目录自带快照及独立复跑代码，适配和最终导出脚本另存。`/app/work` 不会自动交付。
- 参照 [成品联查](OPTIONS.md#验收) 写 checklist.json，最小形如 `{"keys":["case_id","summary.rows"],"files":["final.csv"],"recount":[{"file":"final.csv","facts":{"summary.rows":"rows"}}]}`，替换为本案字段。若用引擎，加 compare 对齐文件和内联数组。

```sh
python -B /skills/weekly-skill/contract.py check /input /app/output checklist.json verified.json
```

最后按原工单逐项验收文件、列名、行序、单位、数值、JSON 类型和证据路径。书面报告和内联摘要从同一份回读结果生成。900 秒、64 次请求内优先写出可用成品，留足复跑和修正时间。无需在真实任务执行合成测试。
