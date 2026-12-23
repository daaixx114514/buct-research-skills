# 版本与维护信息

本作品用于平台固定案例的运行文件为 `SKILL.md`、`scripts/audit.py`、`scripts/selftest.py`、`references/methods.md`、`examples/demo.py`、`examples/case.json`、`examples/input.csv`。自 1.0.0 起这 7 个文件逐字节未变；1.1 只补充提交说明、依赖声明、维护信息与公开链接。

## 版本记录

| 版本 | 日期（北京时间） | 变更 | 运行文件 | 正式记录 |
| --- | --- | --- | --- | --- |
| 1.0.0 | 2026-12-12 | 首版：SKILL、audit.py、selftest.py、方法文档与合成示例 | 基准 | #156789，正式分 74（本题最佳） |
| 2.0 | 2026-12-12 | 后续功能版 | 有改动 | #156935，正式分 71.3333 |
| 3.2 | 2026-12-16 | 后续功能版 | 有改动 | #166629，正式分 69.3333 |
| 4.1 | 2026-12-17 | 后续功能版 | 有改动 | #168234，正式分 68.3333 |
| 1.1 | 2026-12-23 | 以 1.0.0 为基线，只重写 `SUBMISSION.md`、新增 `requirements.txt` 与本维护记录、更新公开链接 | 同 1.0.0 | 本地候选（是否投递见迭代记录） |

运行文件 SHA-256（前 12 位，1.0.0 与 1.1 一致）：

| 文件 | 字节 | SHA-256（前 12 位） |
| --- | ---: | --- |
| `SKILL.md` | 5924 | `e3bfae8dcdde` |
| `scripts/audit.py` | 18290 | `00e0a12b9d99` |
| `scripts/selftest.py` | 3730 | `578174dd342d` |
| `references/methods.md` | 7923 | `f69ebbd0c689` |
| `examples/demo.py` | 2934 | `4927fc6b86b4` |
| `examples/case.json` | 526 | `3a85bd47de4c` |
| `examples/input.csv` | 65 | `9dcdfabf0f3c` |

## 环境与依赖

- Python 3.10+（本机验证版本 Python 3.11.9）；依赖见 `requirements.txt`：numpy、pandas、matplotlib 为必需，scipy、jsonschema、scikit-learn、openpyxl 按需（核心清洗、SQL 与合同流程只用标准库）。
- 安装：在技能包根目录执行 `python -m pip install -r requirements.txt`（或优先使用平台预装环境）。
- 运行位置：将本目录完整挂载为 `/skills/weekly-skill`，输入在 `/input`，输出写入 `/app/output`。

## 维护约定

- 改运行文件前先对照上表哈希；任何运行文件改动都必须重跑 `python -B scripts/selftest.py` 与合成示例并更新本表与 `SUBMISSION.md`。
- 不改变统计口径的文档、依赖与链接补充可以沿用「运行文件逐字节不变」的方式随版本发布；新增示例必须明确标注为合成演示数据，不得冒充正式案例结果。
- 自检命令（在技能包根目录执行）：
  - `python -B scripts/selftest.py`：解析、审计、聚合、多重集、异常、SQL、合同、文件完整性与规模自测。
  - `python -B examples/demo.py examples <新输出目录>`：在合成样例上走通清洗、统计、SQL 交叉核对、作图、报告与 `result.json`。
  - `python -B scripts/audit.py verify <新输出目录>`：回读产物 SHA-256 清单。
  - `python -B scripts/audit.py inspect examples <work>/inventory.json`：输入盘点与摘要。

## 已知缺口（如实保留）

- 自动校验无法判断实验是否真正独立，观察相关不作因果断言，统计设计与科学解释仍需人工确认。
- 示例中的 SQL 从清洗表派生的内存数据库执行，只演示接口与核对流程，不是独立外部数据源。
- 大型分区数据、远程数据库与专门仪器格式需另写读取适配；`jsonschema` 未安装时只做离线子集校验。
- 历史版本 2.0、3.2、4.1 均低于首版 74，本题后续只保留与首版运行文件逐字节一致的补项候选。
