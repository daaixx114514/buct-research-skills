# 调用、取证和统计决策

## 接口速查

Python 3.10+，核心采用 pandas、NumPy 和标准库 SQLite。依赖与运行命令见根目录 SUBMISSION.md。`audit.py` 与案例配方放在同一目录即可重跑。`Run` 的文件名参数使用输出目录内的相对路径。每次运行使用干净的输出目录，避免混入旧结果。`r.table(name, df)` 保存 UTF-8 CSV、字段顺序、行数和 SHA-256；`r.json(name, data)` 原子替换 JSON；`r.event(step, **info)` 登记参数与计时。

```python
# 按字典选定 x / keys / groups / values / tokens，先核实类型
r.numeric(d,x,missing=tokens,strict=True)
dups=d.duplicated(keys,keep=False)
r.edit(d,dups,None,None,"candidate duplicate key","flag")
audit=fences(d,values,by=groups,k=1.5)
r.json("fences.json",audit)
flagged={rid for f in audit for rid in f["flagged"]}
r.edit(d,d._rid.isin(flagged),None,None,"outside recorded IQR fences","flag")
d=r.clean(d)
s=r.table("summary.csv",summarize(d,groups,values))
qc=check_summary(d,groups,values,s)
r.json("aggregate_check.json",qc)
if not qc["match"]: raise ValueError("Check denominators and keys")
```

- `read(path,sep=",",encoding="utf-8-sig",header=True,names=None)` 严格读入单字符分隔表，保留字符串、前导零和缺失码。无表头时设 header=False 并按字典传 names。对行宽异常、空行、编码失败先定位原行，保留拒收清单及原因再继续。Excel 用 pandas.read_excel 指定 sheet_name，原始层保留字符串，核对合并表头和单位行。profile 里的 finite 仅描述可转换数，不能据此将 ID 当测量值。
- `r.numeric` 按去空白后的字面值匹配缺失码，非法数默认报错并记原值。仅在允许时 strict=False 转空并单列计数。需转换带单位文本时先做格式核验。`r.edit(d,mask,col,new,rule,action)` 使用同索引布尔掩码。replace 原位替换，flag 仅标注，exclude 需接回 `d=r.edit(...)`。changes.json 的 rid 对应 raw_records.csv 的 _rid，记录 action、field、before、after、rule。原始文本与数值类型转换另见 raw 和 steps。列名与保留字段冲突时先建可逆映射。
- `fences` 按组计算线性插值四分位数，严格小于 Q1−k·IQR 或大于 Q3+k·IQR 标记，默认不删除。说明阈值、命中行与例数、各列重叠和唯一行并集。IQR=0、小样本、偏态、混合总体要单独解释。按题要求改用物理边界、MAD 或 z 分数，披露 ddof、阈值、零尺度处理。对有争议的异常、重复和缺失比较主分析与替代方案的 n、估计值变化及结论方向。禁止把合法零值统一作缺失。
- `ratio(d[a],d[b])` 返回商与无效掩码，分母零、缺失、无穷单列原因。分组比例区分总和之比与个体比值均值。`summarize` 按列排除缺失，保留缺失组，样本 SD 使用 n−1，n<2 时 SD 未定义。`check_summary` 对每组每指标另用 SQLite 核算总数、有效数、缺失数、均值、最小、最大、样本标准差、中位数和上下四分位数，容差 rtol=1e-10、atol=1e-12。样本标准差由标准库独立复算，分位数由排序后线性插值得到。另抽样核对源行和分母。单独列出题目指定但未出现的类别。

## 真实数据库与跨源校验

先看 inventory 中实际 DDL、PRAGMA 与行数。核实主键、外键、唯一性、NULL、typeof 分布和数据字典，必要时用只读 PRAGMA integrity_check / foreign_key_check。表名列名只从核实的 schema 选，使用 audit.quote 转义。过滤值用占位符。

```python
# sql 和 params 根据任务编写，name 对每条查询唯一
sql_rows=r.query(relative_db,sql,params,name="group_query")
# 两侧都先对齐业务字段、类型、单位、样本范围和舍入
diff=compare(python_rows,sql_rows,aligned_columns,decimals=10)
r.json("source_diff.json",diff)
```

数据库以 mode=ro 打开，单条语句，有约 30 秒进度中断。query 保存 .sql、.params.json 和 .csv。失败日志含实际异常，空结果与失败分开判定。SQLite 的 AVG 可把非数值文本计作零，先检查 typeof 和文本取值。比较 COUNT(*)、COUNT(x)、COUNT(DISTINCT key) 与清洗表的范围。核对 JOIN 基数与未匹配键，注意 pandas 的空键可能互相匹配，SQL NULL 不等。分组筛选区分 WHERE 与 HAVING；区间写清开闭；排序加稳定次键，保留并列规则；除法用实数与 NULLIF。完整原始表对原始表，过滤结果对同一规则的过滤结果。不要对不同阶段直接宣称一致。

compare 比较各值组合出现次数，顺序不影响结果。decimals 仅用于约定的舍入，非通用容差。唯一键存在时另做 outer merge(validate="1:1",indicator=True)，对浮点按题目精度用 isclose，列出不符键、双方值和最大差。无稳定键时报告多重集差异及重复次数，无法唯一定位的差异保留不确定性。对无主键的数据库说明排序和行定位限制。

## 按问题选方法

**实测数据优先**。保留材料的来源、版本、单位和字典定位。以下仅用于与真实材料吻合时的检查。
- 配比与强度表中，区分掺量、龄期、强度及各自量纲。零掺量可能有意义。按字典区分水灰比与水胶比，核实胶凝材料范围。不同龄期或同配方重复测量会影响独立性，报告分层与混杂。连续强度通常是回归目标。
- 花部测量先核查实际物种名、单位与版本，尤其是 Bezdek 变体。保留原标签和映射，测量相同不能证明样本重复。整体相关和物种内相关可能方向不同。
- 葡萄酒化学测量中先核实类别码含义、表头有无、各指标尺度和单位。类别码通常作名义变量，不能直接当连续质量分数。降维前说明中心化和尺度，报告解释方差、载荷和符号可翻转性。禁止把外部同名数据替换进来。

**推断**。先写清实验单位、组别、配对或聚类、目标量、原假设、方向和 α。核对每组 n、独立性依据、残差图或 Q-Q、离群影响和方差差异。单靠正态性检验不能证明可用。两独立组均值差可用 Welch t，报告差值方向、SE、自由度、双侧 p、置信区间；同一对象前后测用配对差值。多组考虑普通或 Welch ANOVA 与相应事后比较，秩检验说明检验对象和分布形状条件。多指标或多对比先定义检验族，保留原始 p 与 Holm 或 BH 调整值和效应量；零方差、自由度不足、样本太小时以描述统计和限制为主。置换和 bootstrap 以独立单位抽样，保存种子、次数与区间算法。

**相关和预测**。成对有效样本数与方法同时输出。对相关性检查线性、单调、异常影响和组间混杂，报告效应、区间及不确定性，避免因果推断。模型仅在题目要求时做。将数据拆分固定到行号，重复实体或重测用成组切分，时间预测按时间顺序，分类视条件分层。把插补、标准化、选择和拟合全部放在训练折内部；调参用内层验证，保留独立评估。与同一划分的简单基线比较。回归给带单位 MAE/RMSE、R² 和残差，分类给标签顺序、混淆矩阵、宏平均 F1 与类别召回。保留逐行预测、折号、种子、参数和误差分析；样本不足时缩减方法并说明。

**图与报告**。分布用散点叠箱图，连续关系用散点及必要的分层，时序只连接同一主体，类别计数标注分母。注明轴、单位、样本范围、误差线是 SD/SE 还是指定置信区间。计数条形图从零起，缺失不连接，避免双轴误导。无中文字体时用可读英文轴及中文图注。保存绘图源数据和生成代码，核对分组点数、范围、图例、误差和报告数字。每项结论写“数值及精度、文件与行列、计算依据、限制”。主观判断同时给出来源片段定位和可接受解释范围。
