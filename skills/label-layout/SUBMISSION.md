# 文字修正与中英双语排版 · 2.0

## 好任务

科研图换成长标签时，移动文字可能改变标注指向，自动重绘也容易损坏符号。本工具利用已确认的文字和位置修订图稿，检查文本和几何两类变化。适用于中文、英文及双语版，有歧义的译词保留待确认。

## 好作品

SKILL.md 指导模型和精确文字层协作。svgtools.py 校验旧串、按指定行重排、复读几何和文字，再用浏览器测量边界。Python 3.10+，预览需 Playwright 和 Chromium，可用 `python -m pip install playwright` 与 `python -m playwright install chromium`。执行 `python svgtools.py fixture/labels.json demo`，打开 bilingual.svg、bilingual.png 与 audit.json。位置与字号用 SVG 用户单位，边界框以浏览器 CSS 像素给出。

使用时将本目录完整挂载为 /skills/weekly-skill，按 SKILL.md 从原始任务和材料运行。contract.py 用于盘点输入、回读最终结果并生成哈希清单。下述自测从本目录执行，示例均为自建的接口演示，正式运行须使用实际案例。更换数据或版式后，应先更新映射并复跑回归示例，再检查实际输出。

新增脚本需要 Pillow，运行 python -m pip install pillow。区域检查可直接比较经配准的无损图像。它逐像素检查矩形授权范围外的变化，不能自行理解图形含义，也不能自动判断区域是否划定正确。

## 好效果

运行 python labels.py run fixture/slots.json demo2。长标签在旧版右侧越界，新版按实测宽度排入批准区域。换用 fixture/consistent.json，将单位另起一行，两处统一为 15.3 px。两套预览的保护区变化均为 0 像素。把 510 nm 误写为 510 mm 时文字回读拒绝，移动箭头时检出几何变化及 36 个越界像素。可用 verify 替换 run 复读已有成品。字体度量随环境变化。

自建样例将 Detctor 修为 Detector，并把两处标签排成中英双行。实际 PNG 显示“样本 1 / Sample 1”和“检测器 / Detector”，文字未越界，两标签无交集，原箭头和节点几何检查通过。本地仅运行矢量编辑和浏览器验证，未验证平台生图或复杂光栅背景。字体回退与小字号须检查成品。

本地自测衡量的是上述可重现的功能。平台固定案例的质量、效率和相对基础 Agent 的增益，以同条件正式评测为准。
