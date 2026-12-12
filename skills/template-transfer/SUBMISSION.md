# 学术 PPT 模板与格式适配 · 1.0

## 好任务

学术报告换模板时，封面相似不能证明整册继承了目标母版。工具读取真实模板关系，把原内容映射到可编辑槽位，再对照成品逐页核查。适用于实际提供的 PPTX 以及可获取的原始材料。

## 好作品

deck.py 核对 master 和 layout XML 摘要，compare_decks.py 检查内容及版式偏差，source.py 负责原文证据。Python 3.10+，依赖可用 `python -m pip install python-pptx lxml Pillow PyMuPDF` 安装。运行 `python example_deck.py demo` 可生成两页合成示例及编辑前后版本。执行 `python deck.py render demo/revised.pptx demo/render` 用 LibreOffice 渲染，其他 Office 渲染器路径见 slides.md。 以 demo/template.pptx 为模板、demo/plan.json 为映射，打开 demo/talk.audit.json 检查每页继承记录。

使用时将本目录完整挂载为 /skills/weekly-skill，按 SKILL.md 从原始任务和材料运行。contract.py 用于盘点输入、回读最终结果并生成哈希清单。下述自测从本目录执行，示例均为自建的接口演示，正式运行须使用实际案例。更换数据或版式后，应先更新映射并复跑回归示例，再检查实际输出。

## 好效果

自建模板采用 12×6.75 英寸画布和两个命名版式。重新打开成品后，两页的母版及版式摘要均与目标一致。PowerPoint 导出后两页实测均为 864×486 pt，修改标题后仍保留原图表。哈希检查能识别实际布局关系，无法单独证明字号、阅读顺序或演讲质量，需结合逐页渲染与原文。

本地自测衡量的是上述可重现的功能。平台固定案例的质量、效率和相对基础 Agent 的增益，以同条件正式评测为准。
