# 北化分站赛科研 Skills

九个 Skill 对应 Bohrium 北化分站赛第一期的九个赛题。每个目录包含独立入口和可在案例运行中调用的校验或导出脚本。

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

## 使用

选取对应目录，将其安装为 Agent Skill，或在任务里明确让 Agent 读取该目录的 SKILL.md。每题的入口说明提供调用示例、依赖及复核步骤。常规脚本使用 Python 3.9+ 标准库。PDF 几何提取使用 PyMuPDF 或 Poppler。TriG 导出可用 RDFLib 检查序列化。运行输入、工作目录和结果目录由每次调用提供。

脚本负责可以重复检查的结构、引用和一致性判断。语义准确性、证据是否支持论断、原页版面与符号需结合实际材料复核。

[北化分站赛第一期赛题](https://play.bohrium.com/station/buct/p1)
