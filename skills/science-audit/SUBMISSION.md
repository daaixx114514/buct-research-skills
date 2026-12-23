# 科研数据复核与分析 · 1.1

本版以正式首版 #156789（正式分 74）为基线。运行文件（SKILL.md、scripts/audit.py、scripts/selftest.py、references/methods.md、examples/demo.py、examples/case.json、examples/input.csv）与首版逐字节一致；1.1 只重写本提交说明、补 requirements.txt 与 CHANGELOG.md 并更新公开链接，不改变运行行为。改动清单与运行文件哈希见 CHANGELOG.md。

## 好任务

科研人员在报告里看到“均值上升”时，需要知道重复测量算了几次、缺失是否进了分母、数据库筛选和绘图是否用了同一批观测。即使两个文件行数和唯一取值都相同，重复次数也可能不同。这个 Skill 把原始观测、清洗决定、分组统计、数据库结果和报告数字关联起来，供组会复核和更新数据后重算。

## 好作品

入口为 [SKILL.md](SKILL.md)，详细字段、算法和决策条件见 [方法说明](references/methods.md)。Agent 先读每例任务、字段字典、输出合同与原件，在工作目录编写对应的分析配方，调用 [audit.py](scripts/audit.py)。同一份配方生成表格、图、报告和结构化结果。可直接要求 Agent “按照本目录 SKILL.md 分析输入目录，逐条满足给定合同，保存能复跑的代码与证据”。

核心流程只用标准库；数值表与作图使用 NumPy、pandas、Matplotlib，标准模式校验可用 jsonschema 4，按需使用 SciPy、scikit-learn、openpyxl。优先用已有环境；缺包且环境允许时在独立虚拟环境安装。

```sh
python -m pip install -r requirements.txt
python -B scripts/selftest.py
python -B scripts/audit.py inspect examples <work>/inventory.json
python -B examples/demo.py examples <新输出目录>
python -B scripts/audit.py verify <新输出目录>
python -B <新输出目录>/run_case.py examples <另一空目录>
```

## 最小调用示例（合成演示数据）

本目录的示例输入、示例字典与以下示意输出均为自建合成数据，仅用于说明接口与完整流程，**不是正式案例结果**：

- 输入表 [examples/input.csv](examples/input.csv)：`id` 是含前导零的样本键，`arm` 是分组，`readout` 为 mg/L；示例字典见 [examples/case.json](examples/case.json)（`NA` 为缺失，`0` 合法）。
- 调用方式：`python -B examples/demo.py examples <新输出目录>`。
- 示意输出（**示例输出**，全部来自合成数据）：

```text
Example only: [{'arm': 'A', 'n': 2, 'mean': 1.0, 'sd': 1.4142135623730951}, {'arm': 'B', 'n': 3, 'mean': 6.0, 'sd': 2.0}] verified files 19
```

说明：7 条原始记录中 `id=02` 两条完全相同记录保留首条、排除 1 条，清洗表留 6 条；`03` 的 `NA` 不参与数值统计、合法零参与。A 组 2/3 条有效、均值 1.000、样本 SD 1.414 mg/L；B 组 3/3 条有效、均值 6.000、样本 SD 2.000 mg/L。示例 SQL 从清洗表派生演示数据库后独立聚合（演示用途，非独立外部数据源）。输出目录含 `raw/`、`raw_records.csv`、`clean.csv`、`statistics.csv`、`sql.csv`、`diff.json`、`crosscheck.sql`、`plot.png`、`report.md`、`result.json`、`steps.json`、`versions.json` 与脚本副本，`audit.py verify` 可回读全部产物哈希。

| 复核问题 | 运行后查看 | 判据 |
|---|---|---|
| 原值在哪，发生了什么 | raw/、raw_records.csv、rules.json、changes.json、steps.json | 每个更改可回到记录号，保留与排除行数守恒 |
| 分母与量纲是否正确 | clean.csv、profile_before.csv、profile_after.csv、statistics.csv、sql.csv、diff.json | 区分总数和有效数，同口径结果一致或解释差异 |
| 图、文、数是否吻合 | plot.png、report.md、result.json | 各组点数、单位、统计值、误差定义和引用一致 |
| 能否复跑 | run_case.py、audit.py、crosscheck.sql、versions.json、sha256.json | 文件完整，重新计算业务字段一致 |

表中为示例文件名。实际交付遵守原始案例合同。

## 好效果

在同一组可手算输入上做局部对照，方法及断言见 [selftest.py](scripts/selftest.py)。

- 将 0、2、缺失直接补零求均值得 0.666667。按字典统计有效观测得到 1，缺失仍可追踪。
- 两张表分别为 [1,1,2] 和 [1,2,2]。行数与去重集合检查均通过，多重集核验分别检出一条多出的 1 和 2。
- 故意把有效 n 从 2 改成 3，或移除全缺失组，SQL 复算均检出差异。更改清洗文件后，清单核验能定位被改文件。
- 固定种子生成 150、178、1030 和 10000 行数据，分别对总体及分组计算做双路核算。拒绝空表、重名列、行宽异常、无效编码与非法数，检查缺库、只读限制、除零和缺少交付文件。

以上为功能自测，本地 `scripts/selftest.py` 当前实测全部通过（PASS: parsing, audit, aggregation, multiplicity, anomalies, SQL, contract, file integrity, scale）。平台正式案例的质量、用时及相对基础 Agent 的增益由平台对照运行测量；1.1 不声称超过首版 #156789 的正式分 74。

## 依赖与安装

Python 3.10+。本机验证版本：Python 3.11.9、numpy 2.4.6、pandas 2.2.3、matplotlib 3.10.0；下限与可选依赖见 [requirements.txt](requirements.txt)。安装：

```sh
python -m pip install -r requirements.txt
```

优先使用预装环境；缺包且环境允许时在独立虚拟环境运行。

## 适用边界与异常处理

- 适用：可在内存处理的科研表格（CSV/TSV，其他格式先可逆适配）与本地 SQLite 的多步骤分析——导入、清洗、统计/模型、查询核对、图表与报告；大型分区数据、远程数据库与专门仪器格式需另写读取适配。
- 不承担：实验方案设计、样本量估算与论文写作；观察相关不作因果断言。
- 异常处置：空表、重名列、行宽异常、无效编码与非法数会被拒收或报错；缺库、只读限制、除零与缺少交付文件会被检查并记录；常数或有效量不足报「未定义」，不造 `p=0`；材料缺失、证据不足、执行错误、计算未定义与确实零行分别记录；不静默修改或掩盖异常，无法验证的部分单独列出并说明恢复条件。
- 输入不完整时保留可计算项与上一次有效产物，检查 `steps.json` 和失败步骤，修复后在另一空目录复跑。哈希校验只证明文件内容一致，分析口径与科学解释仍需人工复核。

## 版本与维护

版本记录、运行文件哈希与维护约定见 [CHANGELOG.md](CHANGELOG.md)。本版只补充提交说明、依赖声明、维护信息与公开链接；任何运行文件改动都需重跑自测与示例并更新哈希表。新增数据格式时补充包含异常值和手算期望的回归测试。

## 复跑与自查

- `python -B scripts/selftest.py`：内置自测（解析、审计、聚合、多重集、异常、SQL、合同、文件完整性与规模）。
- `python -B examples/demo.py examples <新输出目录>`：合成最小示例；`python -B scripts/audit.py verify <新输出目录>` 回读 19 个文件哈希。
- `python -B <新输出目录>/run_case.py examples <另一空目录>`：在空目录复跑并核对业务字段。
