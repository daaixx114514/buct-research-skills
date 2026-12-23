# 学术 PPT 模板与格式适配 · 1.1

本版以正式首版 #156882（正式分 72.6667，本题最高）为基线。运行文件（SKILL.md、deck.py、compare_decks.py、source.py、example_deck.py、slides.md、contract.py）与首版逐字节一致；1.1 只重写本提交说明、补 requirements.txt 与 CHANGELOG.md 并更新公开链接，不改变运行行为。改动清单与运行文件哈希见 CHANGELOG.md。

## 好任务

学术报告换模板时，封面相似不能证明整册继承了目标母版。科研人员和 Agent 容易把“看起来像”当成“真的套上了”：用空白稿仿造版式、复制带原 rId 的 XML 导致媒体断链、图表改成图片、页脚和页码凭印象写。本工具把“先核实真实母版与继承链，再做内容守恒映射，最后逐页对照成品与证据”固定成流程，让每一步都能被复算和抽查。

## 好作品

将本目录完整挂载为 `/skills/weekly-skill`，按 SKILL.md 执行。流程是：

1. `contract.py scan` 盘点输入、合同键与文件哈希；
2. `deck.py inspect` 分别解包原稿与目标模板，沿 slide → slideLayout → slideMaster → theme 追踪继承，列出真实版式、占位符 idx、主题字体与颜色、页脚与安全区；
3. 建立内容守恒表（每页角色、主张、图片哈希、图注、原生图表数据、表格、引用、备注、顺序），定位到论文页与图号；
4. 以目标模板为 base 组合：`mode=edit` 用于原稿已继承目标母版，`mode=compose` 用于跨稿迁移，显式指定 master 与 layout，缺失槽位时记录每个例外坐标与理由；
5. `python deck.py render` 用真实渲染器导出 PDF 与逐页图，逐页比对文本、单位、图表与备注；
6. `compare_decks.py old.pptx new.pptx changes.json` 输出差异矩阵（源页、目标页、母版、版式、占位符 idx、继承或覆盖、字号颜色、留白溢出、修复前后、渲染证据）；
7. `contract.py check INPUT OUTPUT WORK/checklist.json WORK/verified.json` 回读清单列出的键、必交文件非空与 SHA-256；标准 object 模式有 jsonschema 时执行模式校验，否则只做部分检查，自由文本合同与视觉质量另作人工逐项回读。

输入为实际提供的 PPTX（原稿与目标模板）、论文或原稿材料与任务书；输出按合同写入 `/app/output`，含可编辑 PPTX、由其真实渲染的 PDF/逐页预览、备注、结果 JSON 与证据附件。

## 最小调用示例（合成演示数据）

`example_deck.py` 在本地生成两页合成示例，全部为自建演示数据，**不是正式案例输入或结果**；演示文件为二进制 PPTX，不随文本提交包分发，运行命令即可复现：

```sh
python -B example_deck.py demo
```

示意输出（**示例输出**，本机实测）：

```text
Example: 2 layouts, 60 seconds, 1 native chart, 1 targeted text change
```

运行后在 `demo/` 生成 `template.pptx`、`talk.pptx`、`plan.json`、`talk.audit.json`、`edit.json`、`revised.pptx`、`revised.audit.json`、`delta.json`；`template.pptx` 采用 12×6.75 英寸画布和两个命名版式。打开 `demo/talk.audit.json` 可查逐页真实母版/版式摘要、占位符 idx、字体与图表源值。示例只演示接口与继承链检查，不代表任何正式模板或论文。

## 好效果

以下是已归档的本地证据，不是平台正式分。

- 25 份历史计划重建与复核，22 份通过；失败项与原因逐条留在历史复核记录里。
- 47 次会话中 23 次纳入主试验，其余按服务中断 13、补充题 5、回执缺失 4、输入模板损坏 2 分开统计，不并入成绩。
- 离线检查 98 项（核心 43、版式 21、主张 12、绑定 22），全部在真实成品上执行。
- 自建模板重新打开后，两页的母版及版式摘要均与目标一致；修改标题后仍保留原图表。PowerPoint 导出后两页实测均为 864×486 pt。
- 3.4.0 本地整组试验曾得 85 分参考，但正式提交的 3.4.5 只拿到 68 分：本地分不能替代平台正式分，这也是本版退回首版基线的原因。

已知缺口，如实保留：

- 本地自建的模板示例只能证明继承链与重排函数的行为，不能证明对任意真实模板都成立；
- 哈希与 XML 检查能识别布局关系，无法单独证明字号、阅读顺序与演讲质量；
- 平台三个固定案例的评法未公开，本版不声称能超过 72.6667。

## 依赖与安装

Python 3.10+；python-pptx 1.0.2、lxml 6.1.1、Pillow 12.2.0、PyMuPDF 1.25.3（本机验证版本，下限见 [requirements.txt](requirements.txt)）；安装：

```sh
python -m pip install -r requirements.txt
```

渲染 PDF 与逐页 PNG 还需要本机 LibreOffice 或 Microsoft PowerPoint（路径与回退方式见 slides.md）；依赖不足时可用已有 OOXML、pdftotext、pdftoppm 等工具补足，但禁止伪造软件调用。优先使用预装环境。

## 适用边界与异常处理

- 适用：把已有学术演示或论文内容迁入指定 PPTX 模板，核验真实母版、布局、占位符和主题继承，逐页适配字体、图表、页码与版式并保留渲染证据。
- 不承担：论文写作与演讲训练；纯扫描件或纯图片页只能核对像素与版式，不能还原可编辑结构；需要真实 PPTX 输入与目标模板，模板缺失时报告未能套用，不冒称用了指定母版。
- 异常处置：版式缺槽、母版损坏、字体替换、媒体断链、页码字段失效与渲染偏差分别记录；渲染失败时保留真实 PPTX、XML 级证据与失败原因并标部分完成，不另画相似 PDF 冒充导出件；材料缺失、证据不足、执行报错与无法验证分开记录，不用示例代替实测。
- 编辑失败时保留上一次可打开版本；优先压缩冗词、重排行距与容器、把次要解释移到备注，再考虑调整字号，不突破模板下限。

## 版本与维护

版本记录（8 个历史提交与本地迭代）、运行文件哈希、依赖与维护约定见 [CHANGELOG.md](CHANGELOG.md)。本版运行文件与首版 #156882 逐字节一致；任何运行文件改动都必须重跑合成示例、逐页渲染核对与离线检查并更新本表。

## 复跑与自查

- `python -B example_deck.py demo`：生成两页合成示例与编辑前后版本。
- `python -B deck.py render demo/revised.pptx demo/render`：用本机 Office 渲染器真实导出 PDF 与逐页 PNG（无渲染器时保留 PPTX 与失败证据）。
- `python -B compare_decks.py demo/talk.pptx demo/revised.pptx changes.json`：比较源稿与成品的差异矩阵。
- `python -B contract.py scan <INPUT> <work>/manifest.json` 与 `python -B contract.py check <INPUT> <OUTPUT> <checklist.json> <verified.json>`：输入盘点与合同/产物哈希回读。

接口细节见 slides.md，完整流程见 SKILL.md。
