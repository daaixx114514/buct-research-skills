---
name: bilingual-paper-alignment
description: "Translate scientific papers and excerpts into aligned editable text, maintain precise notation and source locators, and audit terminology, quantitative assignments, formulas, and cross-references."
---

# 科研文献翻译

## 触发条件

用户需要科研文章的目标语言译文、双语对照或已有译稿核验。先核对可用原件、源和目标语言、翻译范围、术语约定、稿件格式及是否需要版式预览。根据范围读取正文章节、表题、图注、公式、脚注及引用。

## 关键决策

1. **先冻结原件覆盖清单。** 为原稿单元分配稳定 ID，保留实际文件名、物理页或原文件行、标题层级和段首。双栏与跨页先查阅读顺序。图像文字和标识存在歧义时回看原页，记录未收到与不可辨的单元。按原结构与可读语义分段。
2. **保全科学含义。** 锁定同一义项的译名。组合术语优先按完整义项翻译，单独出现的词继续核对。按对象、实验条件和单位绑定数值，逐项核对带符号量、成对值、表格行列和分别关系。辨明否定、结果不显著、阈值、推断和因果的作用范围。公式和数字按原写法保留。图、表与式分别处理同号引用。
3. **保持两种语言相互可查。** 源锚点和译文沿用同一 ID，保留真正的上下文顺序、标题、正文、注释与参考文献结构。必要时可以由多个原段组成自然译段，保留独立来源索引。写作与格式调整可参考[翻译决策](references/translation-decisions.md)。
4. **按实际可见材料交付。** 提前保存可独立使用的完整区段，分别记录未收到、不可辨、源文冲突及术语待决。数字层、OCR 与人工转录分别标注。扫描式或多栏挤压的文字在可以打开的原件坐标复核。

## 交付

输出可编辑译文、受要求的双语对照和术语表，以及每段对应实际原件的锚点。按合同写结构化结果、状态、来源、实际修订记录和不确定项，输出指定原生文件及真实预览。工具可用于翻译、复核或拆分后的成稿。

~~~sh
python scripts/audit_alignment.py work/aligned.json --out work/alignment-audit.json
python scripts/case_gate.py inputs/case.json --result outputs/result.json --artifact translation.md
~~~

实际交付文件按用户要求命名。若成稿引用对齐清单或审计报告，将实物一并交付。只在结构化结果或成稿内提供对齐信息时，使用该文件内的真实定位。清单与可运行例见[对齐与复核](references/alignment.md)。

## 验收

逐单元对比内容、顺序、术语、单位、公式与引文。在论文结果和表格中人工复核数字对应的对象、条件和正负，排查同号图表及跨句否定作用范围。工作台的量值警示只覆盖可识别结构。用真实结果与原件确认已译范围、待核文字、参考文献和预览。
