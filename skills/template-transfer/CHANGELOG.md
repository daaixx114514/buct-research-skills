# 版本与维护信息

本作品用于平台固定案例的运行文件为 `SKILL.md`、`deck.py`、`compare_decks.py`、`source.py`、`example_deck.py`、`slides.md`、`contract.py`。自 1.0 起这 7 个文件逐字节未变；1.1 只补充提交说明、依赖声明、维护信息与公开链接。

## 版本记录

| 版本 | 日期（北京时间） | 变更 | 运行文件 | 正式记录 |
| --- | --- | --- | --- | --- |
| 1.0 | 2026-12-12 | 首版：SKILL、deck.py、compare_decks.py、source.py、example_deck.py、slides.md、contract.py | 基准 | #156882，正式分 72.6667（本题最佳） |
| 2.0 | 2026-12-12 | 后续功能版 | 有改动 | #157183，正式分 63.3333 |
| 3.4.5 | 2026-12-18 | 多轮试验后的发布版 | 有改动 | #168812，正式分 68 |
| 10.1 | 2026-12-22 | 基于首版，增加 contract.py 合同字段校验并改写文档 | 有改动（contract.py/SKILL.md） | #177136，正式分 70 |
| 1.1 | 2026-12-23 | 回到首版 #156882：运行文件逐字节不变，只重写 SUBMISSION.md、新增 requirements.txt 与本维护记录、更新公开链接 | 同 1.0 | 本地候选（是否投递见迭代记录） |

运行文件 SHA-256（前 12 位，1.0 与 1.1 一致）：

| 文件 | 字节 | SHA-256（前 12 位） |
| --- | ---: | --- |
| `SKILL.md` | 6023 | `86651adeb829` |
| `deck.py` | 12120 | `d6a9d3330081` |
| `compare_decks.py` | 1482 | `7501b53401cf` |
| `source.py` | 1707 | `02b3fce57485` |
| `example_deck.py` | 2308 | `eae0593721ee` |
| `slides.md` | 5118 | `d5270b9e68d1` |
| `contract.py` | 3984 | `1630917a140d` |

## 环境与依赖

- Python 3.10+（本机验证版本 Python 3.11.9）；依赖见 `requirements.txt`：python-pptx、lxml、Pillow、PyMuPDF；安装：在技能包根目录执行 `python -m pip install -r requirements.txt`（或优先使用平台预装环境）。
- 渲染 PDF 与逐页 PNG 还需要本机 LibreOffice 或 Microsoft PowerPoint；路径与回退方式见 `slides.md`。依赖不足时可用已有 OOXML、pdftotext、pdftoppm 等工具补足，但禁止伪造软件调用。
- 运行位置：将本目录完整挂载为 `/skills/weekly-skill`，输入在 `/input`，输出写入 `/app/output`。

## 维护约定

- 改运行文件前先对照上表哈希；任何运行文件改动都必须重跑 `python -B example_deck.py demo`、逐页渲染核对与离线检查并更新本表与 `SUBMISSION.md`。
- 不改变运行口径的文档、依赖与链接补充可以沿用「运行文件逐字节不变」的方式随版本发布；合成示例必须明确标注为示例，不得冒充正式案例结果。
- 自检命令（在技能包根目录执行）：
  - `python -B example_deck.py demo`：生成两页合成示例与编辑前后版本（示意输出 `Example: 2 layouts, 60 seconds, 1 native chart, 1 targeted text change`）。
  - `python -B deck.py inspect <pptx> <map.json>`：解包并输出真实母版、版式、占位符与主题摘要。
  - `python -B deck.py render demo/revised.pptx demo/render`：用本机 Office 渲染器导出 PDF 与逐页 PNG。
  - `python -B compare_decks.py demo/talk.pptx demo/revised.pptx changes.json`：比较源稿与成品。
  - `python -B contract.py scan <INPUT> <work>/manifest.json` 与 `python -B contract.py check <INPUT> <OUTPUT> <checklist.json> <verified.json>`：输入盘点与合同/产物哈希回读。

## 已知缺口（如实保留）

- 本地自建的模板示例（12×6.75 英寸、两个命名版式）只能证明继承链与重排函数行为，不能证明对任意真实模板都成立。
- 哈希与 XML 检查能识别布局关系，无法单独证明字号、阅读顺序与演讲质量，仍需逐页渲染与原文目检。
- 模板缺失时只能报告未能套用；扫描件与纯图片页不能还原可编辑结构。
- 历史版本 2.0、3.4.5、10.1 均低于首版 72.6667，本题后续只保留与首版运行文件逐字节一致的补项候选。
