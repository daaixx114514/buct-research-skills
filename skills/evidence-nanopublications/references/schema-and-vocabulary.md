# Nanopublication 字段与复核

## 最小可运行示例

从 Skill 目录运行以下命令。示例材料上一句同时报告质量变化与尺寸检测结果，账本中拆成两条可独立核验的断言。

```bash
python scripts/nanopub_workbench.py finalize examples/case.json examples/atomic.json --input-root examples --output-root demo-output
```

应导出 2 条记录和 2 条证据，TriG 中每条记录有 4 个具名图。打开 `demo-output/result.json` 查看两个不同的谓词和共同的试验条件。若本机有 RDFLib，可用 `python scripts/nanopub.py examples/atomic.json demo-output/check.trig` 独立解析 TriG。

## 记录字段

| 字段 | 填写依据 |
| --- | --- |
| `subject`、`predicate`、`object`、`statement` | 一个可以单独判真的完整科学陈述。需要时为主体、谓词或客体填可核对的 IRI。省略 `id` 时脚本生成本地 ID。|
| `conditions` | 原文报告的时间、样品、对照、温度、测试范围或统计限定。用对象表示。|
| `atomicity` | `decision` 填 `atomic` 或 `split_from_source`，`basis` 写这一条为何可以单独核验。|
| `evidence[]` | 保存短引 `excerpt`、定位 `locator`、支持性质 `support` 和 `source`。支持性质可为 `direct`、`indirect` 或 `conflicting`。|
| `source` | 填来源标题和可核对的作者、年份、版本、DOI、IRI、文件相对路径。缺少的元数据留待补充。|
| `confidence` | `level` 填 `direct`、`supported`、`inference` 或 `conflict`，`basis` 写证据和结论的实际关系。|

内置谓词为 `has_value`、`increases`、`decreases`、`associated_with`、`correlated_with`、`causes`、`inhibits`、`activates`、`measured_by`、`observed_in`、`compared_with`、`has_property`、`uses_method`、`has_outcome`、`not_different_from`、`supports`。领域专用谓词用真实的 `predicate_iri` 和人可读的名称。

## 容易读错的地方

| 原文情形 | 记录方式 |
| --- | --- |
| 浸泡后质量增加，尺寸未检出差异 | 拆成两条。尺寸记录保留检测和统计限定。|
| 高温下 A 高于 B，常温下未报告两组对比 | 记录高温组差异。若题目要求常温，注明未报告。|
| 作者认为观察到的相关性可能来自某个机制 | 单列相关性和作者提出的解释，给解释保留“可能”。|
| 两篇论文对同一方向给出不同结果 | 先对齐材料、条件、对照和测量终点。对齐后若仍冲突，保留两个独立的位置及各自的结果。|
| 图中数值只能从刻度估读 | 标明估读、图面板和坐标轴，保留原图能支持的精度及异常点。|

本地文本短引在输入根目录内验证。源文件是 PDF 或图片时，`source.path` 仍指向原件，定位写具体页或图表单元。若用过文本提取，`text_path` 可指向输入根目录内的 UTF-8 文本。只有原件可查时，以实际核对的页或图表为准，报告会标记该引文未经文本自动验证。

`qa-report.json` 记录脚本检查发现的问题。字段齐全、短引可定位以后，再判断每段引文是否支持主语、关系、数值和限定条件。合并同一命题的不同证据时，保留各来源位置。

## 设计参考

- [Agent Skills 规范](https://agentskills.io/specification)
- [Anthropic 的 PDF Skill](https://github.com/anthropics/skills/blob/main/skills/pdf/SKILL.md)
- [K-Dense 的 Scientific Critical Thinking](https://github.com/K-Dense-AI/scientific-agent-skills/blob/main/skills/scientific-critical-thinking/SKILL.md)
- [Superpowers 的 Verification Before Completion](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md)
