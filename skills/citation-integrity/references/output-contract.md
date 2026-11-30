
# 引用工作台接口与最小示例

## 最小可运行示例

示例使用自建稿件和文献数据。两个已知旧号分别从 8、4 改为 1、2，题注里的 97 移入同位置的待核标记。这里的 DOI 仅用于演示规范化。

```bash
python scripts/citation_workbench.py finalize examples/case.json examples/worklist.json --input-root examples --output-root demo-output
```

示意输出见 `manuscript-cited.md` 的第二处引用 `[2] ⟦待核原引用号 97⟧`。结果为 `partial`，`citation-map.json` 保留旧号、原标记、偏移与待核候选。书目只列已有证据且实际引用的 1、2。

## 选择工具

| 任务输入 | 方法 |
| --- | --- |
| 顺序编码 Markdown 或文本 | 构造一份工作清单，核对稿件中各组数字确为引文，然后重排。数字工作台适用方括号里的正整数、逗号及连字符范围。 |
| 作者—年份、指定 CSL、原生 citation key | 先核对真实来源，再保留原稿标记与库键。已有 Pandoc 时可按题面指定 CSL 运行 `pandoc --citeproc`，打开成品核对正文、脚注和书目。 |
| Word 域、格式转换或其他文献库 | 服从实际合同。格式可更新时，在副本保留可编辑文献标记或域；检查实际要求的交换格式和预览。工具缺失时保留可编辑结果与明确遗漏。 |

工作清单使用 `body` 或 `body_path`、`records[]`、`merge_decisions[]`、`claims[]`。记录至少有稳定 `id`、旧 `number`、核实的题名、作者和年份。归并决定写 `ids`、`decision`、`basis`，确认归并时加 `canonical_id`。每条论断映射写 `id, statement, locator, citation_ids, support_note`，将具体证据位置信息写入 `support_note`。未知号的 `needs_review` 事件保留在原句旁；已确认事件包含旧号、记录 ID、规范 ID 和新号。用 `result.json` 保留 `case_id`、实际 `output_contract`、成稿和来源、修改轨迹及待核点。

设计参考借鉴相互分离的身份检验、重复候选识别和最终 CSL 渲染。版本判定须看原始记录，题名相似度仅产生候选。 [academic-citation-manager](https://github.com/wentorai/research-plugins/blob/bf44b3cd617fa94c8a1b254c5d1987142ca3d631/skills/writing/citation/academic-citation-manager/SKILL.md)


归并台账若遇 DOI、题名、首作者或年份冲突，需要在 merge 决定提供 identity_evidence，指向独立核实的出版记录或原始来源。证据未到时使用 pending 或 keep_separate。工作台重排和末端审计共享 Markdown 语法保护范围。

Markdown 工作台把原稿明确链接的 ./ 本地文件按原相对路径逐字节随附。仅在实际输入根目录内读源，拒绝越界和覆盖既有文件。直接制作可编辑结果时，同样保留原始依赖并在交付目录核对链接。
