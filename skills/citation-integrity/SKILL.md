---
name: citation-integrity
description: "Insert, deduplicate, renumber and synchronize academic citations and bibliographies by stable record ID; emit an editable manuscript, bibliography, claim map and explicit merge decisions."
---

# 参考文献与引用管理

## 快速开始

先从稿件的句末、表格单元、图注和附录收集有引文的原句。把每个来源的原始编号和稳定 ID 连到“哪一版文献的哪一段支持这句话”。草稿中的计划和期刊中的实测值分别归属各自版本。同步编号前记录来源判断，完成后抽查同一记录在不同段落里是否出现同一个新编号。

仅清理编号时用 `body_path` 指向完整原稿，或逐字复制到 `body`。需要插入或纠正引用时只改变目标句的标记，在 `claims[].support_note` 中记录来源内的定位、最短直接引文和支持范围。无法识别的旧号保留在原来句中交给脚本处理，让未知号与同一括号中能确认的引用分别显现。

在 `merge_decisions` 内为每项判断填 `ids`、`decision`、`basis`；合并项还要明确 `canonical_id`。例如 `{"ids":["journal","mirror"],"decision":"merge","canonical_id":"journal","basis":"same normalized DOI and journal record"}`。镜像合并后，审查该出版物与其他版本的一次区分可应用到整组镜像。缺少判断的配对保留待核。原始字典值和源编号可见于输入清单，输出编号以稳定身份为准。首次使用可核对[最小示例](references/output-contract.md#最小可运行示例)。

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
