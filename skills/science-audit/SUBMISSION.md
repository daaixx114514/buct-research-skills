# 科研数据复核与分析 · 1.0.0

## 好任务

科研人员在报告里看到“均值上升”时，需要知道重复测量算了几次、缺失是否进了分母、数据库筛选和绘图是否用了同一批观测。即使两个文件行数和唯一取值都相同，重复次数也可能不同。这个 Skill 把原始观测、清洗决定、分组统计、数据库结果和报告数字关联起来，供组会复核和更新数据后重算。

## 好作品

入口为 [SKILL.md](SKILL.md)，详细字段、算法和决策条件见 [方法说明](references/methods.md)。Agent 先读每例任务、字段字典、输出合同与原件，在工作目录编写对应的分析配方，调用 [audit.py](scripts/audit.py)。同一份配方生成表格、图、报告和结构化结果。可直接要求 Agent “按照本目录 SKILL.md 分析输入目录，逐条满足给定合同，保存能复跑的代码与证据”。

核心采用 Python 3.10+、NumPy 1.24+、pandas 2.0+ 和内置 SQLite。示例作图用 Matplotlib 3.7+，标准模式校验可用 jsonschema 4，按需用 SciPy、scikit-learn、openpyxl。优先用已有环境。缺包且环境允许时，在独立虚拟环境运行下列命令。脚本和微型输入均为本作品编写，示例为合成数据，无需联网取数据。

```sh
python -m pip install "numpy>=1.24" "pandas>=2" "matplotlib>=3.7" "jsonschema>=4"
python -B scripts/selftest.py
python -B scripts/audit.py inspect examples inventory.json
python -B examples/demo.py examples demo-out
python -B scripts/audit.py verify demo-out
python -B demo-out/run_case.py examples replay-out
```

**最小调用示例，仅演示接口。** [输入表](examples/input.csv) 的 id 是含前导零的样本键，arm 是分组，readout 为 mg/L。按 [示例字典](examples/case.json) 保留同一 ID 完全相同记录的首条，NA 不参与数值统计，零参与。7 条原始记录中排除 1 条重复，清洗表留 6 条。A 组 2/3 条有效，均值 1.000、样本 SD 1.414 mg/L。B 组 3/3 条有效，均值 6.000、样本 SD 2.000 mg/L。示例 SQL 从清洗表独立聚合，正式输入含数据库时直接查询原库。

| 复核问题 | 运行后查看 | 判据 |
|---|---|---|
| 原值在哪，发生了什么 | raw/、raw_records.csv、rules.json、changes.json、steps.json | 每个更改可回到记录号，保留与排除行数守恒 |
| 分母与量纲是否正确 | clean.csv、profile_before.csv、profile_after.csv、statistics.csv、sql.csv、diff.json | 区分总数和有效数，同口径结果一致或解释差异 |
| 图、文、数是否吻合 | plot.png、report.md、result.json | 各组点数、单位、统计值、误差定义和引用一致 |
| 能否复跑 | run_case.py、audit.py、crosscheck.sql、versions.json、sha256.json | 文件完整，重新计算业务字段一致 |

表中为示例文件名。实际交付遵守原始案例合同。使用场景为可在内存处理的科研表格和本地 SQLite。大型分区数据、远程数据库和专门仪器格式需另写读取适配。输入不完整时保留可计算项，区分缺材料、证据不足、执行错误。检查 steps.json 和失败步骤，修复后换空目录复跑。复跑需同版原始材料。哈希校验仅证明文件内容一致，另需审查分析口径与科学解释。

## 好效果

在同一组可手算输入上做局部对照，方法及断言见 [selftest.py](scripts/selftest.py)。

- 将 0、2、缺失直接补零求均值得 0.666667。按字典统计有效观测得到 1，缺失仍可追踪。
- 两张表分别为 [1,1,2] 和 [1,2,2]。行数与去重集合检查均通过，多重集核验分别检出一条多出的 1 和 2。
- 故意把有效 n 从 2 改成 3，或移除全缺失组，SQL 复算均检出差异。更改清洗文件后，清单核验能定位被改文件。
- 固定种子生成 150、178、1030 和 10000 行数据，分别对总体及分组计算做双路核算。拒绝空表、重名列、行宽异常、无效编码与非法数，检查缺库、只读限制、除零和缺少交付文件。

以上为功能自测。平台正式案例的质量、用时及相对基础 Agent 的增益由平台对照运行测量。维护时，在本目录修订代码、规则与版本号，运行自测及示例复跑，新增数据格式时补充包含异常值和手算期望的回归测试。
