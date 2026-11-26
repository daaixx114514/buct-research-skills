---
name: citation-integrity
description: "Audit and synchronize academic citations and bibliographies using identity candidates, claim-source mapping and first-mention order; preserve an editable manuscript."
---

# 参考文献与引用管理

## 先确定文献身份和引用对象

1. 读取实际稿件与文献库。识别指定样式、正文可改范围、Word 域/BibTeX/Zotero 等管理状态。建立引用标记、边界句子、当前条目键以及源库索引。图表说明和补充材料有引用时也盘点。将题目要求的动作列成清单，保留未确定匹配。
2. 把文献库副本解析为 `[{id,title,authors,year,doi?,...}]`，运行 `python scripts/audit_citations.py candidates /app/work/records.json`。规范化后的相同 DOI 优先作为候选，仍需检查数据污染及标题冲突。元数据近似、预印本与同行评议发表版可能是不同对象，核对原记录和作者意图后再合并。输出旧键、新键、保留版本、证据和冲突值。将作者、日期、页码或文章号按出版物区分，不推测缺失字段。
3. 为需要来源的句子写 claim-to-source 表，记录句子、来源版本、支持范围、原文定位和状态。主题相关、只在综述出现或仅能查到元数据都不能当作直接支持。允许检索时优先出版方、DOI 注册机构或作者发布版本，记录实际访问结果。检索受限时明确已核验字段和待确认候选，不凭相似标题添引。
4. 按指定样式渲染正文和文末列表。数字样式先以稳定键处理，再按第一次引用和样式规则一次性生成编号。对于正文中的 [N]、[N–M]，以只含稿件正文及题注的 UTF-8 文本和 `[{number:1,...}]` 列表执行 `python scripts/audit_citations.py numeric body.txt bib-numbered.json`。检查未解析、未引用、重号和首次顺序。需要保留不用的条目、按字母排序、使用上标时依原要求，适配检查或说明差异。作者年份制检查作者、年份与后缀的一致性。
5. 保存可编辑稿和同步书目（题面需要时包括 BibTeX、RIS 或 CSL-JSON）。Word 工作流保留未涉及的引用域，实际可更新时保留对应链接。检查文档预览、格式、重复条目及修改记录。逐条核查新增或重新分配的引用落在正确句子上。

**最小示例（自建）** 如初稿 [2] 对应 A、[5] 对应 B，第一次出现顺序 A、B、A，先用旧号与稳定键的映射生成 [1]、[2]、[1]，再运行 numeric，报告应为无未解析，顺序 [1,2]。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
