# 局部适配与系列校样

## 让模型只做需要变化的部分

先确定图像工具能接收的参考图、局部编辑参数、透明背景和遮罩语义。把实际附件按用途逐个传入，替换下列方括号。原稿决定内容与位置，指定素材决定身份，样式图只决定画法。

> 图 1 是待处理的原稿局部。图 2 是必须沿用的 [对象、状态、版本]。图 3 提供 [轮廓特征、线重、平面或立体、光照方向、色值]。只编辑 [掩膜内的位置与边界]，保留 [结构特征、开口方向、接口位置、部件数量与相对大小]。输出 [数量] 个 [朝向] 的 [对象]，只允许 [明确变化]。保留 [禁止改动的特征]。不要添加文字、数值、引线、箭头、背景纹理或其他对象。输出 [尺寸与背景]，在 [四边] 留出 [尺寸] 供对齐。

无局部编辑能力时把最后两句改成请求单个无字独立部件，并给出目标框长宽比。回到源坐标只取获准部分。遇到多画、镜像、状态混淆或端点偏移，先缩小目标并明确那一项；无法修正时保留确认过的原件并报告缺项。候选不得替换要求逐像素沿用的素材。

记录候选文件、实际工具与输入、采用区域和筛选依据。若有两个不同状态，用相同的轮廓基准和视觉参数，分别保留内部结构。已确认母件可直接复用，后续面板不重复抽样。

## 从参考图得到可用的样式

1. 以最终展示宽度为基准。记录每类角色的填充、轮廓、线帽、端点、字体、字重、字号和留白。取色用平坦区域的中位数，排除抗锯齿边缘。保护类别色、图例和强度编码。图间画布像素不同，按最终显示比例换算字号和笔宽。
2. 未规定字级时可用正文为 1，标题 1.2–1.4，注释 0.85–1，下标 0.7–0.8 作首轮校样。优先测最长一行和最小负号。先调整授权边距或可编辑换行，再统一调整同级字号。禁止横向压扁单个标签。以真实字形检查中文、希腊字母和电荷，回退字体须获准。
3. 以图标可见轮廓核对占比、线重和光学中心，避免靠透明留白对齐。检查实心结点、空心端子、双向与单向箭头的差别。在缩略图和原尺寸各看一次。固定尺寸同母件可量化比较裁片，其余以实际展示尺度判断。

<a id="svg"></a>
## SVG 样式复用示例

[样式](example/style.json)存放按角色分配的字形、颜色、线条和完整矢量母件。[A 的实例表](example/A.map.json)和 [B 的实例表](example/B.map.json)把源稿元素 ID 映射到阶段与角色，含独立预期数。样例为自制虚拟谱图，不作为案例输入。运行环境为 Python 3.9+ 标准库。使用新的工作目录。

```sh
S=/skills/weekly-skill
E="$S/example"
mkdir -p /app/work/trial
cd /app/work/trial
python -B "$S/svg_roles.py" "$E/style.json" "$E/A.map.json" "$E/A.svg" A.svg > A.trace.json
python -B "$S/svg_roles.py" "$E/style.json" "$E/B.map.json" "$E/B.svg" B.svg > B.trace.json
```

第二条命令不读 A 图。新稿只需按实际源稿建立新的实例表。检查退出状态后再使用输出记录，其中 SHA-256 对应按键排序的紧凑 UTF-8 JSON 定义，源文件字节另行验证。真实任务需把来源、版本和允许变换对应到实际获准素材，按约定提供相对路径或完整内嵌定义。配置或结果格式由案例决定。

工具按根 SVG 的 ID 核对面板，仅改映射到的叶元素属性和明确指定的嵌套 SVG 图标槽。槽的 viewBox 与母件一致，只含可整体替换的匿名 path，保持槽位置和比例。原有文字内容、线端和曲线沿用源稿。跨目录需先解决外链。带 CSS、use、复杂文本、继承效果、图标内部依赖、可见性或剪裁问题的图稿在原生工具内处理，保留全部依赖。目标 SVG 重新序列化后应检查真实渲染。若还需独立 marker，先做样式，后按 [SERIES_KIT.md](SERIES_KIT.md)应用箭头。

## 把样例渲染到对照图

以下命令接在上面的两次装配之后，在同一个新工作目录运行。仅用于自带的 600 × 300 静态样例。需要 Pillow 9.1+，按本机能力任选 Inkscape 或已安装的 Playwright 与 Chrome。先核对实际字体。处理真实任务时按案例使用目标尺寸和导出工具，含透明背景的图应选择支持透明导出的渲染器。

```sh
set -e
render_panel() {
  if command -v inkscape >/dev/null 2>&1; then
    inkscape "$1" --export-area-page --export-width=600 --export-height=300 --export-filename="$2"
  else
    uri=$(python -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve().as_uri())' "$1")
    python -m playwright screenshot --channel chrome --viewport-size 600,300 --wait-for-selector "svg#$3" "$uri" "$2"
  fi
}
for p in A B; do
  render_panel "$E/$p.svg" "source-$p.png" "$p"
  render_panel "$p.svg" "$p.png" "$p"
  python "$S/raster_guard.py" "source-$p.png" "$p.png" "$E/locks.json" --locked --required "$E/required.json" --edits "$E/edits.json"
done
cp "$E/sheet.json" sheet.json
python "$S/visual_sheet.py" sheet.json review.png --compare > comparison.json
```

打开 review.png 同时检查两图与放大裁片。此处两张图的比色皿位置不同，对齐后外观应相同。峰标仍应分别是 552 nm 和 626 nm。
