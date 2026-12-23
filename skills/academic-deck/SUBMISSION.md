# 学术演示文稿生成与修订 · academic-deck

## 好任务

学术汇报的难点不在把段落搬进页面，而在取舍、重排和可核验：模板母版、原生图表与内嵌工作簿、表格字色、上下标、讲者备注、导出 PDF，改一处常常漏另一处。本技能给执行 Agent 一套按题面重新设计的精简工具与流程，覆盖「按模板成稿」和「修订既有稿件」两条主线。

## 好作品

技能挂在 `/skills/weekly-skill`，入口 `SKILL.md` 约 4 KB，只有一个脚本 `deck.py` 和合成示例 `example.py`：

- `deck.py survey`：一次盘点输入（case.json 合同、PPTX 逐页对象/图表/备注、PDF 页码与图题、CSV 表头），写出 `survey.md/json`；
- 库函数：`inspect_deck`、`replace_text`（按 run 替换，保留上下标与颜色）、`set_text`、`set_cell`、`set_notes`、`new_slide`、`fill`、`add_chart`、`add_table`、`add_picture`、`add_textbox`、`pdf_crop`；
- `sync_chart`：就地同步图表 `<c:numCache>` 与内嵌工作簿中 `<c:f>` 引用的单元格，误差线正负缓存与引用单元格一起更新；
- `deck.py render`：LibreOffice → 本机 PowerPoint（或任务书导出命令），导出 PDF 并生成逐页 PNG；
- `deck.py verify`：页数/尺寸、母版版式主题哈希、每页备注、图表缓存与工作簿逐值一致（含误差线）、PDF 页数与文字/图片、`result.json` 合同字段；
- `deck.py result`：按 `output_contract` 回填 `result.json`（`case_id` 取原值，缺键按类型补空，类型不符报错）。

依赖 Python 3.10+、python-pptx、lxml、openpyxl、PyMuPDF、Pillow；PDF 导出需要 LibreOffice 或 Windows PowerPoint，或按任务书给的导出程序。

## 好效果

本地证据（2026-12-23，本机 Python 3.11 / PowerPoint 导出）：

- 合成示例 `python example.py 目录`：两页模板成稿、原生图表/表格/备注、按 run 改标题、改表格字色、同步图表到 2.0，`verify` 通过并写出 `result.json`；导出 PDF 后复验通过。
- 归档改稿工单 `exam/edit` 的 `starter.pptx`：`sync_chart` 一次写入 Q1 六组新均值与 SD，缓存、误差线正负与内嵌工作簿逐值一致，四页的版式/母版/主题哈希与备注保持原样；只改工作簿不改缓存时 `verify` 报出不一致。
- 回归测试 `python -B -m unittest discover -s iterations/09/独立重做 -v`：14 项通过。
- 同条件本地对照（归档 `edit`/`pitch`/`paper` 三工单，hy4flash-free，64 步 / 900 s，与 9.2 候选各 1–2 卷）：

| 工单 | 组 | 步数 | 耗时 | 自动分 |
| --- | --- | ---: | ---: | ---: |
| edit | 9.2 | 52 / 44 | 286.2 / 236.2 s | 70/70 ×2 |
| edit | 本技能 | 43 / 51 | 208.1 / 259.1 s | 70/70 ×2 |
| pitch | 9.2 | 39 | 280.6 s | 68.67/70 |
| pitch | 本技能 | 54 | 360.4 s | 70/70 |
| paper | 9.2 | 65（步数上限） | 497.0 s | 57/60 |
| paper | 本技能 | 65（步数上限） | 523.8 s | 57/60 |

自动分不劣于 9.2（edit 持平、pitch +1.33、paper 持平）；`edit` 平均耗时 −10.6%，`pitch`/`paper` 步数与耗时更高；`paper` 两组都撞 64 步上限而缺 `evidence.md`。每格 1–2 卷，仅作本地对照；平台固定案例的质量、效率与增益以同条件正式评测为准。
