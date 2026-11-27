---
name: latex-evidence-build
description: "Use for scientific LaTeX writing, revision, template repair or reproducible compilation. Deliver an editable source project and verify the compiled PDF, references, numerical claims and case contract."
---

# LaTeX 写作与编译

## 快速开始

首次使用可跑[最小编译示例](references/build-guide.md#最小调用示例)，观察引用如何从首次编译的未知编号收敛为公式号。需要 Python 3.9+ 和模板所需的 TeX 引擎。

比赛中先读 `/input/case.json`、题面和真实材料。按实际标识和 `output_contract` 写早期 `/app/output/result.json`，保存已经核实的内容、预期附件和当前缺项。中间文件放 `/app/work`，最终编辑稿与 PDF 按题面位置交付。

## 写作与材料核对

1. 核对任务语言、文体、模板、作者与引用要求。按题目把证据写进成稿，给数值保留对象、分组、单位、精度和条件。区分原文陈述、复算结果与解释。
2. 用工作表记录“来源位置 → 可编辑稿件位置 → 验收方式”。例如同一个数值同时出现在表和摘要，优先让两处引用同一个可编辑数据来源。需要复算或检测组别互换时，使用[事实核对](references/build-guide.md#facts--从材料到成稿的逐项核验)。
3. 保留模板类、宏、目录和重要标签。图表标签放在题注后，图表单位与正文统一，公式检查负号、下标和分母。修复已有工程时先保留原始日志，再从报错的实际文件和行改起。

## 从交付工程重编

优先使用题目指定的配方。常规单引擎工程可用下列命令，按案例替换引擎和路径。

```bash
python scripts/build_tex.py release --project /app/output/manuscript --main main.tex --engine pdflatex --work /app/work/rebuild --evidence /app/work/build-evidence --pdf /app/output/manuscript.pdf
python scripts/build_tex.py check-delivery --case /input/case.json --output /app/output --artifact manuscript/main.tex --artifact manuscript.pdf
```

检查最终轮日志、PDF 和源码树。运行成功、引用收敛后查看关键页的图表、公式、字号和裁切，再用原材料抽查稿件中的关键数值。实际输出、版本、构建路径和待确认项写回 `result.json`。缺引擎、字体、宏包或文献时保留源稿、日志和可交付部分，注明重编所缺材料。排障和真实日志字段见[编译与核验手册](references/build-guide.md)。
