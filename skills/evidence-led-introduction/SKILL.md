---
name: evidence-led-introduction
description: "Write or revise a scientific introduction and related work from author material and relevant sources. Build source-linked comparisons, bounded research gaps, and contributions aligned with completed, ongoing, or planned work."
---

# 引言与相关工作写作

## 触发条件

用户要写或重组引言、相关工作、研究空白及贡献，且给出作者材料与可用来源范围时使用。确认文章目标、读者、语言、引用体例及需要保留的可编辑格式。读真实原稿、文献和原始附录，根据实际范围决定是否补查资料。

## 关键决策

1. **建立必要的问题背景。** 从研究对象、实践难点与已知证据进入目标问题。只留下读者理解论证所需的背景事实。用原文短引、页或行记录每个关键外部论断。
2. **沿共享比较轴组织近邻工作。** 先按方法、观察单位、指标定义、测量条件和基线提取，再逐轴比较。直接排序要求数据口径、单位、适用条件和比较基线足以对齐。口径不同时各自陈述条件和结果，说明能支持的比较范围。对已提供但未纳入的重要来源记录理由。
3. **空白接到具体证据。** 把比较结论收束为文献集合、研究对象、条件及问题上的边界。写清哪些证据仍缺，哪些只是本稿给定资料尚不能判断。范围有限时避免把缺证写成领域从未尝试。
4. **贡献回到作者材料。** 拼接背景、比较、空白与本稿回应，保留一篇可进入论文的连续成稿。已完成、进行中和计划中的工作分别按实际时态表述。验证范围、实验数量和性能只用原稿证据支持的内容。
5. 对跨单位比较、早期结果和选材困难打开[比较、空白与贡献核验](references/argument-checks.md)。台账接口和复现路径见[输出与工具](references/output-contract.md)。

## 交付

先写完整、连贯及可编辑的成稿，再交付引用表、论断来源表、比较矩阵和必要的不确定项。结果包含原始标识、约定字段、运行状态、真实来源和变更。PDF 证据用文件名与 1 起算物理页，纯文本核对原件编号后的实际行，还可补章、段、表或面板。

~~~sh
python scripts/introduction_workbench.py finalize inputs/case.json work/introduction.json --input-root inputs --output-root outputs
~~~

需使用 Python 3.9+ 标准库。核对 PDF 数字层可用 Poppler pdftotext。原件暂不可读时保留已有成稿和可以继续核查的位置。

## 验收

核对背景、相关工作、比较轴、限定空白、贡献与书目是否形成清楚的逻辑。正文每个量值能回到相同指标、条件和对象，贡献与作者原稿的完成状态一致。核查引用关系、正文措辞、待核项与终态成品，保留能证实局限的原件位置。
