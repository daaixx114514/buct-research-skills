---
name: citation-integrity
description: "Insert, deduplicate, renumber and synchronize academic citations and bibliographies by stable record ID; emit an editable manuscript, bibliography, claim map and explicit merge decisions."
---

# 参考文献与引用管理

## 快速开始

先运行示例确认稳定文献 ID 和首次出现顺序。 见[最小可运行示例](references/output-contract.md#最小可运行示例)。

在赛题环境读稿件、文献库和合同。先保存结果，再按示例结构准备正文、原始书目编号、稳定键、去重决定和逐句出处。编号制由脚本重排，作者年份制按题目要求渲染后独立核对作者、年份与后缀。

```bash
python scripts/citation_workbench.py scaffold /input/case.json
```

执行：

```bash
python scripts/citation_workbench.py finalize /input/case.json /app/work/citations.json --input-root /input --output-root /app/output
```

工具用稳定 ID 一次重排，同时输出 `manuscript-cited.md`、`bibliography.md/json`、`references.bib`、`citation-map.json`、`dedup-report.json` 和 `result.json`。

## 身份、支撑与格式规则

1. 每条正文引用映射到文献库稳定 ID、具体句子、支持范围和定位。主题相关或二手转述不能替代直接支持。
2. DOI 相同或“题名+首作者+年份”相同只产生去重候选。只有 `decision: merge` 且给出候选内 `canonical_id` 和 `basis` 才合并；预印本与出版版不得静默合并。
3. 先处理身份，再由稳定 ID 一次生成编号；禁止手工分批改号。正文、题注和文末列表同步检查未解析、重号、断号、未引用和首次顺序。
4. DOI、作者、年份、卷期页、文章号和文献类型以真实记录为准。缺字段列人工确认，不凭格式模板补造。
5. 按题面导出 BibTeX/RIS/CSL-JSON 或 Word 域时保留可编辑链接；本工具的 Markdown/JSON 是通用保底交付。

更多合同与审计红线见 [references/output-contract.md](references/output-contract.md)。存在未决去重候选、未解析标记或缺少 claim-to-source 定位时保持 `partial`。
