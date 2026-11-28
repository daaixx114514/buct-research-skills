---
name: latex-evidence-build
description: Write, revise or repair editable scientific LaTeX from a case brief, paper, data and template. Use for source-grounded scientific prose, equations, tables, citation repair, template migration, and reproducible compilation.
---

# 从原始材料交付可编辑稿件

先读案例，再写稿，再从实际交付目录重编。Harbor 里读取 /input/case.json、task.md 和对应附件，工作区为 /app/work，成品放在 /app/output。以下命令中的 S 指本 Skill 的安装目录，在 Harbor 中通常是 /skills/weekly-skill。

## 最短路径（按顺序做完，每步都留下文件）

~~~sh
S=/skills/weekly-skill
python3 "$S/scripts/inspect_project.py" /input/project > /app/work/inspect.json   # 工程目录按案例实际路径替换
~~~

1. **识别工程。** `inspect.json` 给出带 `\documentclass` 和 `\begin{document}` 的入口、子文件链、缺失的 `\input`、类与宏包是否可用、引擎建议、BibTeX/Biber 后端、Windows 专用字体，以及 README/recipe 中写明的配方和与源码的矛盾。案例或 README 指定的引擎和轮次优先；README 与源码冲突时按源码实际加载的后端构建，并把矛盾写进 `result.json`。
2. **先存一份 result.json。** 按 output_contract 写出 case_id 和全部字段，status 先填 partial，随后随稿件更新。
3. **复制再改。** 把原工程整体复制到合同要求的位置（通常 /app/output/manuscript），保留入口文件名、目录、子文件、类文件和标签，然后在实际被调用的子文件里做最小修改。原工程另存一份在 /app/work/original 用于 diff。
4. **构建。** 用下方 release.py 命令；需要反复改时直接重跑同一命令，旧的证据和 PDF 会被替换。读 `release.json` 的 state 和 `build-report.json` 的 diagnostics，按 file:line 修根因，不删内容消报错。
5. **检查成品并收尾。** 运行 check_delivery.py；它会核对合同字段、enum、文件，并在 PDF 文本里查 `??` 和 `[?]`。逐项对照任务要求的每个改动点，在 PDF 里找到它（数值、单位、编号、引文号）。全部通过才把 status 改为 complete；否则保持 partial 并写清缺什么。

预算紧时先完成 1–4 得到可编辑源与 PDF，再补证据表。

## 先确认要交什么

- 对照 task.md 和 output_contract，列出文体、读者、语言、模板、指定引擎、每个文件名与 JSON 字段。把任务里的每个动词短语（替换公式、加表、引用某文献、填某字段、保留某结构）拆成一条验收项，记入 `result.json` 的 changes，并写明稿件位置。
- 建立一份短的工作底稿，每项记录「原始材料定位和事实｜稿件中放在哪里｜怎样复核」。读原论文时用 pdftotext -layout 查找相关页，再渲染有上下标、单位、复杂表头或图片的页面。对同一指标保留实体、样本/条件、数值、单位、精度和限定语。
- 有多个版本时按案例指定的权威来源判定。案例未指定时，核对修订时间、记录状态和原始证据，记录采用理由；证据无法裁决时列出冲突定位，交付已能确定的正文。不要用文件名或主题标签推断事实。

## 写进读者能使用的稿件

**证据写稿。** 结果段从明确的组间或条件差异写起，随后给比较基准、数值、单位和限制。区分观察、计算与解释。未做显著性检验时不用“显著”。材料明确禁止报告的量（例如未校准面积时的扩散系数）不写进正文。

**在模板上修改。** 以指定类、示例入口和宏调用为骨架；先完成题名、作者、栏目编号等真实必填项，再放入内容。源材料缺失的必填数据按任务约定标记。保留已有标签和文件结构，把公式和表格写成 LaTeX。若输入是待修工程，保存一次原始失败日志，定位报错的子文件和行。

**数值与引用。** 表格逐行照抄原始文件的数值与精度，单位写在表头；派生列（如差值）写明算式并在底稿里复算。公式用 equation/align 加 label，正文用 `\ref`/`\eqref` 引；图、表 label 放在 caption 后。新文献加入工程已有的 .bib 文件，键与正文 `\cite` 完全一致，只用材料给出的元数据。`\ref`/`\cite` 键与定义不一致时，优先改引用处使其指向现有条目，不另造重复条目。均值、标准差等可用 [逐项核验手册](references/fact-checks.md) 的工具复算。

**环境缺口。** 缺类、宏包或字体时先在工程和案例资源里找。命名类缺失且任务要求保留时，不替换类伪造成功 PDF，交付可编辑源和诊断，status 为 partial。Windows 字体（Times New Roman、ctex `fontset=windows`）在 Linux 缺失时，按 [字体缺失](references/build-guide.md#字体缺失) 做最小、可逆、已记录的替换，并在 result.json 写出原配方和替换理由。

## 构建

~~~sh
python3 "$S/scripts/release.py" --project /app/output/manuscript --main main.tex --engine xelatex --before /app/work/original --work /app/work/rebuild --evidence /app/work/evidence --pdf /app/output/manuscript.pdf
~~~

替换入口、引擎和路径；有原工程才加 --before（生成 source.diff）。`--bibliography auto` 会根据 .aux/.bcf 自动跑 BibTeX 或 Biber 并编译到辅助文件稳定。中文大工程首次编译慢时加 `--timeout 400`。自定义索引、术语表或 makefile 用案例原生配方在干净副本复编。调试见 [build_tex.py 和编译手册](references/build-guide.md)。把 evidence 里的 release.json、build-report.json 与最终 .log/.blg 复制到合同允许的位置（或在 result.build 中摘录命令、轮次、状态与 PDF SHA-256）。

## 最后检查

~~~sh
python3 "$S/scripts/check_delivery.py" --case /input/case.json --output /app/output --artifact manuscript/main.tex --artifact manuscript.pdf
~~~

每个必需交付文件重复一次 --artifact。errors 非空就修复后重新构建并复查。然后：

1. 渲染受影响页（`pdftoppm -r 80 -f N -l N -png`）看公式、表格、编号、字体与裁切，用 pdftotext 核对数值。为每个关键结果写一条定位「原文件行/表行 → 成稿文件行与 PDF 页」。
2. result.json 填写 case_id、全部合同字段、稿件路径、changes（每条验收项及其位置）、sources、build（引擎、后端、轮次、命令、状态、PDF 哈希、原配方与任何替换）、uncertainties（材料缺失、解释未定、环境阻塞分开写）。只列真实产生的文件。

Harbor 要求 result.json。若输入以 id 表示案例标识，将该原值写入 result.case_id。对于明确只收附件、且未提供 output_contract 的本地任务，可在检查命令加 --artifacts-only。
