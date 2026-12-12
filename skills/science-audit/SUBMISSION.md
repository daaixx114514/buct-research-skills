# 科研多步骤数据分析 · 2.0

## 好任务

清洗时把一个观测从 2 误写成 200，之后所有均值、图和报告都可能相互吻合。此时对清洗表再求一次均值无法发现问题。另一个常见错误是分母正确、图中误差线取错。这个 Skill 面向能取得原始表格、字段字典或本地 SQLite 的科研复核，分别回答三件事。

1. 每条纳入记录能否由原值和已批准规则重建？
2. 每个组、每个指标的统计值是否可由另一套算法复算？
3. 图文、实际查询、结构化结果和可运行代码能否一起交回？

主要场景是有明确约束的矩形科研数据。重复测量设计、领域单位、因果识别和实际研究问题由任务与字典决定。

## 好作品

入口为 [SKILL.md](SKILL.md)。读完任务和原始材料，按 [计划接口](references/plan.md) 填写一份计划。标准任务可直接执行，特殊任务用 [底层接口与统计决策](references/methods.md) 扩展。无需联网取数。

| 文件 | 实际工作 |
|---|---|
| scripts/audit.py | 只读检查原库、快照、变更重放、逐字段核销、缺失与离群诊断、多重集比较、输出合同和哈希检查 |
| scripts/flow.py | 读取计划，按同一组计算对象生成统计表、真实查询、图元数据、图、报告和按字段绑定的 JSON |
| scripts/analysis.py、scripts/infer.py | 运行显式选择的检验、效应估计、相关、回归、降维与按折对照，报告入选和排除的记录 |
| examples/ | 合成示例的字典、CSV、计划及手写配方案例 |
| scripts/regression.py、selftest.py、integration.py、transfer.py | 故障对照、边界测试、端到端测试与本机数据迁移复跑 |

**最小示例**。Python 3.10+。在本目录使用已有依赖，或在允许安装的隔离环境中执行以下命令。前三个包足以运行最小示例，其他包用于扩展分析和完整模式校验。

```sh
python -m pip install "numpy>=1.24" "pandas>=2" "matplotlib>=3.7"
python -m pip install scipy statsmodels scikit-learn jsonschema
python -B scripts/flow.py examples examples/plan.json demo-out
python -B scripts/audit.py verify demo-out
python -B demo-out/run_case.py examples replay-out
```

示例输入 7 行，按给定 ID 与完全重复规则保留 6 行。A 组 2/3 个有效观测，均值 1.000、样本标准差 1.414 mg/L；B 组 3/3 有效，均值 6.000、样本标准差 2.000 mg/L。示例只做描述统计。raw/、raw_records.csv 和 changes.json 保留原件、稳定行号和修改依据。reconciliation.json 核对清洗结果。statistics.csv、aggregate_check.json 与 sensitivity.json 给出统计复核和标记影响。plot_data.csv 的 rid 对应原始观测。figure.png、figure.svg、report.md、facts.json 和 result.json 可沿同一行号复查。提供真实数据库时另存 .sql、绑定参数、完整结果与差异。

内存 SQLite 以独立聚合函数计算样本标准差和线性插值四分位数。与 pandas 结果按分组键外连接，核对缺组和十项统计。图上散点、样本量及均值误差线端点由实际绘图对象回读。分组回归交叉验证明确阻止同一聚类跨折，同一拆分下计算简单基线。不能用预测性能代替因果证据。

## 好效果

**版本对照**。用同一组 7 行合成观测逐项注入 9 种故障。初版与新版均通过两项正常对照，包括正常录入和有依据的数值更改。以下为本地检出数。

| 故障 | 1.0 | 2.0 |
|---|---:|---:|
| 错误分母、均值、最大值和整组遗漏 | 4/4 | 4/4 |
| 样本 SD、中位数、上下四分位数被更改 | 0/4 | 4/4 |
| 未登记的 2 改为 200 | 0/1 | 1/1 |
| 合计 | 4/9 | 9/9 |

```sh
python -B scripts/regression.py
python -B scripts/selftest.py
python -B scripts/integration.py
python -B scripts/transfer.py transfer-out
```

将 [1.0 固定版本](https://github.com/daaixx114514/buct-research-skills/tree/b0e0b77515f6579361170fe2fe8e2207110b5427/skills/science-audit) 的 scripts 目录作为 regression.py 的额外参数即可复跑旧版对照。每次选新输出目录，检查运行日志、依赖版本和首个差异。更新算法时同步更新规则、计划和负例断言。

**跨源和迁移检查**。180 行合成观测运行 10 种方法，SQLite 中仅更改一条记录后，差异表定位到该条记录。查询不存在的表时保留统计结果并报告部分完成。另用本机 scikit-learn 自带 Iris（150 行）和 Wine（178 行）测试，分别复核 12、39 个组与指标组合。两例的清洗表、统计表、绘图底表、逐折预测及结果 JSON 都与复跑逐字节相同。本地数据库为样例表的副本，用于验证查询和跨源故障识别。

以上测试衡量代码行为。正式案例和基础 Agent 的质量、用时对照由平台完成。自测不代表正式分数。日志重放能发现未经登记的更改，无法自动判断一条已登记规则是否符合科学语义。请依据原字典审查。恒定目标、不可用分析字段、缺失数据库等情况应保留错误和可用结果。若合同不允许空字段，查看 contract_failure.json 后按实际合同恢复。
