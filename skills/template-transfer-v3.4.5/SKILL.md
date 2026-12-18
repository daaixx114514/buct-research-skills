---
name: weekly-skill
description: 学术汇报套用真实 PowerPoint 模板，按原生母版、版式、占位符迁移旧稿或论文，生成可编辑图表、表格、逐页证据和讲稿。支持从正式模板新建、固定实页填充、原稿修订、PDF 导出及批量版式复核。
---

# 学术 PPT 模板适配 3.4.5

读 input/task.md、case.json 及真实附件。以下为平台路径，按实际目录和本机 Python 替换。输入只读。**用 start 直接盘点，然后先交一版再打磨。** 此入口提取了模板样式、占位符及旧文、编号原表、PDF 全文和图注附近图片。请先使用命令和计划接口。除非命令报错且接口说明仍无法解决，不读取实现源码，不另写模板查看器，不重复遍历 Office XML。无需先读补充文档或教学示例。若要查一种参数，才打开文末相应部分。

~~~sh
S=/skills/weekly-skill
python -B "$S/adapt.py" start /input /app/work/index
python -B "$S/adapt.py" run /input /app/work/plan.json /app/output
python -B "$S/adapt.py" verify /input /app/output/plan.json /app/output
~~~

1. 用 start 的编号读原文和数据，查看必要原图，区分原稿和目标模板。index 中 skeleton 是不完整的计划草稿，可直接另写。CSV 按 utf-8-sig 读。默认先按未舍入数值比较，任务指定舍入、分母、排除或并列规则时严格照办。区分每组试验次数与独立样本数，未交代独立性时写“独立性未知”，不要猜每组只测一次。按顺序应用授权更正，保留旧页对应关系。日期或姓名缺失时用待填标记或有依据的团队名，区分汇报日期和实验日期，勿编造来源。
2. 由短脚本或直接写 plan.json。争取前 12 步开始制作。核心字段见下例。脚本与计划同目录时，顶层 build_script 填 Python 文件名，交付时自动附带。无脚本删掉该键。把原始输入目录直接传给 run，避免依赖工作区模板副本导致成品无法重放。收束页限制结论的适用范围。区分分辨能力、检测阈值和灵敏度，避免把相关性写成因果，或把不显著写成等效。各页使用真实标题占位符，主张、证据和限制按讲述顺序安排，备注写口播及过渡，程序附时间与来源。

~~~json
{"template":"theme.pptx","mode":"compose","title_pt":30,"body_pt":20,"build_script":"prepare.py",
 "changes":["原稿第2页改用双栏"],"uncertainty":"各测一次，无法判断显著性。","result":{"additional_field":"按合同补充"},
 "pages":[{"title":"乙的电压高 2 mV","layout":3,"seconds":30,"source":"signal.csv 第2–3行","notes":"请先看左图的两次读数。差异能否复现，仍需独立重复。",
 "items":[{"categories":["甲","乙"],"series":{"电压":[2,4]},"unit":"电压 (mV)","min":0,"labels":true},"两个样品各测一次。"]}]}
~~~

- 真实空版式用 compose，layout 取名称或零基编号。模板含实页时用 fill 逐页原位填，标题与正文直接写对应占位符。明确可去掉示范页时可 compose 配 replace_examples:true。顶部素材、固定标志和预留区不要覆盖。单一段落旧文字可按页面 replace:[{"id":4,"before":"旧文","text":"新文"}]，保持不变的旧对象列入 keep_ids。
- items 从左到右分配。已覆盖原槽的内容不要重复添加。文本也可用 {"text":"口径与限制","pt":18,"after_pt":8,"bullets":false}。表格用 {"cells":[["样品","电压 (mV)"],["甲","2"]],"pt":16,"widths":[1,2]}。只有标题时给页面或顶层 frame:[左,上,宽,高]，单位英寸。一个 OBJECT 内有两项时自动分栏，split 控制左侧占比，stack:true 可改上下。也可每项给 idx 或 box，二选一。标题尽量单行，短文注意空间分布，页脚与主张避免重复，讲稿解释观察和证据边界。
- 需要原图时看 start 输出的页文本和图片。用 {"file":"paper.pdf","page":2,"image":0}（页从 1、图从 0）或 {"file":"plot.png"}。正文引图页和图注所在页分开核实。若涉及升降，请在图片项内加 reading，例如 {"panel":"图2B","axis":"电位","unit":"mV","comparison":"加样后相对加样前","direction":"down","phrase":"电位下降","basis":"图2B负刻度向下"}。phrase 必须同时出现在同页正文和备注。坐标读数、物理量和绝对值可能反向，图像不清时只写可核实的现象，不能估点或猜方向。
- source 写文件与章节、行号或物理页。可用 refs:[{"file":"paper.pdf","page":3},{"file":"table.csv","lines":[2,6]}] 核对位置。顶层 result 写原合同特有字段，默认已有 case_id、deck、pdf、status、pages（page、claim、seconds、source、layout、check）、changes 和 uncertainty。顶层 status 可改成功状态名，fields 限定字段。优先满足原始任务的命名、类型和约束。
3. run 产出可编辑演示、同稿真实 PDF（stem 默认 talk）、previews、来源表 evidence.json、audit.json、plan.json、复跑说明及 result.json。看每页真实渲染和原题，查裁切、图表、页眉、单元格、备注和字体。无方向判断的图片可省 reading。公式和单位不清楚时指出证据边界，检查图中图例与数据零线。发现问题修计划再跑，最后 verify 一次。渲染失败保留 partial，实际导出后用 attach 回读。仅在有依据时声称完成。

若原始模板有缺失节点或索引冲突，先保留原件与报警记录，确认 Office 能否打开。仅在允许时修复副本，逐项记录差异。

参数详见 [计划字段](PLAN.md)。证据绑定、方向校验和完整调用示例见 [READING.md](READING.md)。局部修订和多格式编辑见 [LINKS.md](LINKS.md) 与 [slides.md](slides.md)。