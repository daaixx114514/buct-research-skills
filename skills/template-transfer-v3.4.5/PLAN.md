## 计划结构

以下仅是接口示例。每页都有 title、source、seconds、notes，讲稿只写口播，时间和来源自动附上。claim 默认标题。标题用短句说明当前问题或结果，图上解释最重要的一处比较，条件和限制放在需要它的页，备注补观察过程和过渡。正文每栏以三条为宜，避免标签式长段。成对比较让同一单位与数据同框。数字图优先配一条结论和必要限制，细节给讲稿。文本项可用 valign:"middle" 让短文在内容区垂直居中。每页写准确的文件名与定位，例如 sample.csv 第2–5行。程序解析明确的页码与行号，按对应范围记录摘要。关键页优先加 refs 严格核实页码、行号或原文引句。正文引用某图与图注所在页要分开写。scan 列出了图注与附近的图片编号。未提供某图的原图时应明确只引用正文证据。

```json
{"template":"theme.pptx","mode":"compose","body_pt":21,"title_pt":30,
 "changes":["原第2页两组测量迁入双栏"],"uncertainty":"各测一次，不能判断显著性。",
 "pages":[{"layout":3,"title":"乙样的电压高 2 mV","seconds":25,"source":"sample.csv 第2至3行","refs":[{"file":"sample.csv","lines":[2,3]}],"notes":"两个样品在相同条件下测量。差异能否复现，还要看独立重复的结果。",
 "items":[{"categories":["甲","乙"],"series":{"电压":[2,4]},"unit":"电压 (mV)","min":0,"format":"0.0"},"甲样为 2 mV，乙样为 4 mV。"]}],
 "result":{"extra_key":"替换为合同要求的其他字段"}}
```

- **模板**。仅有版式时用 compose，layout 用原名或零基编号，多母版给 master。只有允许清理示范页才加 replace_examples:true。若模板仅有一张空示范页、要求多页时，先核实空页无须保留，再用该设置按版式新建。已有模板实页按原序、原页数用 fill，可省 layout。固定文字对象列入页内 keep_ids，旧框单一文本段可用 replace:[{"id":4,"before":"旧文","text":"新文"}]。多格式、局部图表更正或需保留动画时参见 [精修](LINKS.md) 和 [底层接口](slides.md)。
- **版式**。items 依次填从左到右的兼容占位符，可用 idx 锁定。文本项可直接用字符串，或 {"text":"两段之间用换行","pt":20,"after_pt":8,"bullets":false}。占位符 idx 与对象 id 不同。未启用的日期/页脚/页码占位符不代表实际页脚内容，不要凭空加标识或日期。一个 OBJECT 占位符装两项内容时直接给两个 items，不写 box，程序自动保留左项的原槽编号，右项作为配套对象，占满原框。页内 split:0.62 为首项宽度比例，stack:true 改为上下分栏。缺正文槽时用顶层或页内 frame:[左,上,宽,高] 指定安全区（英寸），一项铺满，两项分栏。需要自定位置时每项用 box，不能同时给 idx。缺标题才给 title_box。reserved 列保留框。禁止遮住原有内容或整体截图。需要逐页可见来源行时用顶层 footer:{"box":[0.5,6.85,9,0.35],"pt":11}，按真实底部空间调整。timing 可自定本页时间行，和 seconds 保持一致。
- **原生对象**。二维表 {"cells":[["组别","信号 (mV)"],["甲","2"]],"widths":[1,2],"pt":16}，列宽比例可省。分类图见上例，min、max 和 labels 控制轴界与标签。连续横轴改用 {"xy":{"实测":[[0,1],[5,3]]},"x_unit":"时间 (s)","unit":"电压 (mV)"}。原图用 {"file":"article.pdf","page":3,"image":0} 或 {"file":"figure.png"}。矢量面板用 clip:[左,上,右,下] 代替 image，单位 PDF pt。
- **读图方向**。先核实子图、坐标名、单位、正负刻度、基线和比较条件。带符号读数、绝对值和吸附量等物理量可能反向。对应图片项加 reading，最短示意为 {"panel":"图2B","axis":"电位","unit":"mV","comparison":"加样后相对加样前","direction":"down","phrase":"电位下降","basis":"图2B纵轴读数"}。reading 必须嵌在 file 所在项里，phrase 要逐字出现在同页可见正文与口播中。require_visible 只能检查可检索文本，图片内部的字需要看原图。原图不清楚就仅写能核实的现象，勿猜方向、精确读数或相关机制。[证据与测试](READING.md) 介绍原表绑定、断言和验证局限。
- **交付**。run 写同名 PPTX/PDF（stem 默认 talk）、PNG、plan.json、replay.txt、audit.json、evidence.json 和 result.json。默认 case_id、status、deck、pdf、pages（page、claim、source、seconds、layout、check）、changes、uncertainty。顶层 result 补合同特殊字段（含嵌套），默认字段勿重复抄录，fields 数组可限制键，顶层 status 可选完成值。原合同优先，逐一核对类型、路径和语义。修订用新目录或原计划重跑，勿单独另存某一产物。输入改变时重算计划和判断。缺工具时保留可核实部分，实际导出后用 attach 代替 run 回读。区分资料缺失、证据不足和执行错误。
