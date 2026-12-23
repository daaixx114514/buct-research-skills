# 版本与维护信息

本作品用于平台固定案例的实际运行文件始终是 5 个：`SKILL.md`、`audit.py`、`infer.py`、`contract.py`、`methods.md`。自 1.0 起，这 5 个文件逐字节未变；后续版本只补充交付文档、依赖声明、公开链接、可复用示例与规范/案例文档。

## 版本记录

| 版本 | 日期（北京时间） | 变更 | 运行文件 | 正式记录 |
| --- | --- | --- | --- | --- |
| 1.0 | 2026-12-12 | 首版：流程说明、审计/统计/合同脚本与方法文档 | 5 文件（基准） | #156875，正式分 72.3333 |
| 1.5 | 2026-12-22 | 只补提交说明（`SUBMISSION.md`）、依赖声明（`requirements.txt`）与公开链接（`GITHUB_URL.txt`）；运行文件与 1.0 一致 | 同 1.0 | #177110，正式分 74.3333（较首版 +2.00） |
| 1.7 | 2026-12-23 | 保留 1.5 全部补项；新增最小调用示例与完整流程示例（`examples/`）、报告模板（`REPORT_TEMPLATE.md`）和本维护记录；运行文件仍与 1.0 一致 | 同 1.0 | 本地候选（1.8 的组成） |
| 1.8 | 2026-12-23 | 保留 1.7 全部内容；新增 `STATISTICAL_RULES.md`（七类情形规范、异常处置矩阵、不确定性/金标准）、`FAILURE_CASES.md`（真实失败案例与防错规则）与 `DATA_DICTIONARY_TEMPLATE.md`（数据字典空白模板）；运行文件仍与 1.0 一致 | 同 1.0 | 本地候选（是否投递见迭代记录） |

运行文件 SHA-256（前 12 位，1.0 至 1.8 一致）：

| 文件 | 字节 | SHA-256（前 12 位） |
| --- | ---: | --- |
| `SKILL.md` | 6675 | `6c30be25cfa4` |
| `audit.py` | 18290 | `00e0a12b9d99` |
| `infer.py` | 3224 | `d1dcbaf36a37` |
| `contract.py` | 3984 | `1630917a140d` |
| `methods.md` | 7923 | `f69ebbd0c689` |

## 环境与依赖

- Python 3.10+（本机验证版本 Python 3.11.9）；依赖见 `requirements.txt`：numpy、pandas、scipy、matplotlib（下限与验证版本见文件行尾注释）；安装：在技能包根目录执行 `python -m pip install -r requirements.txt`。
- 运行位置：将本目录完整挂载为 `/skills/weekly-skill`，输入位于 `/input`，输出写入 `/app/output`。

## 维护约定

- 改运行文件前先备份并对照上表哈希；任何运行文件改动都必须重新跑通全部自检并更新本表与 `SUBMISSION.md`。
- 不改变统计口径的文档、示例与模板补充可以沿用「运行文件逐字节不变」的方式随版本发布；新增示例必须明确标注为合成演示数据，不得冒充正式案例结果。
- 文档索引：`STATISTICAL_RULES.md`（七类情形与异常处置）、`FAILURE_CASES.md`（常见误用与失败案例）、`DATA_DICTIONARY_TEMPLATE.md`（数据字典模板）、`REPORT_TEMPLATE.md`（报告模板）、`examples/README.md`（最小调用示例）、`methods.md`（方法说明）。
- 自检命令（在技能包根目录执行）：
  - `python infer.py`：接口自测（独立、配对、Holm/BH、ANOVA）。
  - `python examples/minimal_example.py`：最小调用示例，输出应与 `examples/example_output.json` 一致。
  - `python examples/pipeline_example.py --out <空目录>`：在合成工单上走通清洗、描述统计、Welch 对比与 `result.json` 写出。
  - `python contract.py scan <INPUT> <work>/manifest.json` 与 `python contract.py check <INPUT> <OUTPUT> <checklist.json> <verified.json>`：输入盘点与合同/产物哈希回读。

## 已知缺口（如实保留）

- 早期 19 份本地答卷中有 4 份未把源码放进交付目录，却仍报告完成。
- 12 次提供统计工具时，仅 1 次记录到直接调用 `infer.py`。
- 1.2 轮四份答卷均未提示质控筛选会改变有效配方数。
- 自动校验无法判断实验是否真正独立；统计设计与因果解释仍需人工确认。
