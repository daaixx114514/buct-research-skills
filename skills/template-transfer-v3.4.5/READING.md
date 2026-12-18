# 读图与口播核对

只有原文或原图支持的结论才能写进备注。先读图注识别实验和子图，核实横、纵轴及单位，封闭图框的顶部不一定是最大值。尤其注意零点在顶部、负刻度、反向坐标、取绝对值、归一化和双轴。先写图上观测，再解释材料行为。图中无法精读的数值留空，禁止把趋势改写为精确读数。

以下为虚构接口示例。将 reading 放到相应图片项里。页内正文与 notes 都要包含 phrase，单位和比较对象应明确，reject 放经原文确认会冲突的表述。values 仅在确有精确来源时给出，按比较顺序填两数，程序核对算术方向。没有可靠数值就删掉 values。

```json
{"file":"panel.png","reading":{"panel":"Fig. 3b","axis":"Potential change","unit":"mV","comparison":"加样后相对加样前","direction":"down","phrase":"电位变化量下降","basis":"图 3b 纵轴与表 1 的同一组测量","values":[-1,-4],"reject":["电位变化量上升"]}}
```

方向可为 up、down、flat、mixed、uncertain。混合曲线应分系列解释。没有看到原图、只知图注说重复性好的情形，可写“相同测试条件下多次出现相似响应”，把正负号和强度列为未确认。程序记录所引用图像的摘要。若图页出现常见的方向性描述但缺少 reading，生成部分结果，提示回看原图。本规则基于文字触发和作者给出的证据，可能漏检同义词或误报同页其他对象，不能自行判断曲线。多图需分别核实。

## 操作与依赖

从 Skill 目录执行，使用 Python 3.10+、python-pptx 1.0.x、lxml、Pillow、PyMuPDF 1.24+。按环境需要安装 `python -m pip install "python-pptx>=1.0,<1.1" lxml Pillow "PyMuPDF>=1.24"`。若另写脚本读 XLSX，可用 openpyxl。默认导出需有 libreoffice 或 soffice 和符合模板要求的中英文字体。Windows 可使用已授权的 PowerPoint 导出脚本，以 DECK_RENDER 指定该 Python 文件，脚本须自行读取实际目标、在同目录写同名 PDF。没有渲染器时，在外部导出后运行 attach。首次运行及每次修订使用新输出目录便于核对。案例原始路径优先于示例。

```sh
python -B demo.py sandbox
python -B adapt.py scan sandbox/input
python -B adapt.py run sandbox/input sandbox/recipe.json sandbox/output
python -B adapt.py verify sandbox/input sandbox/output/plan.json sandbox/output
```

第一步不需办公软件，会生成两页合成示例及工作簿回读记录。第二步可见真实占位符。第三步导出后，示例输出包括 talk.pptx、talk.pdf、result.json、audit.json、previews/ 和带来源摘要的 plan.json。A、B 读数为 2 和 4 mV。若更新 signal.csv，用原始 recipe.json 重新计算，并检查所有解释性文字。此演示不对应平台测试答案。


## 绑定原始材料与页内主张

- 页内 refs 数组每项使用 {"file":"paper.pdf","page":2,"quote":"原文短句"} 或 {"file":"table.csv","lines":[2,7]}。PPTX 与 PDF 按 1 起始页码，文本按原文件物理行。quote 可省略。程序核对实际文件、范围和选填的原文，记录文件及内容摘要。仅 source 字符串不能证明引文支持结论。
- 表中每组一行的分类图，可直接把下列对象放入 items。无需再填 categories 和 series，选填 where 是等值过滤，order 须覆盖全部入选类别且不重复。程序拒绝重复行、选错列和手填数字与表内不符，evidence.json 记录类别与实际行号。需要派生统计量时先用计算脚本或 facts，并保存数据依据。
- 正文、口播与主张可用页内 assertions 绑定事实。比如 {"in":"slide","has":"{{A}} mV"}，in 可取 slide、notes、claim。图像 reading 可选 points 两个事实对象，如 [{"file":"raw.csv","where":{"phase":"before"},"column":"signal","unit":"mV"},{"file":"raw.csv","where":{"phase":"after"},"column":"signal","unit":"mV"}]。从两行原记录复算方向。图像无原始读数时不得估填。

```json
{"binding":{"file":"signal.csv","category":"sample","columns":{"Signal":"value"},"order":["A","B"]},"unit":"Signal (mV)","min":0,"labels":true}
```

## 版面与复核

可先用 check 代替 run 在临时目录回读对象和来源。顶层或单页 policy 的 min_text_pt、min_table_pt、min_chart_pt、min_title_pt 设导出字号下限，fonts 指可接受的字体片段，forbid 和 require_visible 指禁用旧文、页面必须出现的内容。只填实际约束。文本项 bullets:false 取消项目符号，after_pt 指段后磅数，spacing 指行距倍率。表格逐格按 PDF 区域回读，原模板固定文字逐项记录。PDF 汉字断行、字体子集或合并单元格可能要求人工复核。按页查看审核结果，判断曝光、遮挡、标题与图例、标识和备注，讲述速度采用近似字符量。若要附带原计算脚本，计划顶层 build_script 填相对于计划所在目录的脚本名，打包仅复制源码和哈希，不执行代码，重放计划本身不依赖脚本。


## 新增检查

- start 生成仅供当前案例使用的模板索引、未填的计划框架、PDF 分页文本和图注邻近位图预览。原 PDF 的物理页与期刊印刷页要分开记录。图注定位依赖可抽取文字和空间邻近，拼图、整页位图和矢量图需要复核。直接引用完整原图优先填 file、page、image。图号可放在 figure 或 reading.panel，程序在发现与邻近图注冲突时指出页码。截图内部的文本不可用 require_visible 代替检查。
- 带负值的簇状柱图保留颜色，分类标签放在下方，并对导出 PDF 的数值标签做相交检查。标签太挤时先扩大图框、减少非必要重复信息、改用合理的小数位或取消可选的 labels，保留真实坐标范围。原表与内嵌工作簿不改精度。不要用彩色遮挡修补重叠。
- claims.py 识别部分明确断言，比如把较低检出限直接等同于更高灵敏度。出现警告时优先检查原文和标定条件并改正。仅在有证据支持这个具体断言或属于误报时，给出该页 refs 和 reviewed_claims，键是提示中的规则名，值是含 excerpt（触发原句）、source（具体出处）、reason（判定理由）的对象，保留审阅痕迹。程序仅检查是否记录，不能代替科学判断。
- 模板源为只读。程序能识别部分结构缺损但不自行改母版。遇到单槽双对象时默认分栏，左侧保留原占位符索引，右侧是独立可编辑对象。需要上下排列可用 stack:true。避免原有组合中的重复占位符，不在模板外硬造关联。
