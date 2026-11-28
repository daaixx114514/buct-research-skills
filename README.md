# 北化分站赛科研 Skills

十个 Skill 对应 Bohrium 北化分站赛第一期的十个赛题。每个目录提供 `SKILL.md`、合成示例及独立的核验或导出脚本。使用时先选对应题目，再按示例检查输入、产物和可观察的验收条件。

| 赛题 | Skill | 支持的核验 |
| --- | --- | --- |
| 文献文档解析 | [SKILL.md](skills/pdf-layout-evidence/SKILL.md) | PDF 坐标、双栏顺序、页边候选、表格定位 |
| 文献翻译 | [SKILL.md](skills/bilingual-paper-alignment/SKILL.md) | 段落顺序、术语、数字单位、引用公式 |
| 文献总结与结构化笔记 | [SKILL.md](skills/paper-evidence-notes/SKILL.md) | 章节笔记与答案的证据链 |
| Nanopublication | [SKILL.md](skills/evidence-nanopublications/SKILL.md) | 三层具名图和原文证据 |
| 文献知识图谱构建 | [SKILL.md](skills/literature-evidence-graph/SKILL.md) | 证据链、边方向、GraphML 与路径查询 |
| 学术语言润色 | [SKILL.md](skills/academic-edit-audit/SKILL.md) | 逐句数字、单位、引文和术语漂移 |
| 参考文献与引用管理 | [SKILL.md](skills/citation-integrity/SKILL.md) | 文献身份、首引顺序和文末编号 |
| 引言与相关工作写作 | [SKILL.md](skills/evidence-led-introduction/SKILL.md) | 空白推导、论断与来源映射 |
| 方法与实验章节写作 | [SKILL.md](skills/reproducible-methods-writing/SKILL.md) | 同一上下文的参数冲突和源文件位置 |
| LaTeX 写作与编译 | [SKILL.md](skills/latex-evidence-build/SKILL.md) | 清洁复编、引用收敛和成稿数值 |

> 补充：`skills/scientific-pdf-parser/` 是「文献文档解析」的另一实现，重点强化双栏阅读顺序判定、页眉页脚分离、表格假阳性过滤、矢量图按题注定位与参考文献拆分，可与 `pdf-layout-evidence` 的合同工具互补。

## 使用

选取对应目录，将其安装为 Agent Skill，或在任务里明确让 Agent 读取该目录的 SKILL.md。每题的入口说明提供调用示例、依赖及复核步骤。常规脚本使用 Python 3.9+ 标准库。PDF 几何提取使用 PyMuPDF 或 Poppler。TriG 导出可用 RDFLib 检查序列化。运行输入、工作目录和结果目录由每次调用提供。

脚本负责可以重复检查的结构、引用和一致性判断。语义准确性、证据是否支持论断、原页版面与符号需结合实际材料复核。

各工作流的常用入口：

- PDF：`skills/pdf-layout-evidence/scripts/build_result.py`
- PDF（改进引擎）：`skills/scientific-pdf-parser/scripts/parse_pdf.py`
- 翻译：`skills/bilingual-paper-alignment/scripts/translation_workbench.py`
- 结构化笔记：`skills/paper-evidence-notes/scripts/notes_workbench.py`
- 知识图谱：`skills/literature-evidence-graph/scripts/audit_graph.py`
- 学术润色：`skills/academic-edit-audit/scripts/edit_workbench.py`
- 引用管理：`skills/citation-integrity/scripts/citation_workbench.py`
- 引言与相关工作：`skills/evidence-led-introduction/scripts/introduction_workbench.py`
- Nanopublication：`skills/evidence-nanopublications/scripts/nanopub_workbench.py`
- 方法与实验：`skills/reproducible-methods-writing/scripts/methods_workbench.py`
- LaTeX：`skills/latex-evidence-build/scripts/build_tex.py`

阅读类的 `contract_tools.py` 与写作工作台会从 `case.json` 生成早期结果骨架并终检字段、类型、产物、来源和不确定项。回归测试运行 `python tests/test_scored_reading_v2.py` 和 `python tests/test_scored_writing_v3.py`。

[北化分站赛第一期赛题](https://play.bohrium.com/station/buct/p1)
