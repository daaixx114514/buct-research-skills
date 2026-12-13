# 制作与回读接口

Python 3.10+，使用 python-pptx、PyMuPDF、Pillow、lxml。实测 Python 3.11.9、python-pptx 1.0.2、PyMuPDF 1.25.3。优先采用现有环境，缺少时按运行环境许可安装 `python -m pip install python-pptx PyMuPDF Pillow lxml`。渲染另需可用的 LibreOffice 或 Office。无需在线服务。下列命令在 Skill 目录执行，传入路径均可改为实际绝对路径。输入只读，使用独立输出目录。

## 最短示例

```sh
python -B demo.py demo
python -B story.py verify demo/plan.json demo/output/talk.pptx demo/output
python -B regression.py
```

demo 需为新目录。首条命令从零创建一份合成 PDF、真实母版文件、完整计划和可编辑示例。示例输出为 2 页、50 秒、3 项引文、1 幅图和 1 张原生表格。第 2 页展示 A 与 B 各一次读数，分别为 2 和 4 mV。备注说明重复测量缺失。未提供导出件时会提示尚未验证 PDF。正式任务不需要运行示例。

有 LibreOffice 时继续执行

```sh
python -B deck.py render demo/output/talk.pptx demo/render
python -B story.py verify demo/plan.json demo/output/talk.pptx demo/output demo/render/talk.pdf
```

Windows 桌面安装 PowerPoint 与可选的 pywin32（`python -m pip install pywin32`）后，可用 `python -B deck.py powerpoint demo/output/talk.pptx demo/render` 代替 render。该命令只读打开临时副本，输出 PDF、预览与 powerpoint.json，核查顶层文本框占用。原生表格、组合形状还要看渲染。若无法使用渲染器，先交可编辑稿，明确未完成真实导出。

没有平台合同时，`python -B contract.py scan 材料目录 inputs.json` 只列清单。若有合同，照原文核实字段与附件。长文可用 `python -B source.py paper.pdf index --pages none` 获取全文索引，再用 `--pages 1,3-5` 等实际页序生成重点预览。检查全篇要求、低文本量页、图注及补充材料，不能据已选预览推断全篇。

## 预先写好 plan.json

最容易的做法是阅读 demo.py 中的 example，按真实论文与模板重写计划。先固定来源与预期结果，不能从做完的演示稿反向生成正确性标准。

- template 是原始模板文件。studio.py 处理新建稿。只有确认模板中的原幻灯片都是允许替换的示例，才设 remove_examples 为 true。既有汇报需要局部修改时保留原文件，在副本中逐页编辑。
- papers 以来源 ID 为键，每项有 file、sha256。用 `hashlib.sha256(Path(file).read_bytes()).hexdigest()` 计算。正文、附录可分别建项。输入路径相对 plan.json。
- requirements 写 audience、count、budget_s。count 是计划交付的确切页数，若合同给范围，先在范围内选定。required_refs、roles、sequence 可以分别约束必需证据、内容角色和确切页序。chars_per_second 仅用于粗略预警。avoid_variants 是计划根层级的术语误写列表，不要把允许出现的词填入。
- evidence 中每个证据 ID 由英文字母、数字、连字符、下划线组成。填写 paper、page、kind、quote。页号从 1 开始，quote 用实际 PDF 文本层中同一个块内可唯一匹配的短语，重名时指定 block。若文本层有错误，记录原串并对照可见原页，不能把乱码直接作为科学事实。
- 用于上屏的图另填 label（如 Fig. 2b）、crop（原 PDF 点坐标 [左,上,右,下]）、preserve（面板字母、图例等复查事项）。图号要出现在演示稿可编辑文字中。裁图按照 PDF 页坐标 4 倍渲染，放映时保持比例。来源页旋转、图注跨页或图号在别处时，将图注和相应原页定位分别列出。不能仅凭程序命中原文断言框里就是该子图。
- slides 按顺序写 role、title、claim、seconds、layout、refs、objects、notes。layout 为从 0 开始的 [母版序号,版式序号]，不要用猜测的默认编号。refs 为该页引用的证据 ID 列表。limits 记范围。note_checks 写讲者必须保留的口头提示，screen 写必须上屏的短语或工况。source_label 核对文本出处。合同要求标题重复时可显式设 repeat_title。无标题占位符的版式需设置 title_name 并创建同名标题文本框。
- facts 是由来源到成品的声明。每条用 `["obs","4 mV","4 mV"]` 核对原文和屏幕，或 `["obs","4 mV","4 mV",0,1,1]` 精确定位到第一张原生表格第二行第二列。后三项从 0 开始。检查数字是否无故增改，符号和单位写法的等价性由读者核实。简单差值和比值可用下节的 proof，其他统计推导附计算过程。
- 台上页码、pdf 页序、论文印刷页码要分别记录。页脚可直接添加 type 为 text 的引用框，避开母版已有区域。

## 有数表或容易讲反的图时

先在原页核对行列、分母、方向及图例，再写绑定。使用合成示例可执行 `python -B story.py words demo/synthetic.pdf 1 1`，参数依次为 PDF、从 1 开始的页序和 source-index.json 的块编号。输出为块内从 0 开始的词序、原词和坐标。下例是单页的可选 proof 字段，完整例子见 demo.py。

```json
{
  "data": {"a":["measured",3,"2","mV"],"b":["measured",6,"4","mV"]},
  "derive": {"gain":["diff","b","a",0]},
  "readings": {"higher":["measured","B","下方的 B 条形终点更靠右"]},
  "bind": {"difference":"{higher} exceeds A by {gain} mV","@cell/0/1/0":"{a} mV","@cell/0/1/1":"{b} mV"}
}
```

- data 指向本页证据 ID、完整原文块内的词序、原数字字符串和单位。只支持单词内完整的普通有符号十进制数及紧随的百分号，数字还必须在 quote 内。表头单位和量纲要另查。公式、区间、连写的不确定度或提取混乱时保留原图，直接用 facts 和逐项核对记录。
- derive 按顺序给出操作、左值、右值、小数位。diff 为同单位左减右，pp 为两百分数相减得到百分点，ratio 为左除以右，relative 为相对右值的变化百分数。逐步四舍五入，后续引用的是舍入值。零分母或单位不兼容会报错。把计算输入、算式及显示结果都绑定，勿混淆百分比与百分点。
- readings 记录证据 ID、已经读图确认的简短语义和判断依据。举例，先看原图图例，分别写 red、blue 两个变量的对象与依据。再把讲述的整句写为“红线表示{red}，蓝线表示{blue}。”。遇到比较时先确认指标好坏方向、轴和对照条件，为每组分别写出结论。保留限定词。程序检查这些解释有没有在转写中被改变，原始读图是否正确仍需回到原文核实。
- bind 的键为唯一文本框名称、@title、@notes 或 @cell/表序/行/列，值为完整预期文本，引用字段使用单层花括号。只验证，不会替你填入成品。显示值须一并核实单位，绑定和计算过程可在 evidence-map.json 查看。
- 即使省略 proof，verify 也会按计划复核具名文字、具名表格和备注。意义相同的改写也可能触发，修订应先复查来源并更新计划。格式或正常换行变化一般不影响核查。需要只检查部分字段的自编稿可省略 objects，用单独的绑定和证据要求说明检查范围。

## 画面对象

studio.py 的 box 用点数 [左,上,宽,高]，1 英寸为 72 点。deck.py inspect 输出的是英寸与 EMU。优先使用版式中的 idx；没有合适占位符再按实际模板边界添加对象。不要在所有页面硬套同一组坐标。

```json
[
 {"type":"text","idx":1,"text":"在同一温度下比较"},
 {"type":"figure","id":"obs","box":[35,130,400,250]},
 {"type":"text","name":"source","text":"Fig. 2b · PDF 第 4 页","box":[40,410,360,30],"size":12},
 {"type":"table","box":[470,155,196,95],"rows":[["A","B"],["2 mV","4 mV"]],"size":15}
]
```

对象示意，实际应先看占位符是否占据新增区域。文本和标题可设 font、size、color（六位 RGB）、bold、align、tight，标题设置写入 title_style。表格可设列宽比例 widths、背景 fill 和表头 header。可用 "cells": {"2,1":{"bold":true,"fill":"D6E7FB"}} 高亮特定单元格，行列从零开始。figure 用 align 设 LEFT、CENTER 或 RIGHT，可使等比缩放后的实图边缘与该栏标题对齐。默认居中。figure 取证据 ID 对应的图片；idx 在图和表中只提供可用几何区域。其他图片在 other_images 按对象名列清。复杂矢量图、公式、原生图表、严格的图片占位符或组合对象可用自编适配器。

### 可选的局部工具

- 只取图时用 `python -B story.py prepare plan.json work`。图在 work/assets/figures。自有脚本中用 add_picture 插入原始 PNG，shape.name 设为证据 ID，保持纵横比且勿二次裁切。即使自编排版也可用 verify 回读。不使用 studio.py 时无须填写 objects。
- 原生分类图表可用 deck.py 的 chartdata 和 action 创建，或通过 python-pptx 写入。evidence.py 提供附加的单 PDF 数值检查，可在正文直接给出数值和精确单位时使用。运行 `python -B evidence.py PAPER.pdf TALK.pptx bindings.json proof.json`。bindings 根为 source_sha256 与 pages。每页写 slide、title、anchors、note_anchors。每个 anchor 含 id、page、quote、role，可加 numbers 数组，每项给出 id、原句中数值前缀 prefix 和 unit。differences 以 id、left、right 声明同单位差。text_links 的 shape、quantity、template 将量绑定到原生文字，如 `B exceeds A by {value} {unit}`。charts 含 shape、unit、axis 和 series，每系列列出 name、categories、quantities，按图表实际顺序逐项核对。图表类别或坐标类型超出接口时直接读回嵌入工作簿与缓存交叉验证。
- 起始稿可在副本上用 deck.py 的 target 和 action 定位 idx 或 id。replace 要求 before 在唯一文本 run 中出现，cell 还需从 0 开始的行列。涉及已有动画、媒体、链接、主题或复杂表格时，保留原始包并逐项确认未意外改动。不要把新建稿命令用于原位修订。

## 复查和异常

verify 重新读取原论文、PPTX、模板和可选的真实 PDF。evidence-map.json 包含各页原文块与坐标、图摘要、事实绑定、讲稿、版本、时长及警告。rendered/ 有实际导出逐页 PNG 和文字、字体、图像计数。render_positions 对照 PPT 图框与 PDF 图片边界，偏移超过 3 点、疑似文字压图等提示需看原页，拼合或分块渲染可能触发误报。跨环境重新光栅化如有字节差异，应留存版本并在同一环境复跑，不能忽略不一致。

proof 中的顶层文字和可定位单元格会与导出页同一位置的文本逐项比对，警告标出页号和对象。检查 render_matches 及实际截图。跨行、字体连字、符号替换和图层变化可能误报，组合内部及备注不作 PDF 区域验证。页内出现同值不代表单元格对应正确。另检查行首孤立标点、标题行数及整表底边。

`python -B story.py summary demo/output/evidence-map.json demo/notes.md` 可导出中文证据索引、主张、计算、读图依据和逐页讲稿。该文件沿用报告对应版本，修改演示后先重跑 verify。复跑时保留实际模板、源稿、计划与作者脚本的版本关系，写明可重现的命令和字体替代情况。

若扫描页、文件损坏或原始图片本身不清晰，保存可读证据、原页缩略图和页坐标，目视核实，缺口分项说明。以合同要求优先，不强行伪造能通过脚本的锚点。修订前后用新的结果目录，检查退出状态与当前文件摘要。未渲染的版式检查、无文字层的 PDF 和未验证推论都要明确标出。

checklist.json 示例为 `{"keys":["case_id","summary.title"],"files":["talk.pptx","talk.pdf","evidence-map.json"]}`。改成真实合同全部字段和文件。contract.py 支持显式路径和标准对象型 JSON Schema，混合型或自然语言约束逐条复核。
