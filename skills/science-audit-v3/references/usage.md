# 配方接口与统计选择

`s` 为 examples/run_case.py 中的 Study。所有输入相对于 INPUT，所有产物相对于新的 OUTPUT。使用 Python 3.10+。安装基础包可执行 `python -m pip install numpy pandas matplotlib`。受限环境先检查现有版本，不默认联网。打不开表时保留原件，先核对实际格式与编码。

## 读入、变化和记录粒度

- `d=s.load("x.tsv")` 自动识别 TSV。其他分隔符传 sep，编码传 encoding。无标题传 `header=False,names=[...]`。CSV 全部按原文本读，空白物理行默认跳过，`skip_blank=False` 可严格查错。行号 _rid 从 1 起计有效数据记录。Excel 传 `sheet="Obs"`，表头在第 3 行加 `skiprows=2`（CSV 也支持），xls 用 xlrd，xlsx 用 openpyxl。留意数字单元格的显示格式与真实值不同。JSON 数组可传 `records=["payload","observations"]`，另支持逐行对象。
- 多批数据换过列名时，用 `s.load("batch.csv",aliases={"id":["样本号","Specimen"],"y":["强度 (MPa)"]})`；保留原始快照和 fields.mapping.json。每个目标名自动加入可选名。只折叠空白，区分大小写和单位；缺失、多选或同一列映射两个字段会报出具体冲突。第二张表用 `s.align(aux,aliases,name="auxiliary")`。单位不同的别名先分开读取，再显式换算。
- 第二张表 `aux=read(s.source("lookup.csv"))`。内嵌表可用 `s.begin(pd.DataFrame(s.case["data"]), "case.json#/data")`。每次 study 对一个主表记账。源字段名重名、含 _rid、与统计列名冲突时先显式重命名，保存原名映射。字典未嵌在 case.json 时用 `s.source` 取原件并在 rules.json 或补充文件记录字段含义和依据。
- `d=s.prepare(d,{"mass":["","ND"]},keys=["id"],bounds={"mass":(0,100)})` 给出的区间仅标记。ND 也可能代表左删失，按实际字典处理。只在确有依据时加 `drop_reason="依据与去重顺序"` 排除完全重复的多余行。冲突键不能直接取第一条。用 `s.edit(d,mask,"mass",d.mass*0.001,"字典 §2 mg 转 g")` 登记单位换算，排除要接收返回值 `d=s.edit(d,mask,None,None,"排除依据","exclude")`。分类型的缺失码需自行通过 edit 映射。若允许将非法值转为空，可改用 `s.numeric(d,"mass",missing=("",),strict=False)`，查看 changes.json。
- 执行 `a=s.clean(d)` 固定原字段并逐行重放。之后在 a 上做分析。示例片段按实际任务选用。

```python
a=s.enrich("join1",a,aux,on=["id"],source="lookup.csv",require_match=False)
v,bad=ratio(a.mass,a.volume)
a=s.derive(a,"density",v,"mass / volume, undefined for zero or missing volume","g/mL")
a=s.frame("cohort",a.loc[~bad].copy(),"density defined")
tab=s.summary("density_stats",a,["arm"],["density"])
```

连接必须先统一单位和键类型，明确哪些前导零有效。enrich 校验右键唯一、左行守恒、未匹配 ID 和未用右键。多对多或多表纵向合并按题意自写，保留桥接表和左右来源键。ratio 返回值与未定义掩码，零分母不能补零。先按任务完成必要筛选，不要因一个次指标空缺丢掉其他有效测量。

## 查询和核对

```python
q=s.sql("actual","lab.sqlite",
    "SELECT sample, value FROM obs WHERE batch=? ORDER BY sample",["A"])
v=a.loc[a.batch.eq("A"),["sample","value"]]
diff=s.crosscheck("source_diff",v,q,["sample","value"],decimals=8)
```

数据库为主输入时用有确定次序的 SELECT，再 `d=s.begin(q,"lab.sqlite/obs; actual.sql")`。仅对可信、静态、本地 SQLite 做只读 SELECT。先看清单 schema，排查表名、连接字段、NULL、重复、分组和过滤口径。按任务做真实聚合，区分 COUNT(*) 与 COUNT(x)，明确除法类型，排序有并列时指定次序。核对前统一列名、缺失与 dtype。decimals 为按位舍入后的多重集合相等，只在精度依据允许时使用。保留原始差异并解释其对主结论的影响，数据库错误和查询零行分开处理。若 SQL 失败且主表仍可用，在 `with s.optional("database"):` 中包住整个 SQL 分支，并按实际问题将结果标为部分完成。

## 分析与绘图

- `t=s.summary("stats",a,["arm"],["x","y"])` 返回每组每指标一行。总体用空列表。统计包括 rows、n、missing、mean、sd（样本）、median、q1、q3（线性插值）、minimum、maximum。每变量分开排缺失，另存同源 SQLite 独立复算与每组 IQR 围栏、标记行和排除标记后的敏感性；可传 `iqr=None`。IQR 为零或 n 很小时查原观测。选特定行 `one(t,arm="A",metric="x")`。按键读回数字 `m=s.claim("A_x","stats",{"arm":"A","metric":"x"},"mean","mm")`，合同绑定 `links={"summary.mean":"A_x"}`。只绑定未舍入的准确数。用 `s.say("A 组均值 {A_x:.3f} mm。")` 生成关键报告句，按存储数值的十进制文本四舍五入。把返回值原样写入报告；漏写或替换该句会报错。这只能检查已登记的句子，其他陈述仍需逐句复核。
- `s.model("assoc",a,"spearman",["x","y"])` 或 pearson。前者看单调关系，后者看线性，先检查散点、异常、独立性与分层混杂。关联不表明因果。返回对象字段 coefficient 和 p。相关矩阵先明确逐对或整行排缺失，另存每对 n。
- `s.model("diff",a,"welch",["y"],group="arm",levels=["B","A"])` 给 B 减 A 及 95% 区间，两独立组。重复测量先按唯一对象键配对并报告失配数量，再调用 `from infer import contrast` 和 `contrast(x,y,paired=True)`。多组可选 anova、welch_anova 或 kruskal，group 指定组列。依据设计、方差、分布和样本数判断，勿仅凭正态性检验选模型。总体显著不等于每对显著。对预定比较族用 `from infer import adjust` 和 `adjust(p_values,"holm")` 或 bh。模型需 scipy；不等方差方差分析和 ols 需 statsmodels。
- `s.model("reg",a,"ols",features,target="y")` 默认 HC3，检查满秩、相关性、函数形式、残差与影响点。pca 对 features 标准化，传 components。classification_cv（逻辑回归）和 regression_cv（岭回归）传 target、folds、seed，可传 cluster 分组留出。后三者需 scikit-learn，保留同折基线。分类编码按名义变量处理，重复样本或同配方不得跨折泄漏；时间数据另做前向评估。只在训练折拟合预处理。真实任务有指定算法时按要求写，另存行号、拆分、模型参数和误差。
- `s.plot("view",a,["arm"],"y")` 观测点与均值 ± 样本 SD，传 `x="x"` 画散点。同一行集时加 `reference="stats"` 逐行对照源汇总的分组、观测号和图中变量，要求 x 和 y 均在对应汇总中，行序可异。若有意换分析子集，单独汇总该子集。脚本写出 PNG、SVG 和逐点表。单位来自 study 参数，英文标签可传 labels。中文图先确认可用字体。分组过多、分布、时间、残差、热图等用自己的绘图代码和 `s.table("points.csv",data)`，注明误差含义、有效 n 及比例分母。

## 交付与恢复

每个输出使用唯一短英文名。execution.json 汇总版本、原件哈希、行数、变换、查询、复算和问题。把自定义 PNG、SVG 路径加入 files 即可自动读回检查；目视确认相同坐标的点或整条线重合时，用轻微横向偏移、重合数或图注说明。额外文件可用 `s.json("details.json",obj)`、`s.table("pairs.csv",df)`、`s.out/"name"`。交付用 `s.deliver(result,required,conclusion,limits,files=[...],links={...})`，required 是键名列表，limits 是字符串列表，report 可传完整 Markdown 文本。任务允许时把结论、来源、状态、局限、变更和产物路径都放入 result。脚本自动补 case_id。表格和原件在封存前重算摘要。保留未舍入值到输出端，临界判定优先用原始精度或十进制算法，明确舍入策略。JSON Schema 使用 jsonschema，缺失时做子集检查，复杂规则需自行验证。默认状态 complete、review、partial，按原合同映射。核实冲突后说明采用哪一源及理由。检查英文模板是否适合交付对象。

仅对自己写的可信配方运行 recheck 的 --replay。默认使用输出 raw/，漏存的附件会在复跑暴露。也可指定 --input 原目录。解读不同输出先比较数据排序、精度、版本及随机种子，SVG 的渲染元数据不逐字节比较。失败后查看步骤与部分结果，从源文件在新目录修复后重跑。不要通过修改已封存输出或哈希修复。
