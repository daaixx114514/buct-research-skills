---
name: pdf-layout-evidence
description: "Parse research PDFs into contract-complete, page-anchored text, sections, tables, figures and formulas. Use for robust document extraction and sparse-text/OCR triage."
---

# 文献文档解析

## 快速开始

需要熟悉接口时参阅[最小可运行示例](references/output-contract.md#最小可运行示例)。

先读 `/input/case.json`、`task.md` 和 `environment/resources.yaml`（若有），以题面实际 `output_contract` 为唯一交付合同。执行：

```bash
python scripts/build_result.py /input/case.json /input/PAPER.pdf --input-root /input --work-root /app/work --output-root /app/output --tables
```

命令会立即写一份保留全部合同字段的 `/app/output/result.json`，随后生成页面块账本、结构化结果和验证报告。文件名不确定时先运行 `python scripts/contract_tools.py inspect /input/case.json --input-root /input`，按材料清单选择，不猜文件。

## 提取与核验

1. 优先 PyMuPDF，缺失时使用 Poppler 坐标模式。块保持 1-based 物理页、稳定 ID、PDF 点坐标和种类。可见页码不同则作为附加字段，不替换物理页。
2. 双栏按横跨区段切分：跨栏标题或宽图表结束前一段左右栏，再开始下一段。去除正文中的重复页眉页脚副本，但保留边缘候选以便审计。跨页拼接必须保留组成块 ID。
3. 对第一页、栏切换、稀疏文本页、每个表格/公式候选渲染原页。扫描页约 250–300 dpi OCR；负号、小数点、上下标、希腊字母和单位逐项回看。图像主导且文字很少时脚本尝试用本机 PyMuPDF/Tesseract OCR；可用 PDF_OCR_LANG 选择已安装语言包，TESSDATA_PREFIX 指定训练数据目录。结果中的 text_origin 区分 OCR 与混合文本。有稀疏页未能识读时渲染原页读图，保留物理页和框。脚本发出的 `sparse text layer` 不是空页结论，而是 OCR/图像检查触发器。
4. 表格保留表题、多级表头、合并范围、行列、单位、脚注、片段来源和不可辨认状态。相邻页仅在续表标识、表号和表头一致时自动合并；fragments 保留每页原表行、重复表头与坐标，rows 提供连续逻辑行。无明确续表号时对照版面后再合并。图与公式在视觉确认前保持 candidate/review 状态，不从版面猜数值。
5. 回答类声明放入 `claims`，链接最小可验证块或表格单元。引用短原文并带页/块/框；不要用文件绝对路径作证据。

字段与终检规则见 [references/output-contract.md](references/output-contract.md)。修改结果后必须再运行：

```bash
python scripts/contract_tools.py verify /input/case.json /app/output/result.json --input-root /input --output-root /app/output --report /app/output/contract-validation.json
```

只有必需产物存在、合同字段非空类型正确、页面与证据可回查时才标 complete；否则标 partial，并在 `uncertainties` 写具体缺口。
