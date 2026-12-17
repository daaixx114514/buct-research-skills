# 局部修订与来源绑定

## 最短用法

安装目录记为 S。页码和段落从 1 开始，图表系列、点号与表格行列从 0 开始。id 是对象 ID，不是数组下标或模板 idx。

```sh
python -B "$S/slide_text.py" source.pptx
python -B "$S/deck.py" inspect source.pptx inventory.json
python -B "$S/revise.py" run source.pptx revised.pptx edits.json log.json
python -B "$S/revise.py" verify source.pptx revised.pptx edits.json verification.json
```

合成示例的输入表 reading.csv 有 sample,signal,unit 三列。A 行为 2 mV，B 行由 4 修订为 5 mV。在 inventory.json 读 sha256、slide_id、图表对象 ID、系列和缓存。下例替换为真实值。每一处联动都由同一事实或计算结果取值。

```json
{
  "sha256":"原稿文件的完整SHA256",
  "facts":{
    "A":{"file":"reading.csv","where":{"sample":"A"},"column":"signal","unit_column":"unit","unit":"mV"},
    "B":{"file":"reading.csv","where":{"sample":"B"},"column":"signal","unit_column":"unit","unit":"mV"},
    "d":{"calc":["diff","B","A",0]}
  },
  "edits":[
    {"page":2,"id":4,"op":"point","series":0,"point":1,"category":"B","series_name":"Reading","before":4,"after":"{{B}}","reason":"更正样品 B 的读数"},
    {"page":2,"id":2,"before":"2 mV","after":"{{d}} mV","reason":"同步差值"},
    {"page":2,"notes":true,"before":"差值为 2 mV","after":"差值为 {{d}} mV","reason":"同步讲解"}
  ]
}
```

- 只改字可省略 facts。before 为同一个段落中唯一的原串，after 为字符串。跨样式时用 `"runs":["改后第一段","第二段"]` 精确分配到涉及的 run，连接必须等于 after。重复时加 paragraph 或换更长锚点。表格加 `"cell":[行,列]`。原备注用 notes，不设 id。可加 slide_id 防止页序混淆。新备注、新段落、字段、换行或多处同义改写需另行处理。
- point 的 field 默认 val，散点和气泡图可为 xVal、yVal、bubbleSize。分类轴尽量加 category，系列名称引用可加 series_name。原值、图缓存和工作簿三方相符后才更新。只支持直接一维引用和单一绑定的普通 XLSX 数值单元格。外链、共享工作簿、公式、同一格供多个系列取值等情况改用完整适配，复查格式、误差线、单元格引用及依赖关系。
- run 必须使用新文件名。verify 以同一原稿、实际规则和来源重新生成所有应有部件，逐一核对解压字节，允许 ZIP 元信息差异。仅对本工具直接产物适用，回存 Office 后须重新检查差异。查看 log 的 changed、events 和 review_old_mentions。源数据变化时保留原快照，另起新一轮。

## 来源和复算

facts 也可放入 deck.py 的计划顶层。来源路径相对 JSON 文件解析。`{{B}}` 引用值，`{{B:unit}}` 引用单位。CSV、TSV 需唯一键，可给 delimiter、encoding、sha256 和字符串 expect。PDF 可用 `{"file":"paper.pdf","page":3,"quote":"准确原文片段","value":"12.8","unit":"mg"}`，文本文件省略 page。仅核对原文片段唯一出现和指定值，不推断单位、正负方向或图意。扫描件先做人工定位。

calc 按定义顺序使用先前值，格式为 [运算,左值,右值,保留小数位]。diff 为左减右，pp 为两百分数相减得到百分点，relative 为相对右值的百分变化，ratio 为左除右。数值与单位分列，要求同量纲同单位。用十进制四舍五入，链式计算引用上一步 unrounded。percent 为左除右后乘 100，单位 %。用 {{d:raw}} 写入未按显示位数舍入的计算值，{{d}} 用于显示。二进制工作簿只容许同一量级的非零数字存在最后一个浮点位的表示误差，文字、单位、组名仍须精确相符。

### 平行测量和自定义误差线

下例仅用于说明配置。先按来源核实这是独立重复或配对差，勿合并不同观察单位。可指定 "stat":"mean" 或 "sample_sd"，后者按 n−1 计算。列是同一行的多个独立数值。单位来自表头或字典。类别、时点须联合唯一。跳过空值、异常点和重算权重需要按工单自行实现。

```json
{"spread":{"file":"observations.csv","where":{"sample":"S","time":"5"},"columns":["r1","r2","r3"],"stat":"sample_sd","unit":"mV","places":2}}
```

下例是修改已有误差线的一个动作。x 校验散点图实际横坐标。已共享单元格的两侧只需一个动作，必须指定 linked_sides。两侧独立时分列两个动作并省略该开关。通道为 xPlus、xMinus、yPlus 或 yMinus，可在 review.py 的 chart 检查中原样使用。均值与误差条分别绑定并逐点核对。未提供自定义误差范围时，请勿由软件默认误差条猜测原始 SD。

```json
{"page":2,"id":7,"op":"point","series":0,"point":1,"field":"yPlus","x":5,"linked_sides":true,"before":"0.4","after":"{{spread:raw}}"}
```

要求更换判定颜色时，文字替换动作可附 `"rgb":["原六位RGB","新六位RGB"]`。仅限整个有明确实色的单个文字 run。遇到继承色、主题色、多个 run 需要额外适配。

### PDF 字符缺失

若 source-index.json 标记 inspect_numeric_glyphs，渲染原页确认符号和单位。按 source.py 的裁图方法记录所用区域并在本地核对。facts 的条目可用 file、page、box、crop_sha256、review、value、unit。box 对应裁图的 bbox，crop_sha256 取自 source-index.json，review 记下实际目读依据。人工读数只校验区域哈希，阅读含义需人工复核。渲染器变动时重新确认，禁止把损坏的负号当分隔符。

## 从交付物反向核对

```sh
python -B "$S/review.py" revised.pptx audit --pdf revised.pdf --proof proof.json
```

任何方法做的 PPTX 都可运行。省略 --proof 可先检查结构、缓存和实际导出。proof 顶层放 facts 与 pages，按放映顺序每页一个对象，可加总时长 budget_s，每页对象示意如下。

```json
{"claim":"B 比 A 高 {{d}} mV","refs":["A","B","d"],"seconds":40,
 "checks":[{"in":"shape","id":2,"has":"高 {{d}} mV"},
           {"in":"chart","id":4,"series":0,"point":1,"field":"val","equals":"{{B}}"},
           {"in":"chart","id":4,"series":0,"point":1,"field":"cat","equals":"B"},
           {"in":"notes","has":"差值为 {{d}} mV"},
           {"in":"pdf","has":"高 {{d}} mV"}]}
```

in 可选 page（正文和表格）、shape（可加 cell）、notes、pdf、chart、axis。axis 按图表 id 和 equals 精确检查一个轴标题，轴方向另看渲染。文字用 equals、has 或 absent，图表用 equals，指定轴和点。修改了组别、单位、区间或统计量时把它们单独列出。不要从待验成品反抄期望值。未绑定位置、截图、引文语义、图形误读、字体替代和图例遮挡仍需人工审阅。完整的教学输入由 demo.py 现场生成。
