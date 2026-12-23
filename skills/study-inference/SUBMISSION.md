# 统计分析与结果解读 · 1.8

本版以 1.5（#177110，正式分 74.3333）的提交文档与 1.7 的示例、模板、维护补项为基线。运行文件（SKILL.md、audit.py、infer.py、contract.py、methods.md）与正式首版 #156875 逐字节一致；1.8 继续只补文档：新增《统计规范与异常处置》（STATISTICAL_RULES.md）与《常见误用与失败案例》（FAILURE_CASES.md），不改变运行行为。改动清单与运行文件哈希见 CHANGELOG.md。

## 好任务

同一批观测里，不同变量的有效样本量和独立单位常常不同。科研人员和 Agent 习惯直接算均值：缺失当 0、重复当独立样本、只报 p 值、比较方向和分母说不清。本工具把“先锁定独立单位、分母、方向与校正族，再给区间和可复算依据”固定成流程，让结论能被判断能不能写进报告。

## 好作品

将本目录完整挂载为 `/skills/weekly-skill`，按 SKILL.md 执行。流程是：

1. `contract.py scan` 盘点输入文件、合同键与哈希；
2. 读 case.json、task.md 与数据字典，先写独立单位、目标量、组序与方向、α、校正族、排除规则；
3. 用 `audit.Run` 建清洗表，保留原始快照、规则与每条变更依据；有数据库时只读执行真实 SQL 并保存语句与结果；
4. 用 `infer.contrast` / `adjust` / `one_way` 计算均差、区间、效应量与校正；
5. 交付 result.json、报告、图与可复跑代码；
6. `contract.py check` 回读全部合同字段与文件哈希。

输入为 `/input/case.json` 及附件；输出按原 output_contract 写入 `/app/output`，含 case_id、status、sources、uncertainty 和 changes。数据字典随每个实际案例的 `/input` 提供，SKILL.md 要求先核对字段语义、单位与缺失码再计算。本目录脚本与文档为本作品自研，不依赖作者个人文件，外部依赖仅 requirements.txt 所列 PyPI 包。

依赖：Python 3.11.9；numpy 2.4.6、pandas 2.2.3、scipy 1.17.1、matplotlib 3.10.0，见 requirements.txt；安装：`python -m pip install -r requirements.txt`。

适用边界：一行一件的独立观测，用于组间比较、相关与单因素方差。配对必须先按唯一 ID 对齐并报告丢对数；重复测量、技术重复与分层结构要成对或分层处理。不承担实验设计、样本量估算与论文写作。缺 SciPy 时优先保留描述统计和可验证的精确或置换方法。

异常处理：常量组、有效量不足、全缺失、字段或单位不明时，报告未定义或先追问，不造 p=0；无法验证的部分单独记录，不用示例值代替实测。详细处置矩阵见 STATISTICAL_RULES.md。

## 统计规范、异常处置与失败案例

- **七类情形规范**（STATISTICAL_RULES.md）：对题面要求的缺失值、异常值、重复记录、统计假设、图表选择、代码运行、数据库字段七类情形，逐条写出常见误用、本作品规则、对应脚本入口与复核证据位置。
- **异常处置矩阵**（STATISTICAL_RULES.md）：覆盖样本量不足、组内方差为零、缺失比例过高、统计假设不成立、字段单位不明、数据库连接失败，以及材料缺失/无法验证/执行报错、输出合同校验失败；写明识别条件、处置方式、输出与恢复，不静默修改或掩盖异常。
- **真实失败案例**（FAILURE_CASES.md）：沉淀本地试验中观察到的 10 条失败与误用（未交源码却报告完成、提供工具但未被直接调用、质控筛选未提示分母变化、图中文字碰框、比较方向写反、未做多重校正、乱序配对错位、嵌套字段误报、入口未被采用、1.6 加代码增耗时无增益）及方法层常见陷阱与三条交付纪律。
- **不确定性与金标准**（STATISTICAL_RULES.md 第三节）：数值/结构/操作结果保留原始快照哈希、SQL 与参数、脚本与种子、versions.json、steps.json 与 sha256.json；主观判断写明来源定位、可接受范围和需人工确认的环节。
- **数据字典模板**（DATA_DICTIONARY_TEMPLATE.md）：空白模板，覆盖数据源版本、观测单位与主键、字段字典（单位/允许值/缺失码/类别码）、口径与排除规则、待确认问题，可直接复制到新数据使用。

## 最小调用示例与可复用模板

以下示例数据均为自建合成演示值，仅说明接口与格式，**不是正式案例输入或结果**：

- **接口最小示例**：`python examples/minimal_example.py`，输入数组、调用方式与示意输出见 `examples/README.md` 和 `examples/example_output.json`。
- **完整流程示例**：`python examples/pipeline_example.py --out <空输出目录>`，在合成工单 `examples/sample_case/`（10 行、含 1 个缺失单元）上走通 `audit.Run` 清洗与描述统计、`check_summary` 独立复算、`infer.contrast` 与 `result.json` 写出；示意输出见 `examples/README.md`。
- **报告模板**：`REPORT_TEMPLATE.md` 是空白模板，列出任务口径、清洗留痕、描述统计、推断与效应量、图与来源定位、限制和自查清单，可直接复制到新课题使用。

## 好效果

以下均为本地工单观察，不是平台正式分；正式评测由平台三个固定案例决定。

- 六组消融 19 份答卷的 355 个结构化字段全部正确，551 个人工评分项合计 1,856/1,900；15 份已交源码在独立目录复跑成功，原始输出可复现。
- 1.2 轮 12 份新答卷均可复算，与首版相比两平一负；1.3 轮 16 份中 14 份可独立复跑。
- 1.4 轮本地三题：首版 83 次请求、652.33 秒；1.4 为 91 次、671.47 秒；TRAE 匿名首评对首版一胜两平。
- 正式记录：1.5 在运行文件与首版逐字节一致的条件下获正式分 74.3333（#177110），较首版 #156875 的 72.3333 高 2.00；本版延续同一运行文件与补项思路。

已知缺口，如实保留：

- 19 份中 4 份未把源码放进交付目录，却仍报告完成；
- 12 次提供统计工具，仅 1 次记录到直接调用 infer.py；
- 1.2 轮四组答卷均未提示质控筛选会改变有效配方数。

## 版本与维护

版本记录（1.0 → 1.5 → 1.7 → 1.8）、运行文件哈希、依赖与安装方式、维护约定与已知缺口见 `CHANGELOG.md`。1.8 与 1.0 的 5 个运行文件逐字节一致；新增内容仅为文档、示例、模板与维护记录。

## 复跑与自查

- `python infer.py`：接口自测；
- `python examples/minimal_example.py`：最小调用示例，输出应与 `examples/example_output.json` 一致；
- `python examples/pipeline_example.py --out <空目录>`：完整流程示例；
- `python contract.py check INPUT OUTPUT WORK/checklist.json WORK/verified.json`：回读合同与文件哈希。

接口细节见 methods.md，完整流程见 SKILL.md，七类情形与异常处置见 STATISTICAL_RULES.md，失败案例见 FAILURE_CASES.md。
