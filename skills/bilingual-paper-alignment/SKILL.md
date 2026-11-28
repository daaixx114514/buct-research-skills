---
name: bilingual-paper-alignment
description: "Translate scientific papers into contract-complete aligned segments with terminology control and audits of numbers, units, formulas, citations and references."
---

# 文献翻译

先读原始 case.json、task.md 和材料，确定译入语言、范围、指定术语和交付文件。读完整材料后从标题开始交付双语译稿，每一单元用原文、译文和可回查位置配对。先保存首批译文到实际合同规定的 result.json / 编辑文件，按节续写。任务自定义字段与语言优先于示例。整篇、节选与修订既有译文共用下列入口。

**复杂 PDF**　先看页图识别栏、跨栏标题、表头、脚注、公式编号。可用以下命令从 PDF（PyMuPDF）、UTF-8 Markdown/文本或已核过的段落 JSON 生成有定位的底稿。PDF 自动分行与表格行只是候选，按语义合并同段换行，保留原页与组成框；两个栏位分别读到底再切栏。短标题、续页表和混合扫描页可能需要按页图调序。没有可用文本层时渲染并逐页读图，或以经核验的 OCR 建立同格式 JSON。材料里引到但缺失的附件写入 unresolved。

```sh
python scripts/translation_workbench.py prepare /input/article.pdf /app/work/paired.json
```

在 paired.json 的 target 项填译文。每个术语在 glossary 记录 source 和 target，多义词按语境区分。逐段交付时可同步运行 finalize；已有合约外字段或用户指定的稿件格式应单独保留。译出修饰对象、比较方向、否定作用域、显著性、单位、脚注和原始引用。表格始终连同行列标签读数，正文回指表格时保持术语一致。只在原稿存在歧义时标明对应位置。

```sh
python scripts/translation_workbench.py finalize /input/case.json /app/work/paired.json --input-root /input --output-root /app/output
```

核对两个方向：按原页清点标题、正文、表格行、图注、公式和脚注有没有进译稿，再从每条译段回查原文和行列，移除重复并校正顺序。审计脚本检查数字、单位、术语和段序；解释合法版式替换并留证，实际意义仍须译者判断。完整句段未译或原件缺失时用案例的状态值和具体定位说明。自定义合同在成品上运行 scripts/contract_tools.py verify。文本工作台和最小可运行示例见 [接口说明](references/output-contract.md#最小可运行示例)。
