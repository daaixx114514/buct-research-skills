# Output contract checklist

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python examples/make_demo.py demo-work/sample.pdf
python scripts/build_result.py examples/case.json demo-work/sample.pdf --input-root demo-work --work-root demo-work --output-root demo-output --tables
```

查看 `result.json` 的 Results 和两栏文本。左栏 A 应在右栏 B 之前。两处读数必须各自保留物理页与证据定位。生成示例需要 PyMuPDF。

## 字段和验收

Preserve every key and type declared by `case.json.output_contract`; never substitute a prose report for `result.json`.

- Common reading-task keys: `case_id`, `case_identifiers`, `sections`, `text_blocks`, `tables`, `figures`, `formulas`, `claims`, `evidence`, `coverage`, `status`, `uncertainties`.
- Every extracted block needs a 1-based physical page, stable ID, PDF-point bounding box, kind and text.
- A table needs page geometry, headers, rows and unresolved cells; a formula or figure candidate needs a visual-review status until checked.
- Keep `result.json` valid after every phase. Record source hashes and `change_records`; do not use machine-absolute paths as evidence locators.
- Run `contract_tools.py verify` last and inspect warnings rather than treating an empty list as success.

## OCR 与混合页

PyMuPDF 可连接已安装的 Tesseract 训练数据。用 `PDF_OCR_LANG` 指定已安装的语言包，用 `TESSDATA_PREFIX` 指向训练数据目录。大图片区域里的数字层文本不足才尝试 OCR。区域外的活字标题、印章、页眉不抵消该条件。文本框带 `text_origin: ocr` 时回看它对应的物理页，尤其核对量值、负号、单位和表列。缺语言包或未能读出内容时，保留已识别的原生部分，渲染并核对该区域，必要时明确标注部分完成。

## 运行依赖与接管

Python 3 与 PyMuPDF 可提取原生块、原图框及可识别的表格。安装到当前环境可用 python -m pip install pymupdf。无 PyMuPDF 时，PATH 上的 Poppler pdftotext 提供文字坐标回退，图像和表格需要渲染复核。扫描识别所需的 Tesseract 语言数据由执行环境提供，默认 eng。只在现有可用语言包中选择 PDF_OCR_LANG。

PDF 点坐标按解析账本记录。块、片段表格和证据使用同套几何。页包含旋转元数据时，核验者按当前解析器导出的坐标系把原页渲染图转换至相同方向。页边材料保存在工作账本，用题目实际范围决定最终交付。

语言不可用或部分图框未识别时，主结果保留有效原生块，将需要人复核的扫描框按实际页和 bbox_pt 写入 uncertainties。引用该框前先放大核对；无法转录的格、字或式可保留带定位的待核记录。
