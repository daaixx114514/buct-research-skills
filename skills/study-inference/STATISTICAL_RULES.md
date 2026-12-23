# 统计规范与异常处置

本文件把题面要求的七类具体情形与异常处置写成可逐条核对的规则，并标明本作品对应的流程、脚本入口与复核证据位置。规则中的行为均来自本目录的 `SKILL.md`、`methods.md`、`audit.py`、`infer.py`、`contract.py`，不依赖案例外的事实；正式运行以实际案例输入、数据字典与输出为准。

## 一　七类情形对照

| 情形 | 常见误用 | 本作品规则 | 对应入口与复核证据 |
| --- | --- | --- | --- |
| 缺失值 | 缺失当 0 参与计算；整行删除却不报删了多少；把合法 0 或空字符串一律当缺失 | 先按数据字典核对缺失码；`Run.numeric(d, col, missing=(...))` 只按声明的字面缺失码转空并写入 `changes.json`；`summarize` 每组同时保留 `rows`、有效 `n`、`missing`；`check_summary` 用独立 SQL 复核分母；缺失比例异常时单列不确定性与敏感性，不静默删除 | `SKILL.md`「统一分析底表」；`methods.md` 的 `r.numeric`、`summarize`、`check_summary`；输出 `changes.json`、`summary.csv`、`profile_before.csv`、`profile_after.csv`、`clean.csv` |
| 异常值 | 看到离群值直接删；小样本偏态硬套均值±3SD；不交代阈值与命中行 | `fences(d, fields, by=groups, k=1.5)` 按组计算线性插值四分位数与 IQR 栅栏，严格区间外仅标记、不删除；`IQR=0`、`n<4` 给出 caution；`r.edit` 的 `flag`/`exclude`/`replace` 逐个写入规则、字段、前后值与依据；有争议的异常同时给主分析与替代方案的 `n`、估计值变化与结论方向；改用物理边界、MAD 或 z 分数时披露 ddof、阈值与零尺度处理 | `methods.md` 的 `fences`、`r.edit`；`changes.json`、`fences.json`、`steps.json` |
| 重复记录 | 同值就判重复；不查重也不做敏感性；把技术重复或同配方跨龄期数据当独立样本 | 以数据字典主键或业务唯一键为口径，用 `d.duplicated(keys, keep=False)` 标出候选重复；保留、仅标记或排除均须写规则与变更记录；同值不能证明同一实验；同时报告全量与去重后敏感性；配对或重复测量先按唯一 ID 对齐并报告丢对数、差值分布，效应量改用 `Cohen dz` | `SKILL.md`「先定义问题」「统一分析底表」；`methods.md`；`infer.contrast(paired=True)`；`changes.json` |
| 统计假设 | 不检查就套 t 检验或 ANOVA；正态检验 p 大就认定正态或独立；三组数据做两两 t 检验不校正 | 先写清独立单位、目标量、组序方向、原假设、单双侧、α、置信水平与检验族；看分布、Q-Q、离群影响、组内方差与独立性证据；两独立组用 Welch `contrast`（差、SE、t、Welch df、双侧 p、t 区间、合并 SD 的 Cohen d）；单因素多组用 `one_way` 或 Welch ANOVA 配预定对比；多重比较先定义检验族，同时给原始 p 与 `adjust(ps, "holm" 或 "bh")`；常数或有效量不足报未定义，不造 `p=0`；不因正态检验不显著就断言独立或正态 | `SKILL.md`「统计与解释」；`methods.md`「按问题选方法」「推断」；`infer.py` 的 `contrast`、`adjust`、`one_way` |
| 图表选择 | 柱状图截断坐标轴；双轴误导；误差线不说明是 SD、SE 还是置信区间；不标分母与样本范围 | 分布用散点叠箱图；连续关系用散点，必要时分层；时序只连接同一主体；类别计数柱形图从零起；图中注明轴、单位、样本范围与误差线定义；保存绘图源数据与生成代码；逐项核对分组点数、范围、图例、误差线与报告数字一致；无中文字体时用可读英文轴与中文图注 | `SKILL.md`「统计与解释」；`methods.md`「图与报告」；`audit.Run.table` 保存源数据 |
| 代码运行 | 只在作者机器上能跑；依赖版本不明；随机种子未记录；修改后无法复跑出同一组数字 | 每次运行使用干净输出目录；`audit.Run` 把 `audit.py` 与处方脚本复制进输出目录；`versions.json` 记录 Python、SQLite 与包版本；bootstrap/置换保存种子、次数、无效重复与区间算法；分析脚本、参数与原始种子随产物保存；在空目录重跑核对主结果；`contract.py check` 回读合同字段、文件非空与 SHA-256；`r.finish` 写 `sha256.json` | `SKILL.md`「先锁定本例要求」「核对后再结束」；`audit.Run`、`audit.verify`；`contract.py`；`requirements.txt`；`versions.json`、`steps.json`、`sha256.json` |
| 数据库字段 | 单位不明硬算；把类别码当连续值；SQL 的 `AVG` 把非数值文本当 0；JOIN 基数或空键匹配出错 | 先看实际 DDL、`PRAGMA table_info`、`typeof` 分布、主键/外键与数据字典；只读 `mode=ro`、单条语句、参数化绑定、表名列名只从核实 schema 选取并用 `quote` 转义；核对 `COUNT(*)`、`COUNT(x)`、`COUNT(DISTINCT key)` 与 JOIN 基数及未匹配键；`compare` 与同口径 Python 复算（`decimals` 只作约定舍入，非通用容差）；区分原库结果与内存复算，保存 SQL、参数与实际结果；失败查询与空结果分开记录 | `SKILL.md`「统一分析底表」；`methods.md`「真实数据库与跨源校验」；`audit.Run.query`、`audit.compare`、`audit.quote`；输出 `*.sql`、`*.params.json`、`*.csv`、`source_diff.json` |

## 二　异常处置矩阵

| 情形 | 识别 / 触发 | 处置 | 输出与恢复 |
| --- | --- | --- | --- |
| 样本量不足 | 某组有效 `n<2`，或配对后完整对不足 | 不计算样本 SD 或推断，报告「未定义」；保留原始最小表与逐组 `n`；在 `uncertainty` 写明缺少什么 | 输出诚实部分结果与 `n`、`missing`；请求补数据或人工确认；不编造样本 |
| 组内方差为零 | 常量组；配对差值全相同 | `contrast` 抛 `ValueError`（`both variances zero` / `constant paired differences`）；`one_way` 抛 `no within-group variation` | 不返回 `p=0`、`t=±inf` 或 `F=inf`；报告组内无变异、检验不可用；改用可验证的描述统计或精确/置换方法并披露条件 |
| 缺失比例过高 | `summarize` 显示某组 `missing` 占比高，或缺失机制未知 | 报告每组 `rows/n/missing` 与缺失机制不确定性；比较主分析与替代方案（如完整配对、补充方案）的有效 `n`、估计与方向是否一致 | 分层披露缺失与限制；不可比时不强行下推断结论，标为需人工确认 |
| 统计假设不成立 | 分布明显偏态、方差不齐、离群影响大、存在分组混杂或非独立 | 改用与设计匹配的稳健方法（Welch、秩方法、置换/ bootstrap、分层或成对/分组分析），说明检验对象与分布条件；主分析与敏感性分析分开 | 保存诊断图/数值与替代结果；标注不适用条件与剩余不确定性 |
| 字段单位不明 | 数据字典缺失、字段名/单位/缺失码/类别码无法确认 | 先追问或回到原始文件与字典核对；不猜单位、不硬算；未确认前只做与口径无关的纯描述并标明待确认 | 在 `sources`/`uncertainty` 记录缺口与需要确认的问题；确认后再换算与推断 |
| 数据库连接失败 / 查询失败 | 数据库打开失败、SQL 报错、超时或返回非表格结果 | `Run.query` 保存 `.sql` 与 `.params.json`，记录 `query_failed` 事件与实际异常；区分失败查询、空结果与成功零行；不改用内存或示例数冒充库结果 | 保留失败日志与可验证部分，标明恢复条件（连接/权限/表名）；按实际证据决定是否降级为部分完成 |
| 材料缺失 / 无法验证 / 执行报错 | 文件缺失、合同字段无法核验、工具不可用或运行报错 | 三类情况分开记录；保留可验证部分与恢复条件；不用示例值代替实测；遵循不静默修改或掩盖异常 | `result.json` 的 `status`、`uncertainty`、`changes` 与 `failure.json`（如触发）如实写明 |
| 输出合同校验失败 | `contract.py check`、`Run.finish` 或 `validate` 报缺字段、类型不符、文件为空或哈希不符 | 指出具体键、类型或文件；修复后重跑相关步骤并重新回读；只声明实际完成的检查 | 保留 `checklist.json`、`verified.json`、`sha256.json` 与修复后的 `result.json` |

## 三　不确定性、主观判断与金标准

- **数值、结构或操作结果**：保留可复核金标准（原始文件快照与 SHA-256、SQL 与绑定参数、复算脚本与种子、`versions.json`）、日志（`steps.json`、`changes.json`）与版本记录（`requirements.txt`、`CHANGELOG.md`、`sha256.json`）。报告显示值四舍五入，未舍入值随产物保存。
- **主观判断**（方法选择理由、可接受解释范围、是否值得纳入报告）：写明来源片段定位、可接受范围与不确定性，并单独标出需要人工确认的环节；不由单次显著性代替实际意义判断。
- **不把统计显著写成证明有效**：区分统计显著与实际意义，区间不解读为个体取值范围，观察相关不作因果断言，不适用条件与剩余不确定性随结论一并写出。

## 四　与示例的关系

`examples/` 中的输入与输出均为自建合成演示值，只用于说明接口与流程，不是正式案例结果；本文件中的规则与异常处置以 `SKILL.md`、`methods.md` 和脚本实际行为为准。`FAILURE_CASES.md` 汇总了试验中观察到的真实误用与对应防错规则。
