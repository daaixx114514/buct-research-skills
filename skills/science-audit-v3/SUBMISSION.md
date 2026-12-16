# 科研多步骤数据分析 · 3.2

## 好任务

把原始表、登记库和一段研究要求变成一份可以复跑的组会报告。一个容易漏掉的问题是，绘图时误用了另一个批次，样本数甚至均值仍可能对得上。另一个问题是表格更新后，报告沿用旧数值。这里让一条关键结论能够反查到统计行、绘图观测、数据字典和原始记录。

适用于有明确列含义、观测单位和处理约定的科研表格，包括 CSV、TSV、Excel、JSON 记录和本地 SQLite。字典没有说明的单位、重复测量是否独立、冲突来源的优先级需要研究者或调用方判断。

## 好作品

入口为 [SKILL.md](SKILL.md)，接口见 [使用说明](references/usage.md)。复制 [最小配方](examples/run_case.py)，按当前任务写取数和交付部分。主表保留稳定记录号，辅助表做连接基数核对，重放每次改值和排除。比较原库时保留查询和两侧多余记录的次数。清洗结束后在副本派生变量，只对实际进入分析的那批观测做计算。

统计表以 pandas 生成，再由内存 SQLite 及独立聚合函数复算行数、有效数、缺失数、均值、极值、样本标准差、中位数和两个四分位数。绘图可绑定同批统计表，回读散点与误差线并输出逐点底表。报告数字从已落盘的统计行按键选取，检查登记过的关键句和结果字段。若源文件、统计文件或绘图文件在封存前变化，停止交付并留下原因。复跑时从原件快照重建结果。

**本地示例**。Python 3.10+，本地测试使用 3.11、pandas 2.2.3、NumPy 2.4.6、Matplotlib 3.10.0。基础示例只需以下三个包。所有配套代码均随包提供，运行时无需下载数据。

```sh
python -m pip install numpy pandas matplotlib
python -B examples/run_case.py examples demo-out
python -B scripts/recheck.py demo-out --replay replay-out
```

示例文件 examples/input.csv 有 7 行，含同一 ID 的重发、真实零值和缺测。按 examples/case.json 保留 6 行。A 组有效数 2/3、均值 1 mg/L，B 组有效数 3/3、均值 6 mg/L。示例差值为 B 减 A，等于 5 mg/L。可将 input.csv 复制到另一份示例目录，更改单条有效观测后在新目录运行，检查表、图和结果是否随之更新。

**复核路径**。raw/ 保存原件，raw_records.csv 和 changes.json 记录原值及变更。clean.csv、stats.csv、stats.check.json、stats.iqr.json 分别提供清洗表、统计、复算和异常值敏感性。concentration_data.csv、PNG 和 SVG 对应示例图。report.md 与 result.json 给出结论，facts.json 和 coverage.json 记录选数键和链接。execution.json 汇总输入哈希、环境、操作和检查，steps.json 提供步骤日志，run_case.py 可独立调用。查询失败时先核对表结构、路径、类型和权限，查看 failure.json 和部分结果。再次执行选择新目录。

## 好效果

在同一台机器上使用相同输入与故障构造，逐个运行不同版本的实现。下表的分子为本地检出或正确处理的项数。

| 检查 | 对照 | 3.2 |
|---|---:|---:|
| 统计量、原始值改动、快照变化及必填字段遗漏 | 1.0 为 4/14，2.0 为 9/14 | 14/14 |
| 列名、顺序、增列、缺失、更新数值、键冲突及单位等输入变化 | 本次迭代起点 8/10 | 10/10 |
| 换组、换值、漏点、重复行号、过期图文或错误结果值 | 本次迭代起点 1/9 | 9/9 |

原值和已登记修改两项正常对照都能通过。图文核对也放行正常输入和仅打乱行序的输入。跨源例中换成已声明中文列名后可继续运行，质量单位从 mg 换成未声明的 g 时中止。另以两组独立编制的本地合成任务测试跨库筛选和配对分析，2.0 与本版均通过 21 项核心检查。该对照显示的提升集中在故障识别和输入适配。

```sh
python -B scripts/selftest.py
python -B scripts/regression.py
python -B scripts/shift.py
python -B scripts/consistency.py
```

regression.py 可将 [1.0](https://github.com/daaixx114514/buct-research-skills/tree/b0e0b77515f6579361170fe2fe8e2207110b5427/skills/science-audit) 或 [2.0](https://github.com/daaixx114514/buct-research-skills/tree/5dd5dec7192da527b80f92f0f6af6f6f2ccc9cbd/skills/science-audit) 的 scripts 路径作为唯一参数。后两项的对照为本地开发快照，测试程序可在本版上复跑。每次更新保留正常对照，先查看首条差异，再核对规则与接口。

**迁移复查**。使用 UCI 公开原始包的 [Iris](https://archive.ics.uci.edu/dataset/53/iris)（bezdekIris.data）、[Wine](https://archive.ics.uci.edu/dataset/109/wine)、[Concrete Compressive Strength](https://archive.ics.uci.edu/dataset/165/concrete+compressive+strength)，共 1,358 行。三例分别核对 12、39、9 个组与指标组合的均值及有效数，复跑分别有 32、32、30 个可比文件字节一致。排除计时记录、运行版本、原件和 SVG 元数据等。数据库副本在本地从表格生成，只用于检查跨格式查询。按以下方式使用自己取得的原始包，不在作品中分发数据。

```sh
python -m pip install scipy scikit-learn xlrd openpyxl statsmodels jsonschema
# cache 下放置 iris.zip、wine.zip、concrete.zip
python -B scripts/portable.py cache transfer-out
```

本地检查不能替代平台的同条件 Agent 对照。错误但内部一致的领域规则可能通过复算。自定义图的科学含义和未绑定的文字仍需人工检查。
