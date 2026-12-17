# LaTeX 检查清单（模板、正文、公式、表格、引用、文献、图、引擎）

这是 `lint` 和 `build` 之外的**人工/模型复核清单**。自动检查会漏掉语义、模板身份与排版质量；逐项核对，而不是只看 `lint_ok=true`。

## 0. 总原则

- 模板是契约：保留 `\documentclass`、class option、必需宏包、字段顺序、参考文献样式、页边距与作者/单位格式；题目没要求时不做“美化重构”。
- 最小改动、可追溯：只动必须动的行；每个数字、结论、作者、引用都要有输入来源。
- 编译优先：先清第一个根因，再看下一轮日志；下游级联报错不要逐个硬改。
- `lint` warning 不全是错误：区分真实问题（缺失文件、重复标签、错列）与提示（未使用标签、旧占位符）。
- 交付前跑一次 `verify`；它包含 build + lint + `result.json` 契约检查。

## 1. 模板与前置区

| 检查 | 常见错误 | 处理 |
|---|---|---|
| 文档类 | 擅自把期刊/会议 class 换成 `article`；丢 class options | 保留原 class 和 options；缺 class 时报告缺包，不替换 |
| 宏包 | 漏 `\usepackage`；选项冲突（option clash）；重复加载 | 从模板和错误信息找提供包；同类选项合并到一次加载；冲突时查模板文档，不盲删 |
| 中文/引擎 | 中文正文配 pdflatex；`ctex`/`xeCJK`/`fontspec` 与 pdflatex 冲突 | 用 xelatex/lualatex；`fontspec` 在 xelatex/lualatex；不要用 `inputenc` 处理中文 |
| 标题/作者/摘要 | `\maketitle` 但缺 `\title`/`\author`；摘要放错位置；关键词命令不符 class | 补契约要求的字段；作者/单位只能来自输入；摘要保持题目语言与长度 |
| 模板命令 | 自定义字段（如 `\keywords{}`、`\begin{abstract}`、`\affiliation`）被换成 article 写法 | 按模板 `.cls`/示例文件的命令结构写；查 `.cls` 里定义 |
| 必需声明 | 缺 `\documentclass`、`\begin{document}`/`\end{document}`、缺 `\maketitle` | 补结构性命令；不要重复 `\documentclass` |
| 前置区位置 | `\usepackage` 放在 `\begin{document}` 后；`\title` 在 `\begin{document}` 后 | 按 LaTeX 前置区规则放好；模板有特殊顺序时按模板 |
| 占位符 | TODO/FIXME/待补/`{{name}}`/`[PLACEHOLDER]` | 若为任务内容应补全；无法补齐则记 `uncertainty` 并不写成已完成 |
| 语言/编码 | 非 UTF-8、BOM 导致解析错；中文引号/破折号问题 | 源文件用 UTF-8；用支持中文的引擎；不要随意改全文标点风格 |
| 模板外内容 | 改了题目没要求改的章节、删了原引用或标签 | 恢复不必要改动；用 `diff` 逐文件复核 |

## 2. 正文结构与内容事实

- 章节层级和顺序：`\section`/`\subsection`/`\subsubsection`；模板要求的编号/不编号命令一致；不要出现空标题或重复编号。
- 题面要求：摘要/关键词/章节/字数/语言/匿名审查/页数/附录/致谢/基金声明逐条核对。
- 事实与数字：数值、单位、样本量、统计显著性、图表标题中的数值必须与输入一致；改一处时搜索全文其他出现处，避免前后矛盾。
- 单位与符号：`%` 在正文要转义为 `\%`；`&` 在正文要 `\&`；`#`、`_`、`$` 正确转义；Unicode 符号在 pdflatex 下可能缺字。
- 引用与交叉引用：正文中的 `Figure~\ref{...}`、`Table~\ref{...}`、`Section~\ref{...}`、`\cite{...}`、`\eqref{...}` 指代对象在修改后仍存在且语义正确。
- 修改文本时保留原有 `\label`、`\cite`、公式与宏；不要为了通顺删掉需要保留的事实或引用。
- 不要编造实验结果、作者信息、致谢、基金号或参考文献；缺少信息写入 `uncertainty`。
- 多文件文档：检查 `\input`/`\include` 路径存在、主文件顺序合理、子文件没有残留 `\documentclass`/`\begin{document}`（除非被 include 的特殊模板）。

## 3. 数学公式

- 定界符配对：`$...$`、`$$...$$`（除非模板禁止）、`\(...\)`、`\[...\]`；环境 `equation`/`equation*`/`align`/`align*`/`gather`/`multline`/`cases` 等成对闭合。
- 数学环境内不能有空行；数学模式中的文本用 `\text{...}`/`\mathrm{...}`（数学的 roman 与正文字体要分清）。
- 对齐：`align`/`split`/`aligned` 用 `&` 对齐、`\\` 换行；不要在普通 `equation` 里放多个 `&`；不要在公式外误用 `\\`（文本换行用 `\par` 或空行/`\\` 视上下文）。
- 上下标：`^`/`_` 后参数用花括号包好；双上下标用 `{...}`；`\limits` 用法与模板一致。
- `\left`/`\right` 配对；跨行时用 `\left.`/`\right.` 或 `\bigl...\bigr`；`\middle` 需要合适环境。
- 标签：`\label` 放在 `equation`/`align` 环境内、对应行；`\eqref` 引用方程；不要给 `\nonumber` 的行贴会产生歧义的标签。
- 自定义宏：模板定义的 `\newcommand`/`\DeclareMathOperator` 保持；不要在正文重复定义冲突命令；改宏名时全局更新。
- 公式编号：编号连续、被正文引用的编号确实存在；修改公式后重新 `build` 两轮以上确认交叉引用稳定。
- 字体/字符：pdflatex 下不支持的 Unicode 数学符号需换命令或引擎；`amsmath`/`amssymb`/`mathtools` 是否已加载；不要引入未加载包的命令。
- `\begin{cases}` 等内部 `&`/`\\` 语法正确；矩阵列数一致。
- 不要用图片替代本应可编辑且题目要求的公式（除非输入和模板就是图片公式）。

## 4. 表格

- **列数核对**：`\begin{tabular}{lrr}` 是 3 列；每行数据 `&` 数 = 列数−1。`\multicolumn{n}{spec}{content}` 占 `n` 列；`\multirow` 不改变列数，只合并行。
- `\toprule`/`\midrule`/`\bottomrule`（booktabs）位置正确；`\hline` 与 booktabs 不混用到破坏间距；`\cline`/`\cmidrule` 的列范围正确。
- `tabular` 是否需要放在 `table` 浮动体内；`\caption` 通常在表格上方（按模板），`\label` 紧跟在 `\caption` 后，确保 `\ref` 指向表而不是章节。
- 宽度：`p{...}` 列需给单位；`tabularx` 需要 `\usepackage{tabularx}` 且列 spec 含 `X`；超宽表优先调列宽/字号/`\small`/`\setlength{\tabcolsep}`/换行，`\resizebox` 会让字号不一致，只在模板允许时用。
- 单元格内容：数学符号包 `$...$`；长文本用 `p{}` 或 `\makecell`（需包已加载）；多行用 `\shortstack` 或嵌套表格要小心列宽。
- 表头/单位：单位写进表头或 caption；数字对齐（`r`/`S` 视模板）；缺失值用 `--`/N/A 等约定，不臆造数值。
- 表内特殊字符转义：`&` 用 `\&`（不是列分隔），`%` 用 `\%`，下划线用 `\_`。
- 跨页表：`longtable` 的 `\endhead`/`\endfirsthead`/`\endfoot` 完整；`table*` 用于双栏通栏，位置参数按模板。
- 表格标签在修改后仍被正文正确引用；表格数量/顺序与题目要求一致。

## 5. 交叉引用、标签与目录

- 每个 `\ref`/`\eqref`/`\autoref`/`\cref`/`\pageref` 对应的 `\label` 存在且唯一；`lint` 的 `undefined_reference`、`duplicate_label` 是阻断项。
- 标签命名稳定、可读（如 `sec:intro`、`fig:arch`、`tab:main`、`eq:energy`）；修改时不顺手重命名已有标签，除非全文同步。
- `\label` 放在计数器之后：图/表在 `\caption` 之后、方程在公式行内/之后；`\section` 后放标签。
- `hyperref` 最后加载（通常），已有 `\hypersetup` 不乱改；`cleveref` 在 `hyperref` 之后加载（按模板）。
- 目录/图表目录：`\tableofcontents`/`\listoffigures`/`\listoftables` 需要多轮编译；脚本的多轮收敛会处理，但最终仍要看日志是否还有 `Rerun`。
- 删除章节/图表时同步删除无用标签、引用和目录项；但不要误删仍被引用的内容。

## 6. 参考文献与 BibTeX/Biber

- 引用键精确匹配：`\cite{knuth1984}` vs `.bib` 的 `@article{knuth1984,`；大小写敏感；不要凭印象改写 key。
- `.bib` 语法：每条有 `@type{key,`、字段 `name = {...},`、花括号成对；最后一个字段逗号可有可无但建议保留；作者用 `and` 分隔；标题中需保护的大小写用 `{CNN}` 等。
- 引擎：`\bibliographystyle{plain}` + `\bibliography{refs}`（BibTeX）；`biblatex` 用 `backend=biber` + `\addbibresource{refs.bib}` + `\printbibliography`；不要混用 `\bibliography` 与 biblatex 的 `\printbibliography`。
- 路径：`\bibliography{refs}` 不带 `.bib`；文件相对主文件；`inspect` 的 `bib_files` 会给出解析结果。
- 未解决引用：先看 `.blg`/`bib_problems`；常见原因有缺 `.bib`、字段语法错、key 拼错、未运行 bibtex/biber、中文/特殊字符、需要 rerun。
- 引用样式：数字/作者年限定由 class/`\bibliographystyle` 或 biblatex style 决定；**不要为了改样式而擅自换模板样式**；如果题目要求某种样式，按题目。
- `\nocite{*}` 只在题目/模板要求列出所有文献时用；不要用它掩盖缺 key。
- `.bbl`：输入自带或没有 BibTeX 环境时可保留/交付；如果 `.bib` 变了，必须重新生成，不能保留过期 `.bbl` 造成引用缺失。
- 不编造文献条目；缺文献在 `uncertainty` 注明（缺 key、缺卷期页等），或按输入已有信息改正。
- 引用在正文中的位置与语义：不要把引用全堆在段末；不要引用与陈述无关的文献；不要删除输入中的引用除非题目要求。

## 7. 图片、图表与资源

- `\includegraphics{figures/x.png}` 路径存在；扩展名与引擎兼容（pdflatex 直接支持 PDF/PNG/JPG，EPS 需 `epstopdf`/`graphicx` 支持；xelatex/lualatex 支持 PDF/PNG/JPG，EPS 需转换）。
- `\graphicspath{{figures/}}` 是否声明；`inspect` 会给出 `graphics` 解析结果；相对路径相对主文件，不要依赖当前 shell 目录。
- 图片宽度：`width=0.8\textwidth` 等不要超过版心；双栏用 `\columnwidth`/`figure*`；旋转/裁剪按模板；不要拉伸比例（保持 `keepaspectratio` 或只给一个尺寸）。
- `figure` 环境内的 `\centering`、`\caption`、`\label` 顺序正确；子图使用 `subfigure`/`subcaption`（看模板已加载哪个），不要同时加载冲突包。
- 图题内容与正文/输入一致；引用键存在；图编号与正文一致；没有图却引用图 = 阻断项。
- 模板自带 logo、header 图片不要删；新增图片不要覆盖输入原图（在工作副本内）。
- 图片是发现缺失/占位时的第一检查点；不要用 `\rule` 或假图伪造结果来“通过编译”，除非题目本来就允许占位并说明。

## 8. 版面与排版质量

- 编译日志中的 `Overfull \hbox`/`Underfull`、`LaTeX Warning`、`Package ... Warning` 逐类看：影响正文可读性/超出版心的要修（表格、长 URL、公式）；轻微 spacing 可按优先级记录。
- 页数限制、单双栏、边距、行距、字号等模板硬约束要在最终 PDF 上核对，不要只看源码。
- 浮动体位置：`[htbp]`/`[!t]` 等按模板；不要大量 `[H]`（需 float 包）造成大块空白；表/图与正文引用顺序尽量一致。
- 断词、URL 换行：`\url{}`/`\href{}` 需 hyperref/url 包；长 URL 用 `\url` 自带断行或 `xurl`（看模板）。
- 标题/摘要/关键词格式与模板一致；不要改模板字体大小/间距；不要把正文内容塞进 `\caption` 或标题。
- 目录、参考文献、附录页码正确；匿名审查时不能出现作者信息（除非题目允许）；致谢/基金声明符合要求。
- 编译后 PDF 的页数、字体嵌入、可复制文本：如环境有 `pdfinfo`/`pdffonts`/`pdftotext` 可检查；不要仅凭文件存在宣称排版无误。

### PDF 视觉检查（若任务要求或时间允许）

环境有 `pdftotext`/`pdftoppm`/`pdftocairo` 或平台 PDF 渲染工具时：

1. 先 `pdftotext -layout output.pdf -` 粗查缺失文字、乱码、断字和关键数字。
2. 用渲染工具把各页转成图片，检查：表格是否超宽、图片/标题是否裁切、公式是否溢出、参考文献是否乱码、页边距、图表编号、空白页、中文缺字。
3. 发现问题后回到源文件修复并重新 `build`；记录检查过的页数与工具。没有渲染工具时在 `validation`/`uncertainty` 说明仅做了文本/日志检查。

## 9. 引擎、字体与编译环境

- 默认选择：普通英文 -> `pdflatex`；中文/`ctex`/`xeCJK`/`fontspec` -> `xelatex`（或 `lualatex`）；Lua 专属 -> `lualatex`；模板注释/契约明确指定则优先。
- `fontspec` 只能在 xelatex/lualatex 下用；`ctex` 配 xelatex 通常最稳；`luatexja` 需 lualatex；`xeCJK` 字体由模板设置，不要随意删。
- 缺字体/缺字：看 `.log` 的 “Font ... not found”/“Missing character”；用系统/TeX 自带字体（如 Fandol、Latin Modern、TeX Gyre）或按模板替换；替换字体要记入 `validation`。
- 编码：源文件 UTF-8；不要把 UTF-8 中文页转成 GBK；xelatex 下不需要 `inputenc` 处理中文。
- 需要 shell-escape 的包（如 minted）若环境未允许：优先用 `listings`（如果语义等价且模板允许）或记录限制；不要伪造高亮截图。
- 缺 `.sty`/`.cls`：先用 `kpsewhich`/模板自带文件确认；若确缺且无法安装，报告缺包与未验证项，**不替换文档类**、不手工伪造第三方包。
- 引擎崩溃/超时：看 `doctor` 和 `build` 原始日志；减少 `--max-runs` 做一次诊断编译；仍失败时记录命令、引擎、退出码和首个错误。
- 超时/内存：长文档/大图可能超过 `--timeout`；按模板最小化非必要编译（如去掉草稿选项）前先记入 `changes`，不要擅自删内容。

## 10. 提交前最后 30 秒

- `result.json` 的 `case_id`、`status`、契约字段齐全且真实；`deliverables` 每个路径存在。
- 报告路径指向的 `verify_report.json` 是本次版本生成的（不是旧文件）；`build_clean=true`、`lint_ok=true`、`contract_ok=true`。
- 交付目录无 `.aux/.log/.latex_surgeon/__pycache__` 等临时文件（`.bbl` 按前述规则）。
- 没有声称通过但未运行的验证；“不确定”写进 `uncertainty`，不藏在心里。
- 编辑后至少再 `build` 一次确认标签/引用稳定；若只改了 `result.json` 或复制文件，仍要保证报告对应修订后的源。
