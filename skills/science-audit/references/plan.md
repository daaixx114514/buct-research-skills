# 计划字段和分析选择

程序将 INPUT 下的 case.json 视作任务身份来源。所有表格和数据库路径相对 INPUT。PLAN 是本次任务的配置，OUTPUT 需为空。执行仅需 Python 3.10+、NumPy 和 pandas；图形需 Matplotlib，额外推断按方法导入 SciPy、statsmodels 或 scikit-learn。离线环境先查现有依赖。不要为了运行示例改变题目的工具限制。

## 数据、查询与清洗

- input 指 CSV、TSV 或文本表。reader 可传 sep、encoding、header；无表头时写 header=false 及 names。数据库主输入可改为 `"primary_sql":{"db":"data.db","sql":"SELECT ... ORDER BY ...","params":[]}`，使用可复现的排序并保留原键。sources 是要保留的相关字典、任务或其他获准快照的相对路径列表。未经许可的原件仅记录标识和哈希，按需调整 snapshot。
- dictionary 为实际字段映射和规则出处。numeric 是列名到配置的字典，如 `{"mass":{"missing":["","NA"],"factor":0.001,"rule":"dictionary row 3, mg to g","min":0}}`。先识别原始缺失，再乘 factor、加 offset，最后检查 min、max。非法数字默认报错，只有字典允许时 strict=false 转空并记录。区间外只标记。禁止把 ID、类别编码或真零当连续变量或缺失。空白分组需明确是否保留。
- groups 是分组列数组，无分组用 []。values 是要汇总的数值列，必须出现在 numeric 中。避免将组名直接命名为 rows、n、mean、sd、q1 等统计列保留名，冲突时先建立可逆映射。units 为各指标单位。keys 仅据可靠联合键填写。原始全字段相同的重复默认保留；工单允许时设 drop_identical=true 并给 duplicate_reason。其余同键冲突、未知缺失按实际任务扩展配方。IQR 默认组内 k=1.5，只生成标记和剔除前后均值敏感性表，必要时设 within_group=false 或修改 iqr_k。不得映射 flags 为必删。
- queries 为真实数据库任务数组。例 `{"db":"observations.db","sql":"SELECT arm,COUNT(*) AS rows,COUNT(y) AS n,AVG(y) AS mean FROM obs GROUP BY arm ORDER BY arm","params":[],"compare":"summary","columns":["arm","rows","n","mean"],"decimals":9}`。仅在原库与清洗后范围相同且只选一指标时这样比较。比较目标可为 raw、clean、summary，rename 将 SQL 列映射为左表列名，cast_numeric 对指定列两侧严格转数值。只取数时省略 compare。参数化查询配 ? 与 params。原库 AVG 对非法文本可能计零，先查 typeof。每条保留独立 SQL、参数、完整 CSV 和差异。facts 的 preview 最多 12 行，不能冒充全表。要求完整内联时读取完整 CSV。
- plot 为 `{"kind":"interval","y":"字段"}` 画原点、均值与 ±1 样本 SD；`{"kind":"scatter","x":"字段","y":"字段"}` 画成对完整点。labels 可改轴名，units 设单位。x 与 y 均先声明为 numeric。plot=false 跳过默认图。指定箱图、热图、区间、拟合、中文字体、多面板时复制脚本替换 picture 并保留绘图底表和图元回读。分组过多应分面。图例按实际样本和顺序核对。

## analyses 按需选择

每项使用唯一英文 name、kind 和 fields，保留入选与排除行号。程序按任务所需列取完整记录。先确定独立单位、设计与假设，再选方法；没有指定或必要时不额外堆模型。下列仅示意字段位置。

```json
[
  {"name":"association","kind":"spearman","fields":["age","strength"]},
  {"name":"comparison","kind":"welch","group":"arm","levels":["A","B"],"fields":["response"]},
  {"name":"model","kind":"ols","fields":["x1","x2"],"target":"response"},
  {"name":"projection","kind":"pca","fields":["a","b","c"],"components":2},
  {"name":"estimate","kind":"regression_cv","fields":["x1","x2"],"target":"response","cluster":"batch","folds":5,"seed":721}
]
```

- 关联用 pearson 或 spearman。检查散点、非线性、分层和异常影响，报告有效 n、系数与双侧 p，Pearson n>3 且支持时输出 Fisher 区间。Spearman 小样本用适当置换法补充。常数输入不作推断。
- 两独立组 welch 按 levels 第一组减第二组，报告差和区间、自由度、p 与效应。配对时禁止直接用独立组接口，按键唯一配对后调用 infer.contrast(a,b,paired=True)。多组可选 anova、welch_anova 或 kruskal。分布诊断与中位数中心 Levene 仅作辅助。对比族用 infer.adjust(ps,"holm") 或明确采用 "bh" 处理，保留原 p 与调整值；不得把总体显著外推到每一对。
- ols 要求满秩、显式选择预测列，默认含截距及 HC3 协方差，可指定 covariance。检查残差、异常影响、非线性、异方差、共线性及聚类依赖。pca 对全部所选特征做总体 SD 标准化，区分方向向量、载荷和得分。不得将类别代码放进连续特征。
- regression_cv 用折内标准化的 Ridge 与同折训练均值对照；classification_cv 用折内标准化的逻辑回归与多数类对照。分类分层，回归打乱，存在重复主体时指定 cluster 强制 GroupKFold，核查每折训练标签和各组覆盖。保存逐行折号、观测、预测、基线、混淆矩阵或误差。若任务指定拆分、模型、时间先后、超参或缺失策略，修改配方完全遵守，不把默认交叉验证替代指定任务。

## 结果映射

使用前通读实际 output_contract。bindings 内允许嵌套字典和列表。只有单键对象 `{"$ref":"summary.0.mean"}` 才解析为计算值，路径按点分隔，数组从 0 起。可引用 facts.json 的 summary、checks、analysis、queries、sources、counts、caption、figure、uncertainty、errors、sensitivity 等；直接文本仅用于有依据的讲解和定位。required 是从原要求列出的顶层必需键，artifacts 是实际要求的文件名。强制写入 case_id。原合同使用其他状态枚举、非标准结构、逐条证据表时，调整配方，不能把工具的字符串状态当作平台约定。标准 JSON Schema 有 jsonschema 时完整校验，否则做离线子集核验；自然语言要求必须逐条确认。脚本不自动判定科学论证是否充分。

未设 bindings 时先保存部分结果与 facts，不会生成完成清单。可据此补充计算、逐条说明和格式，换空目录重跑。查询/方法/制图失败进入 errors，状态 partial；跨源差异、区间外和重复键进入待核查状态 review。保留已完成项，将影响范围和下一步写入报告。若文件本身缺失，单独保留缺失说明并按允许格式交部分结果。执行 verify 只证明文件内容与哈希一致，需同时核查分析正确性与复跑一致性。
