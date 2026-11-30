# 证据账本与核验

示例数据自建。输入是 [examples/study.txt](../examples/study.txt)，账本是 [examples/notes-evidence.json](../examples/notes-evidence.json)。从 Skill 目录运行 `python scripts/audit_evidence.py examples/notes-evidence.json --source-root examples`。`ok` 应为 true。删除 `E1` 后会报断链。

~~~json
{
  "evidence":[{"id":"E1","source":"study.txt","locator":"Table 2 row 3, line 3","excerpt":"Table 2 row 3: experimental group, 7.2 min.","text_path":"study.txt"}],
  "items":[{"id":"N1","statement":"实验组为 7.2 min。","status":"supported","evidence_ids":["E1"]}]
}
~~~

- PDF 数字层支持在证据对象上增加 page 整数（以 1 开始），source 使用实际 PDF 文件相对路径。短引应能从该物理页直接提取。优先用 PyMuPDF，没有时使用已安装的 Poppler pdftotext。页内抽取可能串行，跨列短引改为同一证据的两个可定位片段。
- OCR 或视觉判读用 origin: "ocr" 或 origin: "visual"，保留实际页、区域或面板。脚本会留下视觉核查提醒。源页找不到且无原图时在交付中注明限制。
- text_path 可选，适合输入已提供可连续匹配的文字副本。它不替代纸页定位。原始文件和独立补充材料分别标源，不把补充表下载日期当作论文出版年份。
- status 用 supported、inference、conflict、missing、not_reported 区分证据情况。推断或冲突写明理由，冲突给出独立来源。对外还需遵循当前案例指定的状态集合。


纯文本的可机读定位使用 line_start 和可选的 line_end，均为 1 起算、首尾包含。以 source 指向原文，例如 study.txt 的第 3 行给 line_start: 3。同一文件其他行或全文文字副本中的匹配无法代替该原始范围。冲突的不同证据 ID 需要各自对应可分别打开的原位置。引用和证据的语义对应由人工核验。
