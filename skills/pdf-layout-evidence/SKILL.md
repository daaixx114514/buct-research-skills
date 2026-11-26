---
name: pdf-layout-evidence
description: "Parse research PDFs into page-anchored blocks, preserving column order, heading hierarchy, captions, tables and symbols. Use for evidence-based document extraction, including fallback for sparse text layers."
---

# 文献文档解析

## 把文字顺序、结构和来源一起交付

1. 按实际任务确定页区间和对象，先盘点所有请求项。可见页码与 PDF 物理页码不同就同时提供。执行 `python scripts/extract_layout.py INPUT.pdf /app/work/blocks.json --tables`。优先使用 PyMuPDF 1.23+。没有时使用系统 Poppler 的 `pdftotext` 坐标模式。记下后端及诊断信息。不要复述全文代替用户明确要求的抽取项。
2. 读取 JSON 的页面、坐标和块 ID。图表题注、公式候选和重复页边元素已有标识，候选仍须检查。对第一页、所有跨栏过渡、异常页及每个被要求的表格/公式渲染原页核查。双栏按同一横跨区段先左后右。跨栏标题、宽表或图不应插进半段正文。去掉重复页眉页脚进入正文的副本，同时在页面结构中保留其位置。对于跨页句，拼接层保留组成块 ID 和页码。仅有原页证据才消除换行连字符。
3. 表格从原页读表题、多级表头、合并单元格范围、内容、单位和脚注。延续表按相同表头及行列证据拼接，保留片段来源。区分空格、破折号、原作者标的 N/A 和不可辨认。扫描件先用工具渲染约 250–300 dpi，再按检测区域用 Tesseract 等可用工具做 OCR，重点回看负号、小数点、化学上下标和希腊字母。记下从图像确认的单元格，否则标为 unresolved。公式保留体内符号与编号，版面足以复核时附 LaTeX 表达；有疑义附物理页和区域。
4. 按任务输出正文、章节结构、图表清单、表格数据和公式等。标题、作者、单位、摘要、章节、参考文献、脚注要能回到原页。保留逐段原文层和结构层。建议结构为 source、pages、sections、tables、figures、equations、diagnostics，以实际合同为准。为问答或特定提取提供直接答案和块级证据。逐项用原图抽查排序、数字、单位、字符和资产可打开性。

**最小示例（自建）** 一个双栏 PDF，题头跨栏，左栏 L1、L2，右栏 R1、R2。运行上述命令后检查产出的块 ID 是否按照题头、L1、L2、R1、R2 排列。引用可以写 `p0001-b004` 并附该块 bbox_pt，坐标为 PDF 点、左上为原点。图片型表格的空表结果会触发渲染核查。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
