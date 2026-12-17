# 来源和改动

- 内容提取脚本 slide_text.py 改编自 [Anthropic skills](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/pptx/scripts/slide_text.py)，版本 c82f95bc9d46711013adb11f692bcd915f559ce0，按 Apache License 2.0 分发，完整条款见 LICENSE-Anthropic.txt。2026 年 12 月 17 日新增对象编号、轴标题、XY 和气泡图按索引读数。保留上游署名和修改说明。
- 本项目沿用作者的 [deck-revision 首版](https://github.com/daaixx114514/buct-research-skills/tree/buct-p2-20261212/skills/deck-revision) 及论文汇报工具的来源定位和文件检查。新增来源解析、局部编辑、工作簿核销、复核接口、教学工单及验证。
- 设计参考 [Academic PPTX](https://github.com/Gabberflast/academic-pptx-skill) 的论证顺序，[Thesis Defense PPTX](https://github.com/zouchenzhen/thesis-defense-pptx-skill) 的模板保留与旧文检查，[PPT Master](https://github.com/hugohe3/ppt-master) 的图形组织思路和 [JetBrains Slides](https://github.com/JetBrains/skills/tree/main/slides) 的渲染检查思路。未复制这四个项目的代码、提示词、字体或模板。
- 上游许可对应上述改编文件。第三方依赖按其自身许可证安装。

3.1 增加独立实现的误差线引用核对、平行读数计算、PDF 字形损坏标记、来源区域复核、版式摘要和讲述时长估算。上游许可与改动范围沿用本页所列信息。
