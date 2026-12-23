# 版本与维护信息

本作品运行与说明文件为 `SKILL.md`、`OPTIONS.md`、`contract.py`、`engine.py`、`qc.py`、`selftest.py`、`fixture/table.csv`、`fixture/table.json`、`fixture/paired.csv`、`fixture/paired.json`。自 3.0 起这 10 个文件逐字节未变；3.0.1 只补充提交说明、依赖声明、维护信息与公开链接。

## 版本记录

| 版本 | 日期（北京时间） | 变更 | 运行文件 | 正式记录 |
| --- | --- | --- | --- | --- |
| 1.0 | 2026-12-12 | 首版 | 基准 | #156874，正式分 72.6667 |
| 2.0 | 2026-12-12 | 后续功能版 | 有改动 | #157096，正式分 69 |
| 3.0 | 2026-12-12 | 逐格复核、十进制计算与跨表对齐修订版 | 基准 | #158064，正式分 73.3333（本题最佳） |
| 4.0 | 2026-12-16 | 后续多轮修订版 | 有改动 | #166122，正式分 67.3333 |
| 3.0.1 | 2026-12-23 | 回到 3.0：运行与说明文件逐字节不变，只重写 SUBMISSION.md、新增 requirements.txt 与本维护记录、更新公开链接 | 同 3.0 | 本地候选（是否投递见迭代记录） |

运行文件 SHA-256（前 12 位，3.0 与 3.0.1 一致）：

| 文件 | 字节 | SHA-256（前 12 位） |
| --- | ---: | --- |
| `SKILL.md` | 6339 | `e09d2a372c2d` |
| `OPTIONS.md` | 9046 | `96ad85b08acc` |
| `contract.py` | 10382 | `3ee2bdfc1f7e` |
| `engine.py` | 20888 | `dc15791f9c52` |
| `qc.py` | 14407 | `05b757627f48` |
| `selftest.py` | 12767 | `5bc58fcb156b` |
| `fixture/table.csv` | 589 | `50effcb214b1` |
| `fixture/table.json` | 1438 | `566d04880499` |
| `fixture/paired.csv` | 175 | `1c49691013b9` |
| `fixture/paired.json` | 667 | `86cc7b2e9cc4` |

## 环境与依赖

- Python 3.10 或更新版（本机验证版本 Python 3.11.9）；核心流程只用标准库（decimal、csv、json、hashlib 等），无必需第三方依赖，见 `requirements.txt`。
- 安装：无需额外安装包；如需统一执行可运行 `python -m pip install -r requirements.txt`（空操作）。运行位置为将本目录挂载到 `/skills/weekly-skill`，按 SKILL.md 与 OPTIONS.md 使用。

## 维护约定

- 改运行文件前先对照上表哈希；任何运行文件改动都必须重跑 `python -B selftest.py` 与合成示例并更新本表与 `SUBMISSION.md`。
- 不改变口径的文档、依赖与链接补充可以沿用「运行文件逐字节不变」的方式随版本发布；新增示例必须明确标注为合成数据，不得冒充正式案例结果。
- 自检命令（在技能包根目录执行）：
  - `python -B selftest.py`：12 组自测，覆盖解析、审计、聚合、多重集、异常、SQL、合同、文件完整性与规模。
  - `python -B qc.py run fixture/table.csv fixture/table.json <新目录>`：在作者合成样例上生成清洗表、逐格追溯、质量报告与运行记录。
  - `python -B qc.py verify fixture/table.csv fixture/table.json <新目录>`：独立回读并核验产物哈希与规则。

## 已知缺口（如实保留）

- 面向论文转录和中小型汇总表；复杂 Excel 版式、复合单元格和跨表主键需按真实语义先做可逆适配。
- 数据没有给出足够依据时保留原值及待确认原因，不猜测填补；没有规则支持的同键冲突送复核。
- 本地 12 组自测只验证功能与可复算性，不等于平台正式分；正式三例及与基础 Agent 的增益由平台同条件评测。
- 历史 4.0（#166122，67.3333）低于首版，本题保留 #158064（73.3333）为最佳。
