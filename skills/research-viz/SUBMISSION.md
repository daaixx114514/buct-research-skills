# 可复核科研绘图 · 1.6.4

本版运行内核为 1.6.3（#168638 归档源码：12 个 Python 脚本、`SKILL.md`、`README.md`、`RESULT-CHECKLIST.md` 共 15 个文件逐字节保持不变）。#168638 因平台评测异常（evaluation_error，沙箱 ConnectRefused）没有产生正式分，也不计入每题 5 次提交额度。1.6.4 只重写本提交说明、补 `requirements.txt` 与 `CHANGELOG.md`、更新公开链接，不改变运行行为；改动清单与哈希见 [CHANGELOG.md](CHANGELOG.md)。当前本题正式最佳仍为 1.3.1（#179107，78.6667）；1.6.3 是 1.3 之后经本地同题对照选出的改进内核，本版把它连同完整的提交说明与维护信息一并交付。

## 好任务

相同均值可以对应很不同的分布：只给均值柱，读者无法判断组间差异是否被少数观测主导。图做好后另填统计表、拼版和制作报告，又容易带入不同的分母、顺序或单位。科研图的常见事故还包括把龄期这样有数值意义的列当文本排序（100 天排在 3 天前）、把 CSV 与 SQLite 描述的同一批测量拼在一起使样本量翻倍、把标准差标成置信区间、截断基线或用对数轴冒充线性轴。

这个 Skill 面向科研数据到可投稿图件的完整链条：先用真实文件核对数据口径（缺失、零值、重复记录、双源一致性、实际 SQL），再按问题选图并给出数据对应的图件、图注、统计表与可换目录复跑的入口。它不负责实验设计、统计方法创新、论文写作与后期美化，也不自动添加显著性标记。

## 好作品

按 `SKILL.md` 读 `/input/case.json`、`task.md` 与数据字典，选好参数后优先执行一次 `quick.py`；需要自定义时用完整计划入口 `run_case.py`。两个入口都会读取原表、核对数据库、生成图、中文或英文图注、统计表与完整代码，换到临时目录再跑一次并打印核验摘要。

```sh
python /skills/weekly-skill/quick.py /input /app/output --plot interval --x arm --y signal --error ci95 --xlabel Group --ylabel "Signal (mV)" --width 95 --limits "均值区间假设各观测独立。"
python run_case.py INPUT_DIR NEW_OUTPUT_DIR --recipe recipe.json   # 完整计划或修改后的配方
python run_case.py INPUT_DIR . --check                             # 在原成品目录核对指纹、映射与字段限制
```

分工（全部为 UTF-8 文本，运行脚本只用 Python 标准库 + Matplotlib/NumPy/Pillow）：

- `SKILL.md`：入口说明、按任务选参数、验收与扩展、最小合成样例；`README.md`：完整接口、批量计划、统计映射、快捷入口与排错；`RESULT-CHECKLIST.md`：交付前逐项清单。
- `quick.py`：按列名、图型与出版规格生成计划并调用 `run_case.py`，把数据源核对、成图尺寸、分组统计和迁移复跑合为一次调用；输入摘要变化时自动重建图注并停用旧数据的手写补充。
- `run_case.py`：读取输入目录与配方，执行 SQL、分析、绘图、映射与复跑核对；成品目录保存同名入口，可在新目录用相同结构的原始输入重新生成图、统计与 `result.json`。
- `analyze.py` / `study.py` / `matrix.py` / `compose.py` / `extras.py`：绘图与统计内核、批量计划与证据目录、相关矩阵与分块、矢量拼版、灰度与色觉模拟校样。
- `verify.py` / `acceptance.py` / `sourcecheck.py` / `audit.py`：回读 SVG 图元与像素复算、接受条件、双源与 SQL 核对、SQLite 表结构检查。
- `deliver.py`：交付前检查 `result.json` 的标识、可识别的字段与类型约束及引用文件；退出码 0 通过、1 需人工复核、2 失败。

主要判断规则：原表、字典和问题共同决定分析口径；配置正确后优先直接跑快捷入口，不先手写一张不可复跑的探索图；原始数据只读，所有派生写出原始行与规则；重复观测默认保留、SQLite 副本不拼接；n 是有效观测数、样本方差以 n−1 为分母；同一组同一横坐标先按题意汇总，缺测处断线；显著性只来自实际检验；输出契约优先于默认字段，`result.json` 保留真实 `case_id` 与合同要求的字段、层级和类型；部分失败时保留成功图与证据并在 `status`、`limitations` 如实说明。

最小调用示例（合成演示数据，非正式案例结果）：把以下两行保存为输入目录中的 `case.json`（含 `case_id`）与 `data.csv`：

```csv
arm,value
A,2
B,6
A,4
B,8
```

```sh
python /skills/weekly-skill/quick.py /app/work/demo_in /app/work/demo_out --source data.csv --plot interval --x arm --y value --error sd --xlabel Group --ylabel "Signal (mV)" --width 95 --limits "均值区间假设各观测独立。"
```

示意输出：A 组均值 3、B 组均值 7，样本标准差均为 √2；`demo_out/result.json` 含 `case_id`、`status`、`n`、`statistics`、`png`、`svg`、`pdf`、`caption`、`limitations`、`sources`，`evidence/figure-01/` 含图件、绘图数据、统计量、报告、核验与源码，并打印核验摘要（本机实测：`status=checked`、`files_checked=30`、`relocated_files=13`、`width_mm=95`、`min_pt=9`）。真实任务替换全部示例值、单位与路径；示例输出不代表正式案例。

依赖与安装：Python 3.10+（本机验证 3.11.9），SQLite 3.37+；matplotlib 3.10.0、numpy 2.4.6、Pillow 12.2.0；读取 XLS 需 `xlrd>=2.0.1`、XLSX 需 `openpyxl>=3.0`；`ci95` 需 `scipy>=1.9`（1.17.1）；指定总宽的多面板输出与 PDF 字号核对需 `PyMuPDF>=1.23`，无法确认时标为待复核。安装：`python -m pip install -r requirements.txt`。中文标签需要覆盖所有符号的已安装字体（如 Noto Sans CJK SC），缺字会报错；题意允许时可用准确的英文名与单位。比赛环境优先检查预装库，无网时保留已完成的表和分析。

适用边界与异常处理：适用于可在内存中读取的 UTF-8 分隔表、矩形 Excel 工作表与静态 SQLite 快照；不承担远程数据库、超大数据分区与复杂多层模型，专门检验或模型按题意写专用脚本并保留独立核对。`evidence/run.json` 的 `partial` 表示阶段失败，先看具体异常再修正后用新空目录复跑，已有成功图仍可用；任一图失败保留其他图并跳过拼图；空白与 SQL NULL 视为缺失，其他特殊码按字典预处理，有效零、未测、未检出与错误不混用；缺字、缺依赖或渲染失败明确报错并保留已完成部分；材料缺失、证据不足、执行错误与无法验证分开记录，不用示例代替实测。

## 好效果

**本地同题对照（DSH 与本机同一模型，自编三道绘图任务）**：每轮包含原始点与均值区间、分组线性拟合、散点与箱线组合图；无技能组与本版各三轮，使用同一批输入、权限与本地预算，每轮把三题耗时相加。

| 每轮中位数 | 无技能 | 本版（1.6.3 内核） |
|---|---:|---:|
| 三题合计耗时 | 286.87 秒 | 153.48 秒 |
| 模型请求步数 | 48 | 35 |
| 工具调用次数 | 49 | 52 |

两组的 231 个分组数值均与独立复算一致，换目录及改变输入后仍可复算。工具调用次数中位数略增；无技能组有一次服务返回输出量超过配置上限，将该次及对应技能答卷排除后余下八对合计 778.50 秒对 425.17 秒（−45.4%）。这些是开发环境中的重复测量，任务与数据曾用于迭代、执行时段负载未严格配平，不能换算为平台正式分数。

**离线回归测试**：六个离线测试模块只用临时生成的合成数据，覆盖五种基础图型、坏值、保留重复测量、缺测断线、对数轴、图例与组顺序、误差线语义、数值核对、Excel/SQL 作图、快捷命令、源表字段解析、缺测与有效零、数值精度、分面坐标、换目录复跑及结果契约。本轮（2026-12-24）在本机对 16 个运行与说明文件（与 #168638 逐字节一致）重新执行 `python -B -m unittest discover -s tests -p "test*.py"`：**51 项全部通过（本机两次实测 65.56～66.47 秒）**。开发期回归还修过 1.6.0 共用横轴时箱线图误写对数轴、1.6.2 改值后沿用旧手写结论、无表头样例首行被当表头等问题，并由输入指纹停用旧 `--note`/`--limits` 文字。

**本轮快捷入口实测**：对上面的合成示例运行 `quick.py` 退出码 0：`quality.rows=4`、`excluded=0`、`width_mm=95`、`min_pt=9`、`vectors=32`、`svg_text=12`、`relocated_files=13`、`files_checked=30`，`result.json` 含全部合同字段与中文图注。

**本轮端到端真跑（Wine 练习任务）**：用 DSH headless（HY4 Flash 免费路线，预算 64 步 / 900 秒）在本地自编 Wine 练习任务（wine.data + SQLite 副本 + case.json/task.md）上运行本包：42 步、200.58 秒完成，`result.json` 首现 75.17 秒，产出 60 个交付文件（3 条 SQL 查询、镜像 SQL 核对、可编辑 SVG/PDF/300 dpi PNG、灰度校样、`run_case.py` 与完整证据）。`review.json` 为 `status=checked`、`errors=[]`、`fields_checked=10`、`files_checked=50`；`n=178`、`width_mm=125`、`dpi=300`、`min_pt=8`、`vectors=206`；三组 n/r/slope 与独立复算一致。该任务为自编练习材料，不代表平台隐藏案例或正式得分。

**仍会失败或受限的情况**：1.6.3 的正式分因平台评测异常未产生，本版没有平台隐藏案例（Concrete、Iris、Wine 变体）的正式结果；本地对照的题目在开发中使用过，并非未知测试；耗时对照受并发与系统负载影响；自动检查只覆盖其声明的颜色、几何、统计与引用范围，图的科学解释、细部可读性、目标期刊特殊规格仍需按题意人工核对；复杂连接、自定义模型与配对检验需完整计划或专用脚本。

## 版本与维护

版本记录、全部文件 SHA-256、依赖与维护约定见 [CHANGELOG.md](CHANGELOG.md)；安装清单见 [requirements.txt](requirements.txt)。本版 15 个运行与说明文件与 #168638 逐字节一致；任何运行文件改动都必须重跑最小合成示例、51 项离线测试与复渲染核对，并更新哈希、`SUBMISSION.md` 与版本记录。

## 复跑与自查

- `quick.py INPUT OUTPUT ...`：按实际输入一键出图、统计与交付；先读打印的核验摘要，再查看成图与 `review.json`、`quality.json`、`portable.json`。
- `python run_case.py INPUT_DIR NEW_OUTPUT_DIR --recipe recipe.json`：完整计划复跑；`python run_case.py INPUT_DIR . --check` 在原成品目录核对输入指纹、证据清单、映射、引用文件与可识别字段限制。
- `python verify.py spec.json out --replay`：单图兼容模式的重复渲染与图元核对；`python audit.py file.sqlite`：查看实际表名与主键；`python deliver.py CASE RESULT --evidence DIR`：交付前字段与文件引用检查。
- 对照 [RESULT-CHECKLIST.md](RESULT-CHECKLIST.md) 核实数字、结论、成图、灰度校样与色觉模拟；接口细节见 [README.md](README.md)，流程见 [SKILL.md](SKILL.md)。
