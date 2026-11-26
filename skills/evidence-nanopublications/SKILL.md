---
name: evidence-nanopublications
description: "Extract atomic research assertions with precise quotations, source provenance and evidence-bound confidence; export machine-readable nanopublications as JSON or TriG."
---

# Nanopublication

## 把可判真的断言绑定到最小证据

1. 明确对象、范围、断言类型和序列化要求。按原文位置建源卡，保存标题、作者、年份、版本、DOI 或源文件。只填确实可核对的元数据。选取直接回答任务的结果、机制或方法事实，保留原文相反结果与限制。原文属于综述转引时记录转引属性和实际可查材料。
2. 每条只承载一个可独立判断的命题。表现为主体、谓词、客体以及条件、方向、对象、比较基线和限定强度。把疗效、检测结果和解释拆开。对“可能”与“表明”“观察到无显著差异”保留原归因和语气。给每条记录最短足以支持断言的逐字摘录。摘录不能反向支持时不建立断言。用论文页、节、段、表行列、图面板或补充编号定位。
3. 在置信说明中写直接度、设计或分析条件，以及来源间的一致性。严格区分来源原报与基于数据的推导。不同条件下的表面差异按条件保留。真正冲突写两组证据以及当前能得出的最窄结论。
4. 输出包含 assertion、provenance 和 publication info 的结构化记录。需要 RDF/TriG 时执行 `python scripts/nanopub.py /app/work/atomic.json /app/output/publications.trig`。输入为 `{records:[{subject,predicate,object,statement,conditions?,evidence:[{excerpt,locator,source:{title,authors?,year?,version?,doi?,iri?}}],confidence:{level,basis}}]}`。脚本以记录内容计算稳定 URN，导出 head 和三个具名图，并在已安装 RDFLib 时调用解析校验。提供可信既有本体 URI 时可填 subject_iri、predicate_iri、object_iri。没有本体映射时保留本地 URI 与标签。记录 ID 只用于本地可重复定位，没有注册成公开可信 URI。
5. 最后核验每条断言的逻辑单一性、谓词方向、量值单位、否定、条件和证据，确保链能从断言回到摘录及原来源。用户需要 JSON-LD 或特定模式时依直接契约输出，并用可用的 RDF 工具复核。

**最小示例（自建）** 原句 “Specimen A gained 2.0 g after immersion for 1 h.” 提取主体 Specimen A、关系 mass gained、客体 2.0 g，conditions 记 1 h，证据指向样例文件第 1 行，置信说明写直接测量描述。把记录交脚本应得到一个 head 和三个具名图。

## 运行入口与交付

比赛模式先读原始 /input/case.json 和对应 task.md。定位材料、任务范围、语言、字段类型及要求的文件。可用 `python scripts/case_gate.py /input/case.json` 查看清单和显式字段。从本 Skill 目录运行脚本，或用 Skill 目录的绝对路径。脚本需要 Python 3.9+，附加依赖在各题注明。普通使用时把下列路径换成调用者的实际路径。

中间文件写入 /app/work。尽早保存一份可用的 /app/output/result.json，然后逐项完善。保留原始 case_id 和 output_contract 的字段名、类型及指定产物路径。附带编辑文件、预览及核验记录。运行前后核对材料是否为同一版本，保留实际文件名与页码、章节、行号、图表或字段定位。

最终运行 `python scripts/case_gate.py /input/case.json --result /app/output/result.json --artifact <相对路径>`，每份必需文件分别传 --artifact。该工具只检查已显式声明的结构与文件，人工复核题面语义、字段类型、完整性与证据。记录实际缺项及其原因，区分原文未报告、材料缺失、证据冲突和运行失败。
