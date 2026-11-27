# 方法章节交付与复核

从 Skill 目录执行合成示例。示例展示如何把默认配置和实际生效的日志分开。

```bash
python scripts/methods_workbench.py finalize examples/case.json examples/input.json --input-root examples --output-root demo-output
```

核对 `methods.md` 采用 R2 的 4 线程和数据集 1.2，`parameter-table.tsv` 同时保留默认 8 与实际 4。若在 R2 中出现两个不同的 `effective` 值，`methods-audit.json` 应给出对应 ID。

工作草稿包含 `sections[]`、`items[]` 和 `evidence[]`。每节填 `title`、`text`、`item_ids`。参数条目记录 `scope`、`run`、`parameter`、`value`、`unit`、`value_role` 和 `evidence_ids`。角色使用 `default`、`planned`、`override` 或 `effective`。无法确定采用值时保留各来源，在 `uncertainties` 写明原因与复现影响。

检查训练、验证、测试和对照是否各自对齐数据版本、划分、指标与预算。统计复核包括独立样本数、技术重复、误差类型和排除规则。源码和日志条目有冲突时先通过实验编号、提交版本和实际命令对齐，再决定采用哪个值。
