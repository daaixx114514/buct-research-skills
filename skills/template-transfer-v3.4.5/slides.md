# 可编辑演示稿的制作与复核

## 运行接口

工作目录先设置 `export PYTHONPATH="/skills/weekly-skill:$PYTHONPATH"`。Python 3.10+、python-pptx 1.0.x、lxml、Pillow、PyMuPDF；依赖不足时用已有 OOXML、pdftotext、pdftoppm 等工具补足。禁止伪造软件调用。

```sh
S=/skills/weekly-skill
python "$S/deck.py" inspect template.pptx template-map.json
python "$S/deck.py" inspect original.pptx original-map.json
python "$S/source.py" paper.pdf paper-index
python "$S/deck.py" build plan.json /app/output/talk.pptx
python "$S/deck.py" render /app/output/talk.pptx /app/output
```

只运行适用的行，用实际路径和合同文件名。source.py 将每页文本块、框及预览保存到工作目录；可加第 3 个参数指向裁图列表，例如 `[{"name":"panel.png","page":2,"bbox":[50,90,410,330]}]`。页码从 1 开始，坐标为 PyMuPDF 页面点。先目读确认位置，检查旋转、裁切、图例和图题。低文本页、扫描件、公式和多栏阅读顺序需要逐页渲染或 OCR 回查。不要将论文未提供的数据从图形中臆造出来。

## 配方

参考 example_deck.py 或在临时空目录运行 `python /skills/weekly-skill/example_deck.py /app/work/example` 查看生成的 plan.json 与 edit.json。切勿把示例结果交到输出目录。基于实际资料写 plan，保持可审计。在明确允许的情况下，将映射、配方和使用的代码留在交付物内，路径可用相对路径重放。

- base 是相对计划文件的真正 PPTX 或绝对路径。mode=compose 从模板的 master、layout 新建每页，存在示范页时只有明确设置 replace_examples=true 才会清除工作副本中的示例页。模板若有必须保留的实页，改用 edit 或在副本上逐页调整。有版式元素位于示例页而非母版时，必须另行迁移。默认每页需备注。工单明确保留无备注页时可设顶层 `"require_notes":false` 并核实规定页面。mode=edit 逐页映射原稿，页数不变。必要的增删、跨稿迁移或重排需在配方外实现并回读关系。count 是实际要求页数，budget_s 为秒。pages 按放映顺序，每页包含 claim、sources 非空定位列表、seconds 正时长、limitations、notes 和 actions。记录受众、语言、角色、图号、过渡、预计用时，以及备查证据。
- compose 每页必填 master 和 layout，均从 0 开始，以 inspect 输出为准；多母版逐一核对。使用占位符 **idx**，不同于对象 **id** 或顺序。`{"op":"text","idx":0,"text":"主张"}` 按模板继承的样式填标题。替换整框会重置行内格式。若局部修订用 `{"op":"replace","id":5,"before":"原串","after":"新串"}`，要求唯一且不跨 run。跨 run、上下标、字段或超链接应逐 run 安全替换并检查 XML。使用 cell 时指定表对象 id、从 0 开始的 row、col、before 和 text。用 protect_ids 列出受保护的原页对象 ID，检查文本、几何及已提取的数据。保护还需查看字体、链接、动画等脚本未覆盖项。
- 新内容可用 textbox、picture、table 和 chart，每项附 name 与 box（英寸 [左,上,宽,高]，或用 idx 读占位符框）。picture.file 相对计划文件，默认等比完整置入。table.cells 为二维行表。chart.categories 列出有序类别，series 为名称到等长数组的映射，unit 写纵轴单位；chart_update 用 id 指向已有分类图表。新图优先用版式原生 insert_chart/insert_table/insert_picture 方法填充匹配的专用占位符，脚本普通 box 只取几何，不能把独立图形声称为原生占位符。连续自变量用数值轴，替换 categories 和 series 为 `"xy":{"实测":[[0.1,8.9],[1.7,3.2]]},"x_unit":"Time (s)","unit":"Signal (mV)"`，默认 XY_SCATTER，勿把数据间隔画成等距，保留置信区间、误差线和缺失。图片不可替代需要编辑的表或图。保留原始图件比例和可读字号。
- 生成后检查同名 .audit.json，逐页核对真实关系、页面尺寸、字体、页码、页脚、主题、占位符、对象边界、备注和图表源值。master_hash、layout_hash 来自重新打开的 XML，themes_equal 比较主题资源；哈希不同要检查真实差异。outside 包含出界形状候选，注意母版背景出血例外。`python "$S/compare_decks.py" old.pptx new.pptx changes.json` 比较源稿和成品，可追加 JSON 页对应表 `[[1,1],[2,3]]`。重排或迁移后 ID 可能重分配，需按语义和证据匹配，不能仅凭 ID 作结论。
- render 用独立 LibreOffice 配置渲染真实 PPTX 到 PDF 并拆出逐页 PNG。如果没有 LibreOffice，使用平台实际可用的 Office 渲染器，再执行 `python "$S/deck.py" pdfcheck talk.pptx talk.pdf previews`。查看 render-review.json 的文字、替代字、字体和疑似未显示文本。逐页以整页和 100% 检查标题、行尾、上标、图例、坐标轴、裁切、注释、对比度与页码。转曲或换行可能导致文字误报。实际内容和渲染要分别核实。
- 编辑失败时保留上一次可打开版本。优先压缩冗词、重排行距与容器、将次要解释移到备注，再考虑调整字号，不突破模板下限。若没有可用渲染器，保留真实 PPTX 和失败证据并标部分完成，禁止另画一份相似 PDF 冒充导出件。
