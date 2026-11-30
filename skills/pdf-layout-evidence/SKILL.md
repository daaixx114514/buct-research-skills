---
name: pdf-layout-evidence
description: "Recover page-anchored text, reading order, tables, headings, formulas, and scanned regions from research PDFs. Use for paper extraction, PDF-to-structured-data conversion, and evidence-grounded questions that depend on original page layout."
---

# 文献文档解析

## 触发条件

科研 PDF 需要提取文本、恢复多栏顺序、解析表格或回答可回查的问题时使用。先打开真实 PDF，确认所需页、待检索证据、输出文件、字段和原样保留的内容。记录版次和 1 起算的物理页。印刷页码与 PDF 页序有偏移时，分别记录。

## 关键决策

1. **先按区域判断文本来源。** 比较原生字符、图像覆盖和原页。数字层能提取正文时保留字面量。有活字页眉或图注的页面仍可能包含扫描文字。只核对存在文本迹象或任务相关的图像区域，识别结果标 OCR 或视觉转录。查不到语言、符号或数值时标具体位置及原因。
2. **先重建读序，再识别文档结构。** 分开通栏标题、表格、页眉页脚和列内正文。每个通栏边界前后独立确定列顺序。核对原页文字块的首尾，避免把某列段尾接到另一列、把脚注接入句中，或把跨页断句改成完整的新句。将编号、字号、缩进及相邻段落共同作为层级证据。
3. **按物理单元转录表格。** 先保存每页行列、框、表头、合并单元和脚注，位于表头的单位只下传给其覆盖的列。见表号、明确续标记、匹配表头和相邻页时才合并。连续片段均保留自己的页和框。表内的空单元、破折号和缺测符号依原样区分。
4. **按结构保全图和公式。** 分开图框、图注、子面板与题注外的描述。公式保留原文符号、字形、编号和上标下标。若图题或公式无法与区域确认，交付候选和待核位置。只在任务需要且证据可见时给出图表数字或答案。
5. 打开[版面与证据规则](references/layout-decisions.md)选择具体复核，打开[输出与工具接口](references/output-contract.md)运行示例、核实文件和坐标。

## 交付

从 Skill 目录运行，参数用任务指定路径。命令构建可复核账本和可编辑结构，可先在工作目录试跑。

~~~sh
python scripts/build_result.py case.json paper.pdf --input-root inputs --work-root work --output-root outputs --tables
~~~

按实际合同交付结构化结果与明确要求的附件。保留原输入标识、状态、来源、变更和不确定项。给每个关键段落、图表、公式或答案绑定最小证据，至少记录源文件与物理页，并提供稳定块 ID、PDF 点坐标或表格行列。用 contract_tools.py 的 inspect 命令检查未知字段或所需附件。

## 验收

用原页点开代表性段落，以及每处影响结论的数值、符号和表格归属。抽查跨栏边界、续表重表头、末页引用、混合 OCR 区域。实际内容与来源标记逐个匹配。有效框位于对应页内，跨页证据逐页锚定。不确定项写出未读区域和可继续核验的位置。

~~~sh
python scripts/contract_tools.py verify case.json outputs/result.json --input-root inputs --output-root outputs --report work/contract-validation.json
~~~

校验结构和附件后回看原页，按实际完成度设置状态。脚本生成的初稿可作为证据账本，仍需补齐任务要求的问答或文件。
