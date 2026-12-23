# 可复核科研绘图 · 1.3.1

本版以正式最佳 1.3（#159513，正式分 74.3333）为基线。运行与说明文件（SKILL.md、README.md、RESULT-CHECKLIST.md、analyze.py、audit.py、deliver.py、extras.py、matrix.py、sourcecheck.py、study.py、verify.py）与基线逐字节一致；1.3.1 只重写本提交说明、补 requirements.txt 与 CHANGELOG.md 并更新公开链接，不改变运行行为。改动清单与运行文件哈希见 CHANGELOG.md。

## 好任务

一张图中每根柱子的高度都算对了，读者仍可能误判趋势。例如把龄期当成文本排序，100 天会出现在 3 天前面。另一个常见问题是 CSV 和数据库描述同一批测量，合并后样本量翻倍，均值看起来依然正常。这个 Skill 同时检查数据口径、图上实际位置和报告里的数字。

## 好作品

按 `SKILL.md` 读取题目、字典和原始材料，在 JSON 计划中指定主源、数值字段、可选对照源、SQL 和图表。运行 `python study.py plan.json --out evidence` 后，先看 `run.json` 的阶段状态，再查看 `figure-01/report.md` 及成图。示例和参数见 `README.md`。

- 数据核对保留重复次数和异常原值。两份快照按完整行多重集对照。查询从静态 SQLite 只读执行，保留参数、实际返回表及 NULL。
- 散点、折线、柱形、箱线和直方图从原始行再算统计量，用坐标范围和绘图区边界反推 SVG 图元位置，允许误差 0.01 pt。相关热图逐格核对配对样本量、系数、标签、填色和位置。
- 默认另起目录重绘，比较 PNG 像素和矢量文件。输出活字 SVG、含字体流的 PDF、300 至 600 dpi PNG，以及灰阶与绿色盲模拟校样。图注可用中文或英文。核对通过的图可组合成带面板字母的图版。
- 每一步单独记录结果。一次查询或一张图失败，已核验产物仍可交付。`deliver.py` 在最后检查实际结果的标识、可识别的字段约束和引用文件。

输入为可在内存中读取的 UTF-8 CSV 与静态 SQLite 快照，以及 `/input/case.json`、`task.md` 和数据字典给出的问题与输出合同；按合同把 `result.json`、`evidence/`（图件、绘图数据、统计量、报告、核验与源码）写到 `/app/output`。

## 最小调用示例（合成演示数据）

以下取自 `SKILL.md`「最小调用」，数据为自建合成值，仅演示接口，**不是正式案例结果**。将两段分别保存为 `/app/work/demo.csv` 与 `/app/work/plan.json`：

```csv
time_s,signal_mV
0,2
1,4
```

```json
{"case_id":"demo","source":"demo.csv","numeric":["time_s","signal_mV"],"charts":[{"type":"scatter","x":"time_s","y":"signal_mV","x_label":"Time (s)","y_label":"Signal (mV)","title":"Signal vs time"}]}
```

调用方式（每次选择新的空输出目录）：

```sh
python /skills/weekly-skill/study.py /app/work/plan.json --out /app/output/evidence
```

示意输出（**示例输出**）：`figure-01/figure.svg` 含 (0,2)、(1,4) 两点；`evidence` 同时保存 PNG、PDF、校样 `proof.png`、图注、统计量、绘图数据、核验、源码和复跑命令。真实任务请替换所有示例值、单位和路径；先读 `run.json` 查看失败阶段，部分结果仍可用。

## 好效果

同环境、同输入、同规格的本地版本对照使用七条合成观测。两列 `day,signal` 依次为 (1,1)、(3,2)、(3,3)、(3,3)、(7,4)、(14,6)、(100,10)。横轴为 day，纵轴为 signal，绘制均值柱形图。从导出的 SVG 读回横轴标签，统计排在小数值之前的大数值对数。

| 检查项 | 1.2 | 1.3 |
|---|---|---|
| SVG 标签顺序 | 1、100、14、3、7 | 1、3、7、14、100 |
| 逆序对数 | 5 | 0 |
| 第 3 天样本量与均值 | 3，8/3 | 3，8/3 |

另用合成数据移动散点、改写刻度、移动误差线、替换 PNG 后重算文件哈希，分别由图元核对或复渲染检出。合成测试覆盖 18 项，在 Python 3.11.9 搭配 Matplotlib 3.6.3 和 3.10.0 的两套本地环境均通过。公开仓库的 `tests` 可离线复测。

这里的对照只说明排序和复核能力的变化。基础 Agent 的质量与效率增益由平台在固定案例上评测。独立性、因果解释、目标期刊适配及成图可读性仍需结合题意判断。

## 依赖与安装

Python 3.10+（本机验证版本 Python 3.11.9），读取数据库需 SQLite 3.37+；matplotlib 3.10.0、numpy 2.4.6、Pillow 12.2.0（本机验证版本，下限见 [requirements.txt](requirements.txt)）；仅 `ci95` 额外需要 scipy 1.17.1。安装：

```sh
python -m pip install -r requirements.txt
```

中文标签需要覆盖所有符号的已安装字体（如 Noto Sans CJK SC），缺字会报错；题意允许时可用准确的英文名与单位。比赛环境优先检查预装库；无网时保留已完成的表和分析。

## 适用边界与异常处理

- 适用：可在内存中读取的 UTF-8 CSV 与静态 SQLite 快照的清洗核对、实际 SQL 查询、统计比较、图表选型、发表级导出与图元复算；支持批量计划与兼容的单图模式（`analyze.py` / `verify.py`）。
- 不承担：远程或在线数据库、超大数据分区与复杂多层模型。任务要求配对检验、模型诊断、不等宽分箱、对数轴或其他专门图型时，按题意写并执行专用脚本，保留可复跑代码、绘图表和独立核对；不自动添加显著性标记。
- 异常处置：`run.json` 中 `partial` 表示阶段失败，先查 `errors` 再读对应阶段信息，修正后用新空目录复跑，已有成功图仍可使用；任一图失败则保留其他图并跳过拼图；空白和 SQL NULL 视为缺失，其他特殊码需按字典预处理；有效零、未测、未检出和错误不能混用；缺字、缺依赖或渲染失败明确报错并保留已完成部分；材料缺失、证据不足、执行错误与无法验证分开记录，不用示例代替实测。
- 复跑要求相同库、字体与环境；SVG 逐点误差上限 0.01 pt，普通刻度核对坐标，科学计数偏移轴另用复渲染比对；证据哈希见 `inventory.json`，补写正文须另存。

## 版本与维护

版本记录、运行文件哈希、依赖与维护约定见 [CHANGELOG.md](CHANGELOG.md)。本版运行文件与 #159513 逐字节一致；任何运行文件改动都必须重跑最小示例、合成测试与复渲染核对并更新本表与 `SUBMISSION.md`。

## 复跑与自查

- `python study.py plan.json --out evidence`：批量计划入口；输出目录每次新建为空目录，不改写原件。
- 在证据目录执行 `python code/study.py plan.json --out replay`：独立空目录复跑并核对主结果。
- `python audit.py file.sqlite`：查看实际表名与主键，供 `queries`/`mirror` 使用。
- `python deliver.py CASE RESULT --evidence DIR`：检查已识别字段、类型与引用文件（退出码 0 通过，1 需人工复核，2 失败）。
- 对照 [RESULT-CHECKLIST.md](RESULT-CHECKLIST.md) 核实数字、结论、成图、`figure.png`、灰阶与色觉模拟 `proof.png`。

接口细节见 README.md，完整流程见 SKILL.md。
