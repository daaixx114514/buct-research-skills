# 修订清单、可运行示例和交付检查

## 最小可运行示例

在 Skill 目录运行随附的合成材料。

```bash
python scripts/edit_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

查看 `polished.md`、`revision-log.md` 和 `edit-audit.json`。冠词修订可通过。将 `may` 改成 `will`，再运行时应出现结论强度告警。

## 保留原文件结构的定位方式

适用于 UTF-8 Markdown、TXT 或 TeX 原件。用输入目录内的 `source_document` 和准确的原文定位。行、列均从 1 起算，列按字符计。短语在本行只出现一次时可省略列，同一行重复出现时提供列。多行原文需要显式提供起点列。对于表格，选择单元格内的文字。没有改动的全文由脚本从原件保留。可以另附未改的源片段供作者查询，并将这类片段原样加到 `target`。

下面是接口示意。一行原稿 `The crystals was examined.` 对应：

```json
{
  "source_document": "paper.md",
  "source": [{"id": "S1", "text": "The crystals was examined.", "line": 1}],
  "target": [{"id": "S1", "text": "The crystals were examined.", "edit_type": "grammar",
              "reason": "Match the plural subject."}]
}
```

稿件会从原文应用定位后的修订。定位不一致、多个片段重叠、单行被换成多行或引入表格分隔符时，核对说明后修订。需要保留旧句但仍向作者记录拟改内容时，将该项设为 `status: rejected` 并附理由。跨语言术语写入 `terminology`，同语替换规则放入 `glossary`，其有效项使用 `source` 与 `target`。待确认事项在 `uncertainties` 使用 `source_ids` 和 `query`。

## 交付设置和验收

- `request.json` 记录工作标识与用户要求的字段，可参考示例。最终稿的文件名可以用 `--document-out` 指定相对路径。
- 每项已确认改动含位置、原句、改句、类型和理由。拆分原段时保留原始定位。接受、拒绝与待确认内容分别记录。
- 工具检查数字、单位、公式、引文、图表类型和可识别的组别与值。比较方向、上下文范围与术语意义仍需重读。被自动拒绝的改动可在 `edit-audit.json` 找到证据。
- 可编辑稿与 `revision-log.md` 应同时核对。作者待定问题可通过 `uncertainties` 指向一个或多个原稿位置。
