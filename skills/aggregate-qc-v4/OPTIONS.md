# 规则和产物接口 · 4.0

Python 3.10+，无需安装包。命令中的 SOURCE 为原始 CSV/TSV 路径，plan.json 为 UTF-8 JSON。已做过格式适配时还要保存原件、原坐标及适配脚本。源文件、列名和 ID 按字符串读。所有示例均为合成数据。

## 规则

|字段|填写方法|
|---|---|
|basis|记录工单条款、字典路径及定位。metrics 中也可逐指标写 basis。|
|encoding、delimiter|默认 utf-8-sig 和逗号。显式指定其他编码或 `"\t"`。探测仅用于诊断。|
|key、source_id|业务键列名数组、可选的转录定位列。key_missing 可列出不能组成主键的额外哨兵值，空白键总会报警。|
|normalize|按列在原串上依次执行指定步骤，可选 trim、width（全角 ASCII）、invisible（去 U+200B、U+FEFF、U+2060）、spaces、nfc、casefold。仅用于文本列。|
|aliases、allowed|按列给出修复字典或允许值数组。先规范化再精确替换，ID 和单位都区分大小写。支持数值字段的**字面格式**修复，不得替换源缺失或非法值为推测数字。|
|timestamps|列名映射到含时区偏移的 strptime 格式，转 UTC。无偏移的时刻须查原说明，不能猜时区。|
|groups|一项对应一组共享指标与单位的数值列。用 metric、unit 引用列名，或 fixed_metric、fixed_unit 指定字典常量。values 将每个数值列映射到角色。多组按原表并列，不自动展开。未映射列照录，逐项确认没有漏掉共用单位的数值列。|
|metrics|按规范化指标名配置 canonical、units 及 QC。单位映射为 [乘数,偏移]，倍率、阈值和偏移用十进制字符串或整数。canonical 自动允许恒等变换。μ 和 µ 统一匹配，不折叠大小写和上标。无量纲仅在字典确认后用空串或明确标签。|
|missing、invalid|原串到原因的映射。空串默认 blank。未声明的非数字标为 bad_number。<、>、≤、≥ 开头的限值单独记 censored，按 invalid_action 处置并保留原串。若工单要求保留限定符和界值，按原串生成独立字段。|
|decimal、thousands、suffix|默认点号小数、无分组、无后缀。千分位须为三位一组。suffix 只移除已确认的末尾标记，倍率仍由单位规则给出。数值自动去外空白和指定不可见字符，规范全角 ASCII、Unicode 负号、标准 e/E 和乘十幂写法。混合比例先把真实单位拆到单位列。|
|min、max、gt、lt、integer|按换算后的量检查闭下界、闭上界、开下界、开上界及整数性。仅用业务阈值，无默认分布筛除。|
|by_role、by_field|用角色或列名细化 QC、格式和标记字典。覆盖顺序为全局基础、全局角色、全局列、指标基础、指标角色、指标列。missing、invalid 各按整张表覆盖。|
|order|例如 `[["low","mean","high"]]` 要求已有数值非递减，只在三个量确实可比时启用。|
|ignore|等价比较时忽略的列名数组，仅填写无业务含义的定位或导入元数据。source_id 不会自动忽略。|

常用角色有 point（点值）、bound（同量纲端点）、spread（SD、SE、半宽等幅度）、count（整数数量）、plain（无需该组量纲换算的数）。后两者不受单位缺失影响。spread、count 默认非负。基础范围和 suffix 只用于 point、bound，其他角色用 by_role 或 by_field。一个值列随行变化时按 `{"column":"stat","map":{"Mean":"point","SE":"spread"}}` 声明。负斜率下需要调换上下界时用适配脚本逐项记录。

例如宽表可并列两项。固定来源单位只适用于表头或字典能证明该单位的情况。clean.csv 保留列名，最终必须把相应列名或元数据改为目标单位。

```json
{"key":["panel","arm"],"groups":[
 {"fixed_metric":"weight","fixed_unit":"mg","values":{"mass_mg":"point","sd_mg":"spread"}},
 {"fixed_metric":"success","fixed_unit":"%","values":{"success_pct":"point"}}],
 "metrics":{"weight":{"canonical":"g","units":{"mg":["0.001","0"]},"min":"0"},
 "success":{"canonical":"fraction","units":{"%":["0.01","0"]},"suffix":"%","min":"0","max":"1"}}}
```

## 存储错误和指标规则

- 用字典把确认的乱码放入 aliases，例如 `{"aliases":{"unit":{"Âµg/mL":"µg/mL"}}}`。若同一原串在不同指标含义不同，在对应 metrics 的 units 内单独给出映射。若来源单位只接受单位表明确列出的项目，设置 `"unit_whitelist":true`，不再自动添加恒等单位。未知单位默认在候选表置空。仅当工单要求为无效数也写目标单位时设置 `"unknown_unit_label":"target"`，该动作不会产生换算值。源单位不明确时保留记录并标明 unknown_unit，不能按数值大小试选单位。微符号 µ 和希腊 μ 按相同单位标记处理，m、M 不等同。
- `"decimal":"either"` 仅在工单确认无千分位且点和逗号都表示小数时使用。两种符号同时出现仍拒绝。默认不猜。单位与数值分列前先确认是否有内嵌单位和重复后缀。
- 默认哨兵按规范化字面匹配。工单定义的是数值哨兵时才打开 `"numeric_markers":true`，例如 `"invalid":{"-999":"sentinel"}` 也识别 −999.0 和 -9.99e2。此时数字形式的字典键用标准十进制点。先识别哨兵再做单位变换。不要用 aliases 给缺失或非法读数赋值。
- `warn_min` 和 `warn_max` 是标准单位下的软下限和上限，越过才标 flag，仍保留候选数值。min/max/gt/lt 是硬界限，优先于软警告。相同范围不要重复配置。原始单位的边界先另外检查或显式换算。
- 等价项按来源等级保留时设置 `"duplicates":"collapse","duplicate_priority":["grade",["checked","draft"]]`。按合格记录中等级最高、原序最早者保留，等级不在表中时复核。同键异值另由 conflicts 控制。ignore 中列出已确认不影响等价的定位和导入字段。含未决冲突的混合组按整个冲突组处理，若要求先折叠子组需单独适配。

## 直接从单位表生成指标规则

可复制 [单位字典模板](fixture/units.csv) 填写实际规则。若附件每行定义一种输入单位的换算关系，可在本例适配脚本中加入以下代码。执行脚本时令 PYTHONPATH 包含 Skill 所在目录。

```python
from qc import metric_table

plan["metrics"] = metric_table(
    "units.tsv",
    {
        "metric": "indicator",
        "unit": "source_unit",
        "canonical": "target_unit",
        "factor": "scale",
        "offset": "bias",
        "min": "low_limit",
        "max": "high_limit",
    },
    delimiter="\t",
)
```

把右侧列名换成实际表头。前四项必需，offset 只有在确认没有偏移时才可省略；min/max/gt/lt/warn_min/warn_max 只接收标准单位下的界限。不要把原单位阈值直接当标准范围。记录每条规则的表名与物理行。相同指标和来源单位有多行，或同一指标标准单位、阈值不一致时停止，核对是否漏了表号、统计类型等分组键。若规则表仅列主单位与倍率而缺换算方向，先回查工单。

## 处置

以下各项首个取值为默认值。以实际工单为准，默认复核会将行放入 review.csv。

- missing_action 取 keep 或 review。invalid_action 取 review 或 null；后者保留该行的其他值，无效值及无法识别的单位留空。range_action 取 review、null 或 flag；flag 保留数值并报警。order_action、key_action、label_action 各取 review 或 flag。一行任一问题要求复核，就进入复核表。
- duplicates 取 keep、collapse 或 review。先按业务键分组，以原字段名称和原序去掉 ignore 列后比较全部内容。数值按 Decimal 精确比较，缺失按类别，非法按原串和问题比较。collapse 保留同组首条合格的等价记录，记录 survivor，不合并冲突。
- conflicts 取 review、keep 或 priority。仅工单明确授权时设置如 `"priority":["grade",["verified","draft"]]`，全部候选等级已知且唯一最高者合格时选取，否则整组复核。若同时启用等价折叠且 duplicate_priority 与 priority 完全相同，最高等级中多条合格等价记录按原序留首；冲突组内与赢家等价者记 duplicate，其余合格败者记 superseded。仅需参与优先级、不参与等价比较的等级列由工单决定是否列入 ignore。
- 缺少必需字段、表头重复、空表、非法字节、空行或行宽错误会停止并给出原因。先保留原件和报错，再按工单在副本中隔离或修复，保留原始记录数。目标已存在时改用新目录。全缺失列照实统计，零分母为 null。

## 产物

- source.raw 为输入字节快照，plan.json、qc.py 和 engine.py 可在结果目录用 `python -B qc.py verify source.raw plan.json .` 复查。用 `python -B qc.py run source.raw plan.json ../replay` 新建重跑。run.json 记录版本、依赖及 SHA-256。校验原件漂移时应对当前原件和配置另跑 verify。
- clean.csv 为候选成品。review.csv 是隔离行的原文，所有行的互斥去向和冲突组见 lineage.csv、groups.json。record、output_record 从 1 数数据行，不含表头；line_end 是源文件物理行号，含表头及单元格内换行。重复键组数与合并行数分开。groups.json 中 varying_fields 表示语义不同的列，equivalent_representations 表示经规范化后等价但原串不同的列。
- changes.csv 只列有修正或问题的格及所在行的去向，便于筛查。行级冲突与未变的等价副本仍以 lineage.csv、groups.json 为准。events.jsonl 逐行存 JSON，含每个测量、单位、改动或异常的原格、规范串、数值、单位、规则、处置前后及原因，以 record 连接 lineage。无改动文本从 source.raw 照录。可从任意交付行追溯原始行和同组候选。
- quality.json 和 report.md 均从回读的表生成。源单元格计数与成品计数分开，issue_rows 按有字段问题的源行去重，重复键另计。事件可叠加，不得直接相加当行数。零值、无可用数值的指标和单位变换情况见 measurements。

## 从原格到交付行

- ledger.csv 给每个数值格一个 (record, field) 坐标。line_start/line_end 含表头和引号内换行。raw_value、raw_unit 是来源原串，prepared 是规范串，parsed 是换算前解析值。scale 和 offset 按角色给出，converted_value 是判界前值。state 为 ok、flag、missing、invalid、censored、out_of_range。flags 细分原因，basis 记录字典位置，手写配置须提供出处。output_record 为空表示整行未进入清洗表，final_value 为空且 output_record 非空表示交付了空值。source_id 可重复，不能代替 record。
- flags.csv 每个输入一行，flags 为去重标签数组，包括文本修正、数值规范、单位别名、实际换算、状态原因和行级决策。quality.json 的 records_by_flag 给出各标签的源行集合。issue_rows 只统计有字段问题的行。rows_with_any_flag 还包括格式、重复等标签。flags 与工单命名不同时须做显式映射。unit_crosswalk 按指标、列、原单位与实际系数列出来源格数、计算格数、交付数和示例行。measurements 的 arithmetic_conversions 只算发生非恒等换算的原始数值格，unit_alias_cells 为等价标签，remapped_numeric_cells 为单位字段变化且可计算的格。final_blank_reasons 将成品中的每个空测量格归入对应的状态。
- quality.json 中 balance 含所有行去向，包括零次项。cells 按源测量格计互斥状态。final_numeric 与 final_empty 按保留行的测量格计。inverse_checks 按可计算的候选格计，含处置前越界格。ledger.py 用 Fraction 按字典重新推导逆变换，核查界限和空值，再从落盘格式回读核销。它能发现计算与配置不符，字典本身的方向仍需同原工单核实。
- 多表拼接必须保存 (原文件, 原行, 原列) 到 record/field 的映射。保留源 ID 与规范键，确认同键行并非不同分面。纯格式变化、数值转换、置空和整行去向分开报告。报告表格及零分母处理可复用 qc.report。

## 验收

按实际合同写 checklist.json，例如

```json
{"keys":["case_id","summary.rows","summary.empty"],"files":["final.csv"],
 "compare":[{"stage":"stage","file":"final.csv","columns":{"published_mean":"mean","id":"src"},
 "facts":{"summary.rows":"output_rows","summary.empty":"fields.mean.final_blanks"}}]}
```

compare 是可选的多表列表。stage 相对执行目录，file 相对输出目录。先从快照重放，再按原序逐行逐字比较列；columns 是最终列到中间列的映射，省略时比较全部中间列。facts 将 result.json 数字与 quality.json 指定路径按相同类型核对。确需改序、舍入、重排或拆表的，按工单另写基于业务键的回读断言。keys 也可用路径分量数组表示含点字段。合同是 JSON Schema 时若环境有 jsonschema 则离线校验，否则只核对基本结构。简写合同若完全由 string、integer、number、object、array、boolean、null 或单项数组组成，按键树递归校验。混合文字合同时可在清单增加 types，例如 {"summary.rows":"integer"}。自然语言约束仍需逐条复查。


### 成品改名、重排、拆分或写入 JSON

下例演示把一个 stage 同时与两张交付表和一个内联数组核对。所有文件名、字段和状态均须按本例更换。

```json
{"keys":["case_id","summary.rows","summary.zeros","records"],"files":["final.tsv","held.csv"],
 "compare":[{"stage":"stage","facts":{"summary.rows":"output_rows"},"views":[
   {"file":"final.tsv","delimiter":"\t","columns":{"ID":"src","v":"mean","u":"unit"},
    "headers":["ID","v","u"],"key":["ID"],"numeric":["v"]},
   {"source":"lineage.csv","where":{"decision":"review"},"file":"held.csv",
    "columns":{"ID":"source_id"},"key":["ID"]},
   {"array":"records","columns":{"id":"src","value":"mean"},"key":["id"],"numeric":["value"]}
 ]}],
 "recount":[{"file":"final.tsv","delimiter":"\t","unique":["ID"],
 "facts":{"summary.rows":"rows","summary.zeros":["zero","v"]}}]}
```

- views 的 source 可取 clean.csv（默认）、ledger.csv、flags.csv、review.csv、lineage.csv、changes.csv。where 按来源列与文本值或文本值列表完全匹配。columns 左侧为交付列，右侧为来源列，务必映射所有科学字段。key 是交付列名数组，用于无序一一比较，缺键和重键会失败。省略 key 时按顺序对比。ordered 为 true 时还检查键序。numeric 指定按十进制精确比较的交付列，允许等值科学计数与空格位的空串/JSON null 对应。需要核对有效位时保留逐字模式。array 指向 JSON 对象数组，默认从 result.json 读取。不能用空字符串代替合同要求的 JSON null，另以类型校验把关。
- 自写流程也可只用 recount。从最终 CSV/TSV 重新计算 rows、["blank","列"]、["numeric","列"]、["zero","列"]、["count","列","取值"]、["distinct","列"]、["counts","列"]，按指定路径核对 result.json 或 report 指定的另一个 JSON 文件。counts 只包含实际出现的类别。可用 where 在原表中筛选指标后复算，unique 仍检查整表。unique 检查完整复合键，headers 检查列序。对需要舍入、带单位字符串或复合结构的交付，另写断言比较。
- Python 中可直接用 `reconcile.same(expected,actual,{"ID":"src","v":"mean"},key=["ID"],numeric=["v"])` 比较两个字典行列表。命令示例见 SKILL.md。把 verified.json 存在 /app/work，复核后按工单放入交付目录。用独立小样例手算至少一个转换、一个异常、一个重复和一个未改值，防止同一错误规则在运行与复核中重复使用。
