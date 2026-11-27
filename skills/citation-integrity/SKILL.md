---
name: citation-integrity
description: "Insert, deduplicate, renumber and synchronize academic citations and bibliographies by stable record ID; emit an editable manuscript, bibliography, claim map and explicit merge decisions."
---

# 参考文献与引用管理

## 一次生成同步稿

读 `/input/case.json`、稿件和真实文献库，先写早期 `result.json`。建立工作清单：

```json
{"body":"A result [2] was confirmed [5]; the mechanism remains bounded [2].","records":[{"id":"A","number":2,"title":"Paper A","authors":["Li"],"year":2024,"doi":"10.1000/a"},{"id":"B","number":5,"title":"Paper B","authors":["Wu"],"year":2023}],"merge_decisions":[],"claims":[{"id":"C1","statement":"A result","locator":"sentence 1","citation_ids":["A"],"support_note":"directly supports the stated result"}]}
```

执行：

```bash
python scripts/citation_workbench.py finalize /input/case.json /app/work/citations.json --input-root /input --output-root /app/output
```

工具用稳定 ID 按首次出现顺序把上例改为 `[1] [2] [1]`，同时输出 `manuscript-cited.md`、`bibliography.md/json`、`citation-map.json`、`dedup-report.json` 和合同完整的 `result.json`。

## 身份、支撑与格式规则

1. 每条正文引用映射到文献库稳定 ID、具体句子、支持范围和定位。主题相关或二手转述不能替代直接支持。
2. DOI 相同或“题名+首作者+年份”相同只产生去重候选。只有 `decision: merge` 且给出候选内 `canonical_id` 和 `basis` 才合并；预印本与出版版不得静默合并。
3. 先处理身份，再由稳定 ID 一次生成编号；禁止手工分批改号。正文、题注和文末列表同步检查未解析、重号、断号、未引用和首次顺序。
4. DOI、作者、年份、卷期页、文章号和文献类型以真实记录为准。缺字段列人工确认，不凭格式模板补造。
5. 按题面导出 BibTeX/RIS/CSL-JSON 或 Word 域时保留可编辑链接；本工具的 Markdown/JSON 是通用保底交付。

更多合同与审计红线见 [references/output-contract.md](references/output-contract.md)。存在未决去重候选、未解析标记或缺少 claim-to-source 定位时保持 `partial`。
