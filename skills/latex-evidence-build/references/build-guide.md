# LaTeX 编译与核验手册

命令入口为 scripts/build_tex.py。运行 --help 可查看 build、release、check-facts 和 check-delivery。

## Build · 编译手册

`scripts/build_tex.py` 需要 Python 3.9+，无第三方 Python 依赖。执行时使用 `python3`、`python` 或环境已提供的等价命令。编译需要可用的 TeX Live 或 MiKTeX，及模板实际依赖的包和字体。引擎与参考文献工具应来自同一发行版。手册所示的 `scripts/` 路径相对 Skill 根目录。

```bash
python3 /skills/weekly-skill/scripts/build_tex.py build \
  --project /app/work/manuscript --main main.tex --engine xelatex \
  --run-dir /app/work/build-after --bibliography auto --max-passes 6 --timeout 150
```

`--main` 相对工程根目录。`--run-dir` 必须是源树之外的新目录，两次构建使用不同路径。`auto` 根据 `.bcf` 或 `.aux` 指令选择 Biber 或 BibTeX，使用现成 `.bbl` 或手写文献时可选 `none`。先用来源或模板指定引擎。仅在未指定且模板兼容时，中文 `ctex` 或 `fontspec` 工程通常用 XeLaTeX，`luatex` 专属配置用 LuaLaTeX，常规英文模板可用 pdfLaTeX。

构建目录包含 `build-report.json`、实际逐命令输出、原始 `.log`、参考文献日志（如使用）、`.fls` 依赖记录，以及真实生成的 PDF（如生成）。构建报告记录命令、目录、轮次、已知包版本、PDF 哈希与关键诊断。`built` 表示命令成功、发现了非空 PDF 且主要辅助文件稳定，退出码 0。`needs_review` 或 `failed` 退出码 1，可能留有部分中间 PDF。`blocked` 退出码 2，常见于找不到引擎或后端、进程无法启动或超时。命令参数错误由帮助文本报错。

构建报告用来定位，原始日志用来确认。定位到 `file:line` 时从该处检查宏调用；只看到 `l.N` 时从日志的文件打开链定位。缺宏包或类时用 `kpsewhich` 查供应文件，再根据任务提供的环境说明确认版本。缺字体时核对 `fc-match` 或系统字体库，并在 PDF 上确认实际字体。未定义引文先查 `.bib` 键、路径和后端；跨引用查唯一标签与浮动体内 `\caption` 后的 `\label`。检查终轮里的错误、未解析条目、字体或字形替换、超宽、隐藏未完成项和参考文献条目缺字段。保留 PDF 的真实预览检查结果及必要的人工核对项。

脚本适用于能以单一 PDF 引擎及可选 BibTeX/Biber 构建的常规工程。`makeindex`、术语表、自定义 `latexmkrc`、特殊作业名、非标准图形转换和允许执行外部命令的项目，应使用案例明确规定的构建配方，并对照保留等效的真实日志、收敛信息及预览。脚本关闭 TeX shell escape。编译陌生的第三方工程时，使用工作沙箱并仅挂载该工程所需资源。

构建报告的 project_inputs_sha256 按工程相对路径记录 TeX 本轮实际读取的本地文件，便于比对交付副本和复编输入。参考文献后端独立读取的 .bib、.bst 仍须随工程或作为环境依赖提供。未解析的字面引用键可在 diagnostics 的 source_candidates 找到候选子文件和行号；宏动态构造的键需回到原始日志核对。BibTeX/Biber 报告条目缺失或关键字段缺失时，先从原始文献核对，再补录可确认的信息。

### 最小调用示例

在 `manuscript` 目录保存 `main.tex`：

```latex
\documentclass{article}
\begin{document}
Equation~\ref{eq:square} defines the square.
\begin{equation}\label{eq:square}
  f(x)=x^2.
\end{equation}
\end{document}
```

从包含 `manuscript` 的目录运行：

```bash
python3 /path/to/latex-evidence-build/scripts/build_tex.py build \
  --project manuscript --main main.tex --engine pdflatex --run-dir build-example
```

示意输出为 `build-example/main.pdf` 与 `build-example/build-report.json`。最终辅助文件稳定时状态为 `built`。把 `\ref` 的标签改成工程里不存在的键，在新目录运行应发现未定义引用并报告 `needs_review`。这个例子演示命令和状态，不对应平台正式案例。

## Facts · 从材料到成稿的逐项核验

先从案例任务列出要保留或修改的量，每项写明实体、组别、条件、指标、单位和出处。用实际材料定位源值，用最终稿定位目标值。遇到同名指标，用表号、行标题和列标题限定范围。比较结果随构建记录保存在工作区，将案例要求的来源与核验结果写入交付物。

### 最小调用示例

示例输入为原始材料 data.txt 内的一行 “Control: 0.084 mg/L”，以及交付工程 table.tex 中的一行 “Control & 0.084 & mg/L”。在工作区新建 fact-map.json：

~~~json
[
  {"id":"control-concentration", "kind":"decimal",
   "source":{"file":"data.txt","pattern":"^Control: (?P<value>[0-9.]+) mg/L$"},
   "target":{"file":"table.tex","pattern":"^Control\\s*&\\s*(?P<value>[0-9.]+)\\s*&\\s*mg/L"}}
]
~~~

~~~sh
python3 /skills/weekly-skill/scripts/build_tex.py check-facts --source /input --output /app/output --map /app/work/fact-map.json --report /app/work/facts.json
~~~

示意输出为 “match=1, mismatch=0, unverified=0”。把目标值误写为 0.048 时，报告记录两处文件、行号、原句和各自的读数，返回码为 1。修复成稿并重编后复跑同一映射。每个定位表达式独立捕获值，范围应包含实体或表头；不要把预期答案硬编码进表达式。多个匹配表示定位尚不唯一。数字模式按十进制数值比较，文本模式只合并空白，适合核对符号、单位和引用键。保留误差位数有意义时再核对文本表示。两个方向都允许直接读取文本型 PDF，定位对象加上从 1 起算的物理页码字段 page。Python 3.9+ 标准库即可处理文本，PDF 模式用 Poppler 的 pdftotext。缺工具、扫描页、歧义和提取失败会留下 unverified。可从该页渲染图回查并另记人工结果。

### 按稿件类型验收

#### 从原始 CSV 复算

源定位也可以是一个 CSV 聚合。例如下方对象可替换最小示例里的 source，独立按 group 列选择 Control 的观测、核对样本量、计算算术均值，并按显示精度舍入，然后仍从成稿中提取 target 比较。用实际列名和组别填写。

~~~json
{"file":"readings.csv","where":{"group":"Control"},"column":"concentration","operation":"mean","expected_n":3,"places":3}
~~~

支持 mean、sample_sd（分母 n−1）、sum、count。输入为 UTF-8 表格，默认逗号分隔，可指定 delimiter。每条结果保留观测行号、原值、未舍入值和显示值。有单位换算、空值、剔除或复杂统计时，先核对案例授权的纳入规则，自行列出排除依据及计算式。脚本会提示未核验的空值。若论文对舍入有特殊要求，按原论文的约定复算。此工具的 places 使用十进制四舍五入。

| 稿件内容 | 可重复检查 | 须阅读或查看的细节 |
| --- | --- | --- |
| 公式与推导 | 对照源公式编号、变量定义、上下标、正负号和括号；适用时选一个有单位的输入代入两式比较，记录输入与计算结果 | 从 PDF 确认分母范围、指数、向量体例、行内公式及引用指向正确 |
| 数据表与图 | 以行实体、列指标和单位作定位。逐项比较要求改动的单元格，核对不确定度、有效数字和缺测标记 | 检查跨页表头和宽列；按图核对坐标范围、系列、图例和图注。单位换算给出原值、单位关系、结果与舍入依据 |
| 文献与正文 | 对照原文支持的论断、引用键及 bib 作者、题名和年份，检查终轮 .blg 与 .log | 阅读引文前后的限定词，区分研究结果与作者推测，将出处定位到原论文页或段落 |
| 模板迁移 | 从给定示例或说明提取必填项，逐项对照实际命令或环境，核对源树与 PDF | 看首页署名、摘要、双栏浮动体、附录和文献顺序。源材料确实缺少的信息单列待补 |

如果输入是 JSON 中的文本，保留 JSON Pointer；导出原始字符串以便检索时一并记录其来源字段。扫描件的公式、显著性标记及表头应回看原页。允许的修订或单位换算按其依据单列，切勿为得到相等读数修改原始数据。每份检查记录覆盖选定的主张；剩余主张由 Agent 对照材料审阅。

## Data · 让修改能反映到整份稿件

适用于数据表、计算结果、双语摘要、图注和单位等重复出现或需要维护的事实。当表格和摘要都要求同一个数，先从权威数据算出这个量，再把同一个展示值插入两处。审阅者拿到源码后，只需改原数据并运行工程入口。简短的独立译文或一次性纯排版修订可以直接核对原文。

### 给稿件建立正常构建入口

1. 保存原始数据、日期和版本标识。用带键的行定位数据，选择权威记录、重复测量和排除项；不要假定排序或固定行号。计算时保留未舍入值，把样本数、分母和单位写清楚。来源只有纸面时，保存可核对的转录和页码，并说明哪些转录尚需确认。
2. 写项目自带的 prepare.py（或使用模板已有程序）。事实与计算都从文件读取，计算程序生成 TeX 宏、可编辑表格或图件，正文、摘要、图题引用同一结果。为关键值附上来源与运算关系。修订已有项目时优先复用其宏和构建系统。
3. 简单场景用原生宏即可。需要成组展示值与来源记录时，可把本 Skill 的 scripts/build_tex.py 复制到工程，与 prepare.py 放在一起。示意代码如下，假设 rates.csv 有 group、id 和 rate 列。这里的样本选择、舍入和单位仅用于示例，实际计算服从案例。

~~~python
import csv
from decimal import Decimal
from pathlib import Path
from statistics import mean
from build_tex import ManuscriptValues

root = Path(__file__).resolve().parent
with (root / "rates.csv").open(encoding="utf-8-sig", newline="") as f:
    selected = [r for r in csv.DictReader(f) if r["group"] == "control"]
if not selected or len({r["id"] for r in selected}) != len(selected):
    raise ValueError("Control observations missing or duplicate; review their identifiers")
values = ManuscriptValues()
values.add("control.mean", mean(Decimal(r["rate"]) for r in selected),
           source={"file":"rates.csv","column":"rate","ids":[r["id"] for r in selected]},
           calculation="arithmetic mean of the included observations", unit="mg/L", places=2)
values.write(root / "generated/values.tex", root / "generated/values.json")
~~~

主文件导言区加载一次生成的文件，在正文和表格中使用同一字段，如：

~~~tex
\input{generated/values.tex}
% In the manuscript:
The control mean was \ManuscriptValue{control.mean}\,mg/L.
~~~

4. 在 BUILD.md 或原有说明写出审阅者可直接执行的相对路径命令，例如先 python prepare.py 再运行该模板要求的 XeLaTeX 或 latexmk 配方。注明入口、依赖、字体、参考文献工具及哪些文件由程序生成。最终工程须含用到的 helper 和数据。准备脚本有错误时终止，不得沿用旧的 PDF。
5. 有修改后同步更新的要求时，在单独副本将一条有依据且可逆的输入改成测试值，删去该程序能再生的中间表或图，重新运行正常入口。算出此变更应影响哪些结果，并从 PDF 对照变更后的正文、表格或图注；确认不相关的量保持正确。原始交付保留正式数据。未做此项测试就不报告验证成功。

标准 Python 预处理可随清洁编译一起运行：在 build_tex.py release 命令中加 --prepare prepare.py。多个脚本可重复该参数，依次在临时副本的工程根目录执行。仅指定已审阅的本案脚本。版本和检查日志写进 release.json 与 prepare-1.txt；模板自带的其他构建链用其正常入口。
