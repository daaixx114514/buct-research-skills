# 最小调用示例（合成演示数据）

> **示例声明**：本目录下的数据全部是自建的合成演示值，仅用于说明接口、输入输出格式与完整调用流程，**不是正式案例输入，也不是正式案例结果或平台评分**。正式运行必须使用实际案例的 `/input/case.json`、`task.md` 与随附数据字典。

| 文件 | 用途 |
| --- | --- |
| `minimal_example.py` | 接口最小示例：直接调用 `infer.contrast`、`infer.adjust`、`infer.one_way` |
| `example_output.json` | 上面脚本的真实示意输出（与运行结果一致，已标明为示例） |
| `pipeline_example.py` | 完整流程最小示例：`audit.Run` 清洗与描述统计 → `check_summary` → `infer.contrast` → `result.json` |
| `sample_case/case.json`、`sample_case/measurements.csv` | 完整流程示例使用的合成工单与合成数据（含 1 个缺失单元） |

以下命令均在技能包根目录（`SKILL.md` 所在目录）执行，Python 3.10+。

## 1　接口最小调用示例

输入（`minimal_example.py` 顶部定义的合成数组）：

```python
control = [12.1, 11.8, 12.5, 11.9, 12.2]
treatment = [14.2, 13.9, 14.8, 14.1, 13.7]
third = [10.9, 11.4, 11.1, 11.6, 11.2]
p_values = [0.04, 0.01, 0.03]
```

调用方式：

```sh
python examples/minimal_example.py
```

脚本内的核心调用：

```python
from infer import adjust, contrast, one_way
welch = contrast(control, treatment)        # 双侧 Welch t；a_minus_b = mean(control) − mean(treatment)
holm = adjust(p_values, "holm")              # 同一检验族的 Holm 校正（支持 "holm" 与 "bh"）
anova = one_way([control, treatment, third])  # 普通单因素 ANOVA
```

示意输出（**示例输出**，与 `example_output.json` 一致）：

```json
{
  "note": "示例输出：合成演示数据，仅说明接口，不是正式案例结果",
  "input": {
    "control": [12.1, 11.8, 12.5, 11.9, 12.2],
    "treatment": [14.2, 13.9, 14.8, 14.1, 13.7],
    "third_group": [10.9, 11.4, 11.1, 11.6, 11.2],
    "p_values": [0.04, 0.01, 0.03]
  },
  "welch_contrast": {
    "method": "Welch t",
    "alternative": "two-sided",
    "n": [5, 5],
    "means": [12.1, 14.14],
    "sd": [0.27386127875258276, 0.41593268686170887],
    "a_minus_b": -2.040000000000001,
    "se": 0.22271057451320095,
    "t": -9.15987040336552,
    "df": 6.919502728244352,
    "p": 4.084244498076712e-05,
    "confidence": 0.95,
    "ci_difference": [-2.5678713171227807, -1.5121286828772211],
    "effect_name": "Cohen d (pooled SD)",
    "effect": -5.793210709320062
  },
  "holm_adjusted_p": [0.06, 0.03, 0.06],
  "one_way_anova": {
    "test": "ordinary one-way ANOVA",
    "F": 103.66978193146419,
    "df": [2, 12],
    "p": 2.681548293439345e-08,
    "ss_between": 22.185333333333343,
    "ss_within": 1.2840000000000005,
    "eta_squared": 0.9452903079195547,
    "omega_squared": 0.9319232563729165
  }
}
```

输入输出说明：

- `contrast(a, b, paired=False, alpha=0.05)`：要求 `a`、`b` 为有限一维数值数组且每组 `n>=2`；返回 `a_minus_b = mean(a) − mean(b)` 的方向、标准误 `se`、`t`、Welch 自由度 `df`、双侧 `p`、均值差区间 `ci_difference` 与效应量 `effect`（`Cohen d (pooled SD)`）。`paired=True` 时须先按唯一 ID 对齐、按同一顺序传入，返回配对差、`df = n−1` 与 `Cohen dz`。常量组或全零方差会报 `ValueError`，不返回 `p=0`。
- `adjust(ps, method)`：输入同一检验族的原始 p 值列表，按原顺序返回 Holm 或 BH 校正后的 p 值。
- `one_way(samples)`：输入至少两组有限一维数值数组，返回 `F`、两个自由度、`p`、平方和、`eta_squared` 与 `omega_squared`。

## 2　完整流程最小示例

合成输入 `examples/sample_case/measurements.csv`（共 10 行，`control` 组第 3 行为缺失单元）：

```csv
subject,group,value
1,control,12.1
2,control,11.8
3,control,
4,control,12.5
5,control,11.9
6,treatment,14.2
7,treatment,13.9
8,treatment,14.8
9,treatment,14.1
10,treatment,13.7
```

调用方式（输出目录须位于 `sample_case/` 之外，建议使用空目录）：

```sh
python examples/pipeline_example.py --out <空输出目录>
```

示意输出（**示例输出**，控制台摘要）：

```json
{
  "case_id": "example-synthetic-01",
  "status": "example_only",
  "n": [4, 5],
  "a_minus_b": -2.0650000000000013,
  "note": "示例输出：合成演示数据，仅说明接口，不是正式案例结果"
}
```

示意输出（**示例输出**，输出目录中 `summary.csv` 的关键列）：

```csv
group,metric,rows,n,missing,mean,sd,median,q1,q3,minimum,maximum
control,value,5,4,1,12.075,0.3095695936834449,12.0,11.875,12.2,11.8,12.5
treatment,value,5,5,0,14.14,0.41593268686170887,14.1,13.9,14.2,13.7,14.8
```

该示例依次完成：`Run` 初始化并复制 `audit.py` 与处方脚本 → `snapshot` 原始文件 → `begin` 保留 `_rid` 原始快照 → `numeric` 按缺失码转数值并留痕 → `clean` 输出 `clean.csv` 与前后画像 → `summarize` + `check_summary` 独立 SQL 复算描述统计 → `contrast` 给出 Welch 差值、区间与效应量 → `finish` 校验合同字段与产物后写入 `result.json` 与 `sha256.json`。输出目录还会生成 `changes.json`、`steps.json`、`versions.json`、`raw_records.csv`、`profile_before.csv`、`profile_after.csv` 等可复核文件。

> 再次提醒：以上数字与文件均为合成演示的**示例输出**，不是任何正式案例的结果；正式案例请按 `SKILL.md` 的流程使用 `/input/case.json`、`task.md`、数据字典和实际附件运行，并逐项回读核验。
