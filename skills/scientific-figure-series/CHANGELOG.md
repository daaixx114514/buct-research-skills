# 版本与维护信息

本作品是玻尔北化第二期第 5 题（G01 科研绘图·系列图的素材与风格统一）的系列图 Skill，当前版本 1.4。全部文件为 UTF-8 文本，不含二进制、符号链接、账号、密码、令牌或 API Key。

## 版本记录

| 版本 | 日期（北京时间） | 变更 | 正式记录 |
| --- | --- | --- | --- |
| 1.0 | 2026-12-12 | 首版：`SKILL.md` + `svgtools.py` + `contract.py` | #156877，正式分 74 |
| 2.0 | 2026-12-12 | 增加 `series.py` / `regions.py` 等区域与系列装配 | #157107，正式分 71.25 |
| 1.3 | 2026-12-15 | 精简为原生图层 + `series.py` 可选装配，补充提示词与校样流程（公开分支 `bohrium-g01-v13`，即 `bohrium-g01-series-style`） | #164247，正式分 75.5（本题最佳；原包待核，公开源码不作已核验原件） |
| 多场景盲测版 | 2026-12-15 | 增加 `svg_roles.py`、`raster_guard.py`、`visual_sheet.py`、`series_kit.py`，更新 `audit.py` / `check_result.py`，拆分按需文档 | #165063，正式分 74.5 |
| 1.4 | 2026-12-24 | 重写 `SKILL.md` 与 `SUBMISSION.md`，新增 `scan.py`、`README.md`、`requirements.txt`、本文件；其余 24 个运行与示例文件与多场景盲测版逐字节一致 | 本地候选（是否投递见迭代记录） |

## 文件清单与 SHA-256（1.4）

| 文件 | 字节 | SHA-256（前 12 位） | 与多场景盲测版 |
| --- | ---: | --- | --- |
| `SKILL.md` | 9686 | `755f914882ed` | 重写 |
| `README.md` | 7851 | `8d1bfbb9b44b` | 新增 |
| `SUBMISSION.md` | 8842 | `d62e6573a6b2` | 重写 |
| `CHANGELOG.md` | 本文件 | — | 新增 |
| `requirements.txt` | 725 | `57c66896e687` | 新增 |
| `GITHUB_URL.txt` | 110 | `5c75dc2dc0c3` | 链接更新 |
| `scan.py` | 8864 | `c88d5526c76a` | 新增 |
| `svg_roles.py` | 17390 | `73f6fda6c84e` | 一致 |
| `series.py` | 14354 | `5c8fd8a4e74b` | 一致 |
| `guard.py` | 17605 | `a391ec33edff` | 一致 |
| `render.py` | 7411 | `448d6bca0a5e` | 一致 |
| `audit.py` | 24806 | `7e95b63a5ffe` | 一致 |
| `fonts.py` | 5392 | `9adc21778e48` | 一致 |
| `raster_guard.py` | 8680 | `4a3b950f0b37` | 一致 |
| `visual_sheet.py` | 9786 | `9f344ca72833` | 一致 |
| `series_kit.py` | 13644 | `b97aa1470b2a` | 一致 |
| `check_result.py` | 22690 | `33c24366e06e` | 一致 |
| `STYLE.md` | 6196 | `e2ec05027ba9` | 一致 |
| `CHECKS.md` | 4481 | `8054e2d89a6c` | 一致 |
| `REPLAY.md` | 6064 | `92b9aaadc5b8` | 一致 |
| `SERIES_KIT.md` | 5803 | `8e01bd6925d4` | 一致 |
| `VISUAL_SHEET.md` | 4237 | `04134554783c` | 一致 |
| `example/A.svg` | 1458 | `1b831596f016` | 一致 |
| `example/A.map.json` | 431 | `887b87a9d0ce` | 一致 |
| `example/B.svg` | 1456 | `bc32d9cdafbb` | 一致 |
| `example/B.map.json` | 431 | `0cc96aa11519` | 一致 |
| `example/style.json` | 1468 | `1396abe5f2c9` | 一致 |
| `example/locks.json` | 65 | `6f7ce0554b4f` | 一致 |
| `example/required.json` | 191 | `e220f1bcdc47` | 一致 |
| `example/edits.json` | 121 | `c55eae572ca5` | 一致 |
| `example/sheet.json` | 759 | `092b736cd589` | 一致 |

共 31 个文件（含本文件），合计 215,709 字节（约 211 KB），满足最多 50 个 UTF-8 文本文件、单文件不超过 500 KB、总计不超过 2 MB 的限制。

## 环境与依赖

- 运行位置：将本目录完整挂载为 `/skills/weekly-skill`；输入在 `/input`（`case.json` 与 `task.md`），工作目录 `/app/work`，结果目录 `/app/output`。
- Python 3.9+（本机验证版本 3.11.9）。核心脚本（`scan.py`、`svg_roles.py`、`series.py`、`guard.py`、`render.py`、`audit.py`、`fonts.py`、`series_kit.py`，以及 `check_result.py` 的路径与格式检查）只用标准库。
- 可选能力见 `requirements.txt`：Pillow（`raster_guard.py`、`visual_sheet.py`、PNG 预览与校验）；Inkscape / rsvg-convert / CairoSVG（`series.py --png` 的 SVG 预览）；Fontconfig（字体覆盖核验）；jsonschema（`check_result.py` 的 JSON Schema 校验）。
- 安装可选包：在技能包根目录执行 `python3 -m pip install -r requirements.txt`；无网络或平台已预装时按 `SKILL.md` 改用原生工具并披露差别。

## 维护约定

- 改运行文件前先对照上表哈希；任何运行文件改动都要重跑示例装配、合成验收与相应回归测试，并更新本表与 `SUBMISSION.md`。
- 仅修改入口、文档、依赖与链接时，其余运行文件必须逐字节不变；迭代测试位于对应轮次目录的 `test_identity.py`，运行 `python -B -m unittest discover -s iterations/05/精修1.4 -v` 复验。
- 新增示例须标明为合成演示，不得冒充正式案例结果；不得写入真实凭证或平台内部数据。
