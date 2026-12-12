# 论文转学术 PPT · 1.0

## 好任务

从论文到组会汇报，最常见的失真是结论离开了对照、单位和适用条件。用原文页内定位、讲稿和可编辑图文共同约束汇报，适用于给定论文、模板和演讲任务，不能凭摘要重构未见原图。

## 好作品

source.py 提取实际页面与坐标，deck.py 将证据计划绑定到版式和备注，compare_decks.py 复核迭代差异。Python 3.10+，依赖可用 `python -m pip install python-pptx lxml Pillow PyMuPDF` 安装。运行 `python example_deck.py demo` 可生成两页合成示例及编辑前后版本。执行 `python deck.py render demo/revised.pptx demo/render` 用 LibreOffice 渲染，其他 Office 渲染器路径见 slides.md。 可用 `python source.py demo/render/revised.pdf demo/index` 复查页定位接口。

使用时将本目录完整挂载为 /skills/weekly-skill，按 SKILL.md 从原始任务和材料运行。contract.py 用于盘点输入、回读最终结果并生成哈希清单。下述自测从本目录执行，示例均为自建的接口演示，正式运行须使用实际案例。更换数据或版式后，应先更新映射并复跑回归示例，再检查实际输出。

## 好效果

本地用 PowerPoint 导出合成两页稿，并用 PyMuPDF 逐页拆图、提取文本和第 2 页局部裁图。两页备注保留，图表重读的 A、B 值为 2、4 mV，差为 2 mV。PDF 页面数与源稿一致，未检出缺失标题。样例验证了提取、组稿和真实渲染接口，复杂论文的论证取舍和扫描件识别仍需逐条核对。

本地自测衡量的是上述可重现的功能。平台固定案例的质量、效率和相对基础 Agent 的增益，以同条件正式评测为准。
