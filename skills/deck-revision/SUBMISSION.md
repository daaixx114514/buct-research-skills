# 学术 PPT 生成与编辑 · 9.1

本版以正式最高分的首版 #156881（77.3333）为基线：`deck.py`、`compare_decks.py`、`source.py`、`example_deck.py`、`slides.md`、`contract.py` 逐字节未改。只加两件事：一条 `finish.py` 把构建、渲染、PDF 核对与结果回填串成一次调用；SKILL.md 要求先写最小 `result.json` 再完善。另有 `requirements.txt`。

## 好任务

课题组经常只想修订某个结论或换一组数据，整页重做却会影响其他图表。该工具按对象定位，既可从材料生成整稿，也可对既有稿作可追踪的改动。复杂宏和动画需原生客户端单独核验。

## 好作品

用 deck.py 先登记原稿，再按编辑清单改写。交付用一条命令 `python finish.py /input /app/output plan.json`：落最小结果 → 构建或编辑 → 渲染 PDF → 回填并核对合同字段。compare_decks.py 区分页序、版式、讲稿、对象与数据变化，source.py 支持回查论文。Python 3.10+，依赖见 requirements.txt（python-pptx、lxml、Pillow、PyMuPDF）。运行 `python example_deck.py demo` 可生成两页合成示例及编辑前后版本。执行 `python deck.py render demo/revised.pptx demo/render` 用 LibreOffice 渲染，其他 Office 渲染器路径见 slides.md。 查看 demo/delta.json 定位变化。

使用时将本目录完整挂载为 /skills/weekly-skill，按 SKILL.md 从原始任务和材料运行。contract.py 用于盘点输入、回读最终结果并生成哈希清单。下述自测从本目录执行，示例均为自建的接口演示，正式运行须使用实际案例。更换数据或版式后，应先更新映射并复跑回归示例，再检查实际输出。

## 好效果

在同一份两页演示中，只对第 2 页标题的一个片段作替换。对象差异计数为 [0,1]，原生图表重读仍为 2 和 4，两版 PowerPoint 导出的 PDF 均为两页。与只检查文件可打开相比，差异表明确定位到了改动页和对象。形状 ID 发生重排时需另按内容与来源匹配。

本地自测衡量的是上述可重现的功能。平台固定案例的质量、效率和相对基础 Agent 的增益，以同条件正式评测为准。
