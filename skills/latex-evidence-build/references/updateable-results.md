# 让修改能反映到整份稿件

适用于数据表、计算结果、双语摘要、图注和单位等重复出现或需要维护的事实。当表格和摘要都要求同一个数，先从权威数据算出这个量，再把同一个展示值插入两处。审阅者拿到源码后，只需改原数据并运行工程入口。简短的独立译文或一次性纯排版修订可以直接核对原文。

## 给稿件建立正常构建入口

1. 保存原始数据、日期和版本标识。用带键的行定位数据，选择权威记录、重复测量和排除项；不要假定排序或固定行号。计算时保留未舍入值，把样本数、分母和单位写清楚。来源只有纸面时，保存可核对的转录和页码，并说明哪些转录尚需确认。
2. 写项目自带的 prepare.py（或使用模板已有程序）。事实与计算都从文件读取，计算程序生成 TeX 宏、可编辑表格或图件，正文、摘要、图题引用同一结果。为关键值附上来源与运算关系。修订已有项目时优先复用其宏和构建系统。
3. 简单场景用原生宏即可。需要成组展示值与来源记录时，可把本 Skill 的 scripts/manuscript_values.py 复制到工程，与 prepare.py 放在一起。示意代码如下，假设 rates.csv 有 group、id 和 rate 列。这里的样本选择、舍入和单位仅用于示例，实际计算服从案例。

~~~python
import csv
from decimal import Decimal
from pathlib import Path
from statistics import mean
from manuscript_values import ManuscriptValues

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

标准 Python 预处理可随清洁编译一起运行：在 release.py 命令中加 --prepare prepare.py。多个脚本可重复该参数，依次在临时副本的工程根目录执行。仅指定已审阅的本案脚本。版本和检查日志写进 release.json 与 prepare-1.txt；模板自带的其他构建链用其正常入口。
