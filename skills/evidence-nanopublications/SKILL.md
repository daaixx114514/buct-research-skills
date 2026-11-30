---
name: evidence-nanopublications
description: Extract independently verifiable scientific claims from supplied papers, tables, figures or research reports. Attach conditions, source metadata, precise evidence and confidence, then export auditable nanopublications in TriG and companion data formats.
---

# 科研断言与 Nanopublication

## 触发条件

当用户需要一组可独立验证的研究陈述、可回查的证据账本或可解析的 Nanopublication 时使用。先确认所需材料、研究范围、断言粒度及输出格式。用户只要综述或解释时，把断言账本作为需要时的辅助。

## 关键决策

1. **先确定覆盖范围。** 清点待抽取的结果段、表格数据行、图面板及相关方法。按研究对象、终点和条件列出应覆盖的项目，单列材料缺失、不可判读和确实未报告的项目。对于统计表，同时读行名、列名、时间、单位、样本量或脚注，再判断每个值属于哪个比较。
2. **按真值独立性拆分。** 若一个结果成立时另一个可以独立为假，就拆成两条；用于判定同一命题的剂量、时间、材料形态、对照、方法或置信区间仍附在该条。两段原文报告同一对象、同一谓词、相同终点和可比条件时合并证据。数值相同、工况不同或观察时段不同的记录分别保留。
3. **保留证据等级。** 记录观测值、对照比较、相关性与作者提出的解释，并保持作者的用语强度。相关关系使用相应谓词，机制推测标记为推论，并用单独记录说明。未检出差异属于有检测范围的结论，保留检验信息。未给出样本量、复测数、效应大小或来源附件时，在 `uncertainties` 中写清缺失和影响；这些项目从科研断言和四图计数中排除。条件不能对齐的不同结论各自记录，能对齐且方向冲突时附上至少两个独立出处。
4. **把最小充分证据连回原件。** 用短引覆盖主语、测量量及结论。表头、时间或单位在另一处时，附第二段证据以解释条件。原件位置优先使用物理页与图面板、JATS 段 ID、确切行列或文字行号。短引在多个位置重复出现时逐一核对，选与断言相同条件的那处。没有来源标题、作者、年份或标识等数据时，只填已核对的项目并说明缺失。
5. **先定语义，再序列化。** 选择[受控谓词](references/schema-and-vocabulary.md)，明确主体、客体和有向关系。需要领域谓词时写可验证的 IRI。相同量有数值及单位表示时保留其结构；对比较客体附对照与指标。导出前核对每条记录只有一个核心命题。 [复杂证据和粒度示例](references/evidence-decisions.md)

## 交付

按用户要求交付可机器读取的 TriG、记录 JSON 或 JSON-LD，含主张、主体、关系、客体、条件、短引、确切来源、置信度与稳定标识。TriG 的 head 连接 assertion、provenance 和 pubinfo；对应的 JSON 记录使用同一个出版物 IRI。附校验结果和因缺失或冲突暂缓的记录。未要求外部发布时提供本地可读文件。

将提取记录保存为 `atomic.json`，按[字段说明及可运行示例](references/schema-and-vocabulary.md)填写。自定义字段、附件名称和输出路径由用户的工作配置给出。下面的示例从 Skill 目录运行，路径可以替换。

```bash
python scripts/nanopub_workbench.py finalize request.json atomic.json --input-root originals --output-root export
```

## 验收

1. 回到原材料，用所有应抽取的可区别项目作分母，逐条核对有效性及覆盖率。判断短引是否真的支持完整命题，回看具体段或表头、单元格和脚注。
2. 检查断言、条件、方向与证据强度相互一致。用相同来源在不同条件下的相似措辞作反查，避免错选工况或把解释当实测。
3. 解析最终的 TriG，按每个出版物的 IRI 检查四图可读取且内容齐全，与记录 JSON、JSON-LD 中的标识及数量对齐。区分通过、拒绝和待核的项。若已在原文发现「未给出复测数」等报告缺口，核对结构化的不确定项中确实列出了它，四图只包含可支持的科研主张。
4. 页面只能视觉查看或来源缺失时，如实说明哪些位置已人工核对、哪些无法重查，并保留已经验证的独立断言。
