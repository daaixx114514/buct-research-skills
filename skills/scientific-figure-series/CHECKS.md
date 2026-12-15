# 按需核验

在工作目录运行，以下令 `S=/skills/weekly-skill`，`E="$S/example"`。只选本例适用的检查。没有特定工具时，直接用同一可用原生渲染器及实际字体分别导出源稿和成品，记录工具和设置。

## 谱线及其他受保护的图层

对照新源稿的可见内容建立独立清单。逐个记录曲线与峰标、轴与单位、刻度、图例和数据插图的包围框，包含抗锯齿边缘。空缺项回到原图补查。另画锁定区域和明确授权的编辑区。三份清单不可从改后图的差异反推。左上角为原点，右下界不含。整体坐标一致时可用示例中的 [必保项目](example/required.json)、[锁定范围](example/locks.json)、[必改区域](example/edits.json) 表达。

```sh
python "$S/raster_guard.py" source-A.png A.png "$E/locks.json" --locked --required "$E/required.json" --edits "$E/edits.json"
```

- `--locked` 只比锁定框内像素。加 `--required` 会先检查锁定框并集能否覆盖逐项圈出的全部内容。必保项目之间可重叠，锁定框之间不能重叠。脚本无法识别清单本身漏列的标签。
- 只有在所有编辑都位于明确允许的互斥矩形、各框都必须变化、内部保留不变边距且不与锁定框相交时，才加 `--edits`。它同时检查漏改、触边和框外任意变化。其他情形独立核查授权蒙版和实际变化。只核授权编辑时运行 `python "$S/raster_guard.py" source.png candidate.png edits.json`。
- `--restore recovered.png` 仅可用于上一种单独的授权编辑检查。仅在确认整框均获准、内部结果正确且允许丢弃文本元数据时使用，生成新副本，核对接缝。禁止用位图修补掩盖 SVG 错误，应修正源图再导出。
- Pillow 读取同模式、同分辨率的普通 8 位 RGB/RGBA PNG。只读比较可接受两图完全相同的 gAMA、cHRM、sRGB、iCCP、bKGD 或 sBIT 数据块。它比较原始通道，不做色彩转换。这些数据块存在时禁用恢复写出。色彩信息有差别、非矩形蒙版或元数据保留要求用原生工具复核。导出配置不同先统一工作副本的渲染条件，不为通过检查破坏原稿。
- 文件换目录后检查相对链接实际引用的素材、样式、字体和图层依赖，在独立交付目录重渲。移动定义时同步更新引用，避免重复 ID、覆盖规则、标记消失。核对曲线路径、父级变换、视口、mask 和 clipPath。

## 可选的直线装配

仅单母件节点、单行标签、单向直线边且无原稿复杂图层时考虑 `series.py`。它生成工作文件，按案例转换为成品。严格模式需 Inkscape 测量图形，带文字还需 Fontconfig 与指定字体，PNG 检查需 Pillow。缺失时优先按原图可编辑层装配，用可用的 SVG 渲染器复查。已有合法成品勿因可选依赖缺失而删除。

```sh
python -B "$S/series.py" plan.json --out stage --png
```

追加传 `--baseline old-plan.json`，替换再传 `--replace ID`。同导出模式可加 `--baseline-output old-stage` 逐字节复核。严格模式重渲染后检查，若依赖变化导致旧图不同，保留原非目标图，单独核验目标图。仅在明确批准新增母件时用 `--allow-new-master ID`。`--draft` 用于排错。

## 交付

按图 ID 从最终 SVG 导出对应 PNG。用同一工具、整页尺寸、字体与设置独立重渲，逐像素比较。只重导错配的目标图。另从契约逐项核对字段、类型、实际文件、来源、尺寸、可编辑性及未改文件的哈希。

```sh
python "$S/check_result.py" /input/case.json /app/output --inventory reviewed.json
```

从契约独立列出结果 JSON Pointer 到交付相对路径的映射，如 `{"/panels/0/svg":"A.svg","/panels/0/png":"A.png","/style":"style.json"}`。若含来源引用加 `--input-inventory sources.json`，单列输入根目录下的相对路径。同版 Inkscape 整页导出可加 `--render-pairs pairs.json`，如 `[{"svg":"/panels/0/svg","png":"/panels/0/png","width":600,"height":300}]`。尺寸和字段以本例为准。工作清单留在输出目录外。

校验器仅支持显式声明的部分 JSON Schema 草案，需要 jsonschema。退出 1 表示发现错误，2 表示范围或工具不足。文字契约、其他方言及其他渲染器逐项用原生方式复核，不根据工具提示改动正确契约。
