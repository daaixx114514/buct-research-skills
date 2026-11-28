# 编译手册

`scripts/build_tex.py` 需要 Python 3.9+，无第三方 Python 依赖。执行时使用 `python3`、`python` 或环境已提供的等价命令。编译需要可用的 TeX Live 或 MiKTeX，及模板实际依赖的包和字体。引擎与参考文献工具应来自同一发行版。手册所示的 `scripts/` 路径相对 Skill 根目录。

```bash
python3 /skills/weekly-skill/scripts/build_tex.py \
  --project /app/work/manuscript --main main.tex --engine xelatex \
  --run-dir /app/work/build-after --bibliography auto --max-passes 6 --timeout 150
```

`--main` 相对工程根目录。`--run-dir` 必须是源树之外的新目录，两次构建使用不同路径。`auto` 根据 `.bcf` 或 `.aux` 指令选择 Biber 或 BibTeX，使用现成 `.bbl` 或手写文献时可选 `none`。先用来源或模板指定引擎。仅在未指定且模板兼容时，中文 `ctex` 或 `fontspec` 工程通常用 XeLaTeX，`luatex` 专属配置用 LuaLaTeX，常规英文模板可用 pdfLaTeX。

构建目录包含 `build-report.json`、实际逐命令输出、原始 `.log`、参考文献日志（如使用）、`.fls` 依赖记录，以及真实生成的 PDF（如生成）。构建报告记录命令、目录、轮次、已知包版本、PDF 哈希与关键诊断。`built` 表示命令成功、发现了非空 PDF 且主要辅助文件稳定，退出码 0。`needs_review` 或 `failed` 退出码 1，可能留有部分中间 PDF。`blocked` 退出码 2，常见于找不到引擎或后端、进程无法启动或超时。命令参数错误由帮助文本报错。

构建报告用来定位，原始日志用来确认。定位到 `file:line` 时从该处检查宏调用；只看到 `l.N` 时从日志的文件打开链定位。缺宏包或类时用 `kpsewhich` 查供应文件，再根据任务提供的环境说明确认版本。缺字体时核对 `fc-match` 或系统字体库，并在 PDF 上确认实际字体。未定义引文先查 `.bib` 键、路径和后端；跨引用查唯一标签与浮动体内 `\caption` 后的 `\label`。检查终轮里的错误、未解析条目、字体或字形替换、超宽、隐藏未完成项和参考文献条目缺字段。保留 PDF 的真实预览检查结果及必要的人工核对项。

脚本适用于能以单一 PDF 引擎及可选 BibTeX/Biber 构建的常规工程。`makeindex`、术语表、自定义 `latexmkrc`、特殊作业名、非标准图形转换和允许执行外部命令的项目，应使用案例明确规定的构建配方，并对照保留等效的真实日志、收敛信息及预览。脚本关闭 TeX shell escape。编译陌生的第三方工程时，使用工作沙箱并仅挂载该工程所需资源。

构建报告的 project_inputs_sha256 按工程相对路径记录 TeX 本轮实际读取的本地文件，便于比对交付副本和复编输入。参考文献后端独立读取的 .bib、.bst 仍须随工程或作为环境依赖提供。未解析的字面引用键可在 diagnostics 的 source_candidates 找到候选子文件和行号；宏动态构造的键需回到原始日志核对。BibTeX/Biber 报告条目缺失或关键字段缺失时，先从原始文献核对，再补录可确认的信息。

## 最小调用示例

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
python3 /path/to/latex-evidence-build/scripts/build_tex.py \
  --project manuscript --main main.tex --engine pdflatex --run-dir build-example
```

示意输出为 `build-example/main.pdf` 与 `build-example/build-report.json`。最终辅助文件稳定时状态为 `built`。把 `\ref` 的标签改成工程里不存在的键，在新目录运行应发现未定义引用并报告 `needs_review`。这个例子演示命令和状态，不对应平台正式案例。

## 字体缺失

先运行 `python3 scripts/inspect_project.py <工程>`，它用 `fc-list` 报告工程引用的 Windows 字体是否存在。Linux TeX Live 中常见缺口与最小替换：

| 原设置 | 现象 | 替换（只改一处，并在 result.json 记录） |
| --- | --- | --- |
| `\usepackage[UTF8,fontset=windows]{ctex}` 或 `\documentclass[fontset=windows]{ctex*}` | `fontspec error: font-not-found SimSun` | 改为 `fontset=fandol`（TeX Live 自带） |
| `\setmainfont{Times New Roman}` | `font-not-found` | 改为 `\setmainfont{TeX Gyre Termes}`（Times 度量兼容）；无 fontspec 时用 `\usepackage{newtxtext,newtxmath}` |
| `\setsansfont{Arial}` | 同上 | `\setsansfont{TeX Gyre Heros}` |

用条件判断保留原意时可写：`\IfFontExistsTF{Times New Roman}{\setmainfont{Times New Roman}}{\setmainfont{TeX Gyre Termes}}`（fontspec 提供）。替换后在 PDF 上用 `pdffonts manuscript.pdf` 确认实际嵌入字体，并在 result.build 写出「原配方、替换项、原因、恢复方法」。不要为消除字体报错删掉中文内容或换掉指定模板类。
