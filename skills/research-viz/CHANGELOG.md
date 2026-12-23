# 版本与维护信息

本作品运行与说明文件为 `SKILL.md`、`README.md`、`RESULT-CHECKLIST.md`、`analyze.py`、`audit.py`、`deliver.py`、`extras.py`、`matrix.py`、`sourcecheck.py`、`study.py`、`verify.py`。自 1.3 起这 11 个文件逐字节未变；1.3.1 只补充提交说明、依赖声明、维护信息与公开链接。

## 版本记录

| 版本 | 日期（北京时间） | 变更 | 运行文件 | 正式记录 |
| --- | --- | --- | --- | --- |
| 1.0 | 2026-12-12 | 首版 | 基准 | #156876，正式分 73.3333 |
| 2.0 | 2026-12-12 | 后续功能版 | 有改动 | #157099，正式分 68.6667 |
| 1.3 | 2026-12-13 | 标签顺序与图元复算修订版 | 基准 | #159513，正式分 74.3333（本题最佳） |
| 1.6.3 | 2026-12-18 | 后续多轮修订版 | 有改动 | #168638，评测异常（pending_review，无正式分） |
| 1.3.1 | 2026-12-23 | 回到 1.3：运行与说明文件逐字节不变，只重写 SUBMISSION.md、新增 requirements.txt 与本维护记录、更新公开链接 | 同 1.3 | 本地候选（是否投递见迭代记录） |

运行文件 SHA-256（前 12 位，1.3 与 1.3.1 一致）：

| 文件 | 字节 | SHA-256（前 12 位） |
| --- | ---: | --- |
| `SKILL.md` | 5075 | `ae1410ad5d8e` |
| `README.md` | 7464 | `348e22c68897` |
| `RESULT-CHECKLIST.md` | 1864 | `8432f62377ad` |
| `analyze.py` | 26240 | `38eabcdbe098` |
| `audit.py` | 8090 | `74e1294e2d65` |
| `deliver.py` | 8739 | `08bf18083a0a` |
| `extras.py` | 7366 | `ad613713a6fd` |
| `matrix.py` | 10837 | `c2018e8cebce` |
| `sourcecheck.py` | 9108 | `453f694e4a06` |
| `study.py` | 10155 | `49014e1da645` |
| `verify.py` | 24388 | `63140cba8ddd` |

## 环境与依赖

- Python 3.10+（本机验证版本 Python 3.11.9），读取数据库需 SQLite 3.37+；依赖见 `requirements.txt`：matplotlib、numpy、Pillow，仅 `ci95` 额外需要 scipy。
- 安装：在技能包根目录执行 `python -m pip install -r requirements.txt`（或优先使用平台预装环境）；中文标签需要覆盖所有符号的已安装字体（如 Noto Sans CJK SC），缺字会报错。
- 运行位置：将本目录完整挂载为 `/skills/weekly-skill`，输入在 `/input`，输出写入 `/app/output`；批量计划从技能目录执行 `python study.py plan.json --out evidence`。

## 维护约定

- 改运行文件前先对照上表哈希；任何运行文件改动都必须重跑最小示例、合成测试与复渲染核对并更新本表与 `SUBMISSION.md`。
- 不改变运行口径的文档、依赖与链接补充可以沿用「运行文件逐字节不变」的方式随版本发布；新增示例必须明确标注为合成演示数据，不得冒充正式案例结果。
- 自检命令（在技能包根目录执行）：
  - `python study.py plan.json --out evidence`：按计划生成图件、数据、报告与核验；每次使用新的空目录。
  - 证据目录内 `python code/study.py plan.json --out replay`：在另一空目录独立复跑并核对主结果。
  - `python audit.py file.sqlite`：查看实际表名与主键；`python deliver.py CASE RESULT --evidence DIR`：检查已识别字段、类型与引用文件（0 通过 / 1 需复核 / 2 失败）。
  - 对照 `RESULT-CHECKLIST.md` 逐项核查数字、结论、成图与校样。

## 已知缺口（如实保留）

- 仅适用于可在内存中读取的 UTF-8 CSV 与静态 SQLite 快照；远程数据库、流式大数据与仪器原始格式需另写适配。
- 配对检验、模型诊断、不等宽分箱、对数轴或专门图型需按题意另写专用脚本并独立核对；不自动添加显著性标记。
- 合成测试中的 18 项与图元核对只证明本地复核能力，不等于平台正式分；基础 Agent 的质量与效率增益由平台同条件评测。
- 独立性、因果解释、目标期刊适配及成图可读性仍需结合题意人工判断；色觉模拟不能保证所有读者均可辨识。
- 历史 1.6.3 的 #168638 为评测异常无正式分，本题保留 #159513（74.3333）为最佳。
