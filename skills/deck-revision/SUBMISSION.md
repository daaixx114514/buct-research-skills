# 学术 PPT 生成与编辑 · 2.0

## 好任务

课题组经常只想修订某个结论或换一组数据，整页重做却会影响其他图表。该工具按对象定位，既可从材料生成整稿，也可对既有稿作可追踪的改动。复杂宏和动画需原生客户端单独核验。

## 好作品

用 deck.py 先登记原稿，再按编辑清单改写。compare_decks.py 区分页序、版式、讲稿、对象与数据变化，source.py 支持回查论文。Python 3.10+，依赖可用 `python -m pip install python-pptx lxml Pillow PyMuPDF` 安装。运行 `python example_deck.py demo` 可生成两页合成示例及编辑前后版本。执行 `python deck.py render demo/revised.pptx demo/render` 用 LibreOffice 渲染，其他 Office 渲染器路径见 slides.md。 查看 demo/delta.json 定位变化。

使用时将本目录完整挂载为 /skills/weekly-skill，按 SKILL.md 从原始任务和材料运行。contract.py 用于盘点输入、回读最终结果并生成哈希清单。下述自测从本目录执行，示例均为自建的接口演示，正式运行须使用实际案例。更换数据或版式后，应先更新映射并复跑回归示例，再检查实际输出。

在 example_deck.py 的 demo 目录上运行 python example_scope.py demo，生成带两个格式片段的标题。随后执行 python scope.py run demo/split.pptx demo/focused.pptx demo/scope.json demo/scoped.json。将 run 换为 verify 可对照原件和清单逐部件检查。该模式只适合限定范围的普通文本修改，不适合有意重存的文件或需要修改图表与备注的任务。

## 好效果

旧 replace 操作拒绝跨片段的 exceeds，新版按给定切分改为 is higher than，前段粗体、后段常规字体保留。检查 50 个包部件，仅第 2 页 XML 变化。分别在其他页、备注、主题、图表、内嵌工作簿引入额外字节，五次均被拦截。 用本机 PowerPoint 打开新版合成稿并导出 PDF，两页均可回读，没有检测到缺失文本或边框高度溢出。只验证了当前环境的渲染。

在同一份两页演示中，只对第 2 页标题的一个片段作替换。对象差异计数为 [0,1]，原生图表重读仍为 2 和 4，两版 PowerPoint 导出的 PDF 均为两页。与只检查文件可打开相比，差异表明确定位到了改动页和对象。形状 ID 发生重排时需另按内容与来源匹配。

本地自测衡量的是上述可重现的功能。平台固定案例的质量、效率和相对基础 Agent 的增益，以同条件正式评测为准。
