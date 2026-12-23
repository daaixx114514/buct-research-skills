# 论文转学术 PPT · paper-deck

## 好任务

论文是连续叙述，学术汇报是页级离散表达：一页一个可验证主张，背后挂着原文某页某图，还要在给定模板里排得下、讲得通、打开就能放映。常见失败是摘要搬运、图号错位、数值与单位走样、整页截图不可编辑、备注复读页面、导出后版面崩坏。本技能把「先定页级主张与证据 → 用原生对象成稿 → 渲染核验 → 回填证据表」固定成一条可复跑的流程，并借鉴开源项目 `zsyggg/paper-craft-skills` 的 `outline` 角色结构与质量门思路（该项目的 paper-deck 是整页生图路线，本题要求可编辑，故只取其规划与质检方法，成稿仍用原生 PPT 对象）。

## 好作品

挂载为 `/skills/weekly-skill`，入口 `SKILL.md` 约 5 KB，一个脚本 `deck.py` 与合成示例 `example.py`：

- `deck.py survey`：一次盘点输入——case.json 合同、PPTX 模板逐页对象与版式、论文 PDF 每页字数/首行/图题候选、CSV 表头，写出 `survey.md/json`；
- 规划：`outline.md` 每页固定字段（Role / Message / Evidence / Source visual / Text / Notes+秒数 / Repair handle），先定证据再写标题；
- 库函数：`new_slide`、`fill`、`add_chart`（原生类别图，自带内嵌工作簿）、`add_scatter`、`add_table`、`add_picture`、`add_textbox`、`pdf_crop`（按裁切框取论文原图）、`set_notes`、`replace_text`、`set_cell`、`sync_chart`（缓存与工作簿逐值同步，含误差线）、`delete_slide`；
- `deck.py render`：LibreOffice → 本机 PowerPoint（或任务书导出命令），导出 PDF 与逐页 PNG；
- `deck.py verify`：页数/尺寸、母版版式主题哈希、每页备注、图表缓存与工作簿逐值一致、PDF 页数与文字/图片、`result.json` 合同字段；
- `deck.py evidence` / `deck.py result`：按逐页列表写 `evidence.md`（主张、原文定位、用时、复核），按 `output_contract` 回填 `result.json`。

依赖 Python 3.10+、python-pptx、lxml、openpyxl、PyMuPDF、Pillow；PDF 导出需要 LibreOffice 或 Windows PowerPoint，或按任务书导出程序。

## 好效果

本地证据（2026-12-23，本机 Python 3.11 / PowerPoint 导出）：

- 合成示例 `python example.py 新目录`：两页模板成稿（占位符 + 原生图表/表格 + 备注）、局部修订、同步图表到 2.0、写 `result.json` 与 `evidence.md`，导出 PDF 后复验通过。
- 回归测试 `python -B -m unittest discover -s iterations/08/独立重做 -v`：6 项通过。
- 归档论文工单（21 页综述 → 8 页中文组会报告，自动段 60 分）：
  - 两个独立子智能体按 SKILL.md 各跑一次：**60/60 与 60/60**（405 秒 / 395 秒），`verify` 全过，`evidence.md` 分别为 4806 / 5510 字节；原生图表缓存与内嵌工作簿逐值一致，原图裁切保留图号与刻度，备注含页级用时与 PDF 页码+图号。
  - 同题 8.1 基线（177308，运行代码与首版 156880 一致）：60/60。
- 修复记录：`render()` 的 PowerPoint 路径在含图片稿件上 `WithWindow=False` 打不开、`SaveAs` 偶发失败；已改为跨会话主目录锁（`~/.deck-render.lck`）+ 先带窗口打开 + 3 轮重试回退，并实测两进程并发渲染含图片稿件均成功。

平台固定案例的质量、效率与增益以同条件正式评测为准。
