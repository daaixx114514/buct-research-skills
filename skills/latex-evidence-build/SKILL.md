---
name: latex-evidence-build
description: "Write, repair or migrate scientific LaTeX using the original template and evidence. Deliver an editable project and verify its compiled PDF, citations, equations, tables and case-specific results."
---

# 交付可编辑的 LaTeX 稿件

打开 /input/case.json、task.md、原稿、模板和事实来源。按原合同保存第一份 /app/output/result.json，随后随稿件更新。内联正文字段写出正文，附件路径填写实际交付位置。中间材料放到 /app/work。按任务决定落笔位置。

| 本案要交什么 | 先做的编辑 |
| --- | --- |
| 新写段落或章节 | 从论文、笔记或原始数据找出对象、条件、数值、单位和限定语，直接写成指定体裁的稿件。将公式、结果和引用插到论文实际调用的子文件中。 |
| 修已有工程 | 从主入口追到报错的子文件、标签和 bib 键。保留原失败日志，核对标签定义和引文实际条目，修改最小范围并按原配方复编。 |
| 迁移到指定模板 | 从模板示例入口及类宏出发，逐项填入作者、栏目信息等必填项，迁入正文、可编辑表格、原图和文献。保留已提供的模板类、资源、相对路径。缺项写明需要补什么。 |

每项编辑在工作底稿记下材料出处、稿件位置和具体验收条件。原稿只需订正数值、标签或表格时，直接修原有行并保留构建配方与目录。按合同将各组放回相应行；一两个已报告的数值可直接在原子文件中逐项核对。原工程已有生成步骤、稿件的派生量需要重算或合同要求数据联动时，再建立可复算的单一来源并记录筛选、分母与舍入。生成表格应输出完整 tabular 环境，或只在原表中引用数值宏；在干净副本实际运行准备程序和编译配方。公式回查符号、负号和分母，表格回查行组、列、单位和精度。图表题注后放标签，保持正文引用可解析。

**按本案配方重编交付工程。** 在新的干净副本中运行模板说明指定的引擎、预处理、BibTeX/Biber 和轮次。从终轮日志确认图表、公式、引文编号收敛；检查 PDF 受影响页的渲染和文字。已有工程使用原构建入口。普通单引擎工程可执行：

~~~sh
S=/skills/weekly-skill
python "$S/scripts/build_tex.py" release --project /app/output/manuscript --main main.tex --engine pdflatex --work /app/work/rebuild --evidence /app/work/build-evidence --pdf /app/output/manuscript.pdf
~~~

**检查实际 PDF 中的表格。** 如果表来自带唯一行键的 CSV/TSV，先选同一版本和条件，再用一个行模式逐行覆盖原表。下面仅为调用示例（分组列 group、数值列 yield、条件 time=12）；把页码、列、条件及正则按真实 PDF 的 pdftotext -layout 输出替换。

~~~sh
python "$S/scripts/check_rendered_table.py" --source /input/readings.csv --pdf /app/output/manuscript.pdf --key group --value yield --where time=12 --first-page 2 --last-page 2 --header "Yield (%)" --row '^\s*{key}\s+(?P<value>[\d.−-]+)\s*$' --report /app/work/table-proof.json
~~~

程序按原表确定要核的每行，记录原行号、成品页码、提取行和实值。0 表示所有选中行匹配，1 表示缺行、重复或值不同，2 表示材料或检查设置无法使用。分组键出现多次时先缩小时间、页码或表头范围。多行表头、无文字层或需要换算的表可逐项用[独立事实核对与编译手册](references/build-guide.md)或逐页图像核查。还需核对文中重复提及的数据、符号与单位。

将本案要求的可编辑工程、实际 PDF、必要的原始构建日志或可迁移命令及版本差异写回合同。逐个核对附件、字段类型和状态枚举；可用 build_tex.py check-delivery 检查。缺引擎、类、字体、数据或字段时保存已完成稿和实际报错。普通示例和命令参数见[编译手册](references/build-guide.md#最小调用示例)。Python 3.9+；表格核验另需 Poppler 的 pdftotext。
