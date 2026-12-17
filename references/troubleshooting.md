# LaTeX 报错诊断与最小修复

先看 `build_report.json`（或 `verify_report.json`）的 `errors[0]`、`bib_problems`、`next`，**修第一个根因**再重跑；不要对级联错误逐条硬改。工具识别的 `category` 是定位线索，TeX 的报错行有时比真实问题晚几行，要结合 `context` 和错误日志上下文（±3~5 行）判断。`lint` 的错误类别与 `build` 不同，见文末。

## 快速分诊表（`build`/`errors[*].category`）

| category | 典型信息 | 根因 | 最小修复 |
|---|---|---|---|
| `missing_package` | `File 'foo.sty' not found`、`File 'bar.cls' not found` | 缺宏包/文档类；拼写错；模板路径未加入 | 查 `kpsewhich foo.sty`；若模板目录自带则确认路径/文件名；无包可装则停止并报告缺包，**不要换成 article** |
| `missing_asset` | `File 'figures/x.png' not found`、bib 缺失 | 图片/文献/输入文件路径错、大小写错、`\graphicspath` 未设、文件确实缺失 | 核对相对路径与扩展名；搜索输入目录可用文件；缺失则记录缺口或按题目允许方式处理，**不伪造资产** |
| `missing_file` | `File 'x' not found`、`I can't find file` | 非图片/包的外部文件缺失（输入、数据、代码清单等） | 查路径/拼写/相对目录；尝试输入目录已有资源；缺失记 `uncertainty` |
| `undefined_command` | `Undefined control sequence.` | 命令拼错；缺 `\usepackage`；宏未定义；模板字段用错 | 看 `context` 的 `\cmd`；对照模板/宏包文档；修拼写或补包；不要用 `\renewcommand` 掩盖 |
| `missing_environment` | `Environment 'xxx' undefined`、`\begin{document} ended by \end{foo}` | 环境名拼错、缺包、begin/end 不配对 | 修名称/包；用 `lint` 的 `environment_unbalanced` 找配对；跨文件逐个核对 |
| `runaway_argument` | `Runaway argument?`、`File ended while scanning use of ...` | 花括号/环境/参数未闭合；宏最后参数缺失 | 从报错位置向前找未闭合 `{`/`[`/环境；补闭合；一次只修一处 |
| `brace_or_argument` | `Missing } inserted`、`Missing { inserted`、`Extra }`、`Paragraph ended before \... was complete` | 参数括号不平衡；空行出现在不允许处 | 检查最近 `{`/`}`；长段落宏参数用 `\par` 或重构；看 `Unbalanced braces` 可用 `lint` 辅助 |
| `math_delimiter` | `Missing $ inserted`、`Display math should end with $$` | 行内/显示公式定界符漏写或错配；公式里空行 | 成对补 `$`/`\(`/`\[`；移除数学环境内空行；用 `lint` 的 `math_unbalanced` 交叉定位 |
| `math_syntax` | `Extra }, or forgotten $`、`Misplaced alignment tab character &`、`Double superscript/subscript`、`Bad mathchar`、`Missing number` | 数学公式语法错；`&` 用在非对齐环境；上下标重复/缺参数 | 对照 `references/latex-checks.md` 公式清单；把 `&` 改为 `\&`（文本）或补对齐环境；补齐 `^{...}`/`_{...}` |
| `table_alignment` | `Misplaced alignment tab character &`、`Extra alignment tab has been changed to \cr` | 表格行 `&` 数量多于列数；`\multicolumn` 未正确计数；文本 `&` 未转义 | 数每行单元格：`&` 数 = 列数−1；`\multicolumn{n}` 占 n 列；`\multirow` 也按列计数；正文 `&` 用 `\&` |
| `missing_font` | `Font ... not found`、`fontspec Error: The font ... cannot be found`、`Missing character: There is no ... in font` | 字体未安装/引擎不匹配/字符不在字体 | 用 `fc-list`/`kpsewhich` 找已装字体；中文用 xelatex+ctex/xeCJK；替换字体记入 `validation`；不随意删模板字体设置 |
| `encoding_engine` | `Invalid UTF-8 byte`、`inputenc Error: Unicode character ... not set up` | 文件非 UTF-8；pdflatex 不支持 Unicode 字符 | 源文件转 UTF-8；中文换 xelatex/lualatex；特殊符号换命令或支持的字库 |
| `package_conflict` | `Option clash for package xxx` | 同一宏包选项重复/冲突；加载顺序问题；class 已加载带选项的包 | 合并选项到一次加载；看模板建议顺序；必要时在 `\documentclass` 传全局选项；不要盲删模板包 |
| `package_option` | `Unknown option ...`、`Package xxx Warning: Unknown option` | 宏包版本不支持该选项；选项拼写错 | 查已装宏包版本文档（`texdoc`）或用等义写法；无替代方案时报告限制 |
| `fatal` | `Emergency stop`、`Fatal error occurred`、`Job aborted` | 严重错误或引擎启动失败；可能是文件不可写/内存/环境 | 读日志第一个错误；检查磁盘/权限/路径；修复根因；不要重复运行 |
| `macro_or_context` | `You can't use ...`、`Forbidden control sequence`、`Illegal parameter number`、`Package ... already defined` | 宏在错误上下文使用；定义冲突；模板包被重复加载 | 查命令定义/加载顺序；重命名冲突宏或删重复加载；按模板写法使用 |
| `layout_syntax` | `There's no line here to end`、`Misplaced \noalign` 等 | 在段落/表格外用换行或布局命令 | 字体/换行命令放进正确环境；去掉多余 `\\`；参考模板 |
| `bibliography` | BibTeX/Biber 失败、`.blg` 报错、`I found no \citation commands` | 缺少 bib 数据、语法错、key 错误、未运行工具、样式路径错 | 见下方文献专题；确认 `.bib`/`\bibliography`/`\addbibresource` 一致；重新 `build` 观察 `.blg` |
| `engine_failed` | 引擎非零退出但没有解析出的错误 | 引擎不可用、权限、超时、启动错误 | `doctor` 查引擎路径；看 `build_report_logs/run-*.log`/原始 stdout；检查权限/磁盘；记录环境限制 |
| `latex_error` | 其他 `! LaTeX Error: ...` | 未归类的语法/模板错误 | 读 `message`+`context`+±3 行；先修最先出现的错误；参考对应宏包文档 |
| `table_alignment` | 同上 | 表格列数/`&`/`\multicolumn` | `lint` 的 `table_column_mismatch` 给出行号与 spec，可作交叉验证 |

## 1. 编译日志怎么读

- 工具用 `-file-line-error` 运行引擎；错误行号通常可靠，但 `Runaway argument`、`Paragraph ended before ...` 可能指向参数开始处而非真正缺括号处。
- `errors[0]` 是第一个错误，最容易是根因；`delta_vs_previous` 反映修复是否有效。若错误数不降，换诊断角度（比对日志、`lint`、查看模板源/报错包文档）。
- `warning_count`/`warnings_top` 中 `undefined_reference`、`undefined_citation`、`Missing character`、`Overfull` 常见但性质不同；先解决 undefined/缺字，再评估 overfull。
- 原始日志位置：默认在 `--report` 目录下的 `build_report_logs/final-tex.log`，失败记录也有 `run-N-tex.log`；报告中的路径可直接打开。不要只看屏幕摘要。
- 多次编译仍报 `Rerun to get ...`：见下节“不收敛”。

## 2. 文档类与宏包缺失

1. `doctor` 确认 TeX 发行版与引擎可用。
2. `inspect` 的 `template_files`/`template_locations` 查项目自带或 TeX 树中的 `.cls/.sty`；`kpsewhich foo.sty`、`kpsewhich -all foo.sty` 确认实际解析路径。
3. 如果模板自带文件在子目录（例如 `styles/`），检查主文件/class 是否正确引用，或该目录是否应加入 `TEXINPUTS`（在命令中设置环境变量，不要改系统全局配置）。脚本从项目目录编译，相对路径应正确。
4. 包缺失且环境有 `tlmgr`/网络时，按题目允许的方式安装；**评测环境可能没有网络/权限**，不要假设能装。无 `tlmgr` 或安装失败时：
   - 若模板允许等义包/已在 `.cls` 内含，使用模板提供的命令；
   - 否则**不要替换期刊文档类或伪造 `.sty`**；保留可编译的有限部分不可行时，`status=partial/failed`，在 `uncertainty` 写明缺失包、报错和已尝试路径。
5. 选项冲突：`\documentclass[opt]{...}` 的全局选项与 `\usepackage[opt]{...}` 冲突时，保留 class 需要的项，把 package 选项合并到单次加载；模板规定的顺序优先。不要随手改 `\documentclass`。

## 3. 公式错误

- 先用 `lint` 看 `math_unbalanced`（`\left`/`\right`、`$`/`$$`/`\(...\)`/`\[...\]`、环境配对）；再对照 `build` 的 `math_delimiter`/`math_syntax`。
- 典型修复：
  - 行内数学漏 `$`：在公式两端补 `$...$`，不要跨段落。
  - `Missing $ inserted` 实际是上一行有未闭合数学或多写了 `}`；看报错行前 3 行。
  - `Extra alignment tab`：数 `&`；只在 `align`/`aligned`/`tabular`/`matrix` 等允许 `&` 的环境中使用对齐；正文 `&` 用 `\&`。
  - `Double superscript`：`x^2^3` → `x^{2^3}` 或 `x^2 y^3`，按数学含义改，不改错公式本身。
  - `Bad mathchar`/`Missing number`：检查宏参数、`\text{}`、特殊字符和行尾。
- 修改公式后要重建，检查编号和 `\eqref` 引用是否仍正确；`\label` 放在对应公式行后/内。不要为了让报错消失删掉公式里的 `\label` 或改变数学含义。

## 4. 表格错误

- `Extra alignment tab has been changed to \cr.` 或 `Misplaced alignment tab character &`：检查 `\begin{tabular}{...}` 列 spec 与每行 `&` 数；`\multicolumn{n}{spec}{content}` 占 n 列，`\multirow` 只合并行、仍需对齐其余 `&`；转义文本 `&`。
- `\centering` 必须在浮动体/环境内；`tabular` 在 `table` 里；`\caption`/`\label` 顺序按模板。
- 表格超宽通常是 `Overfull \hbox` 而非硬错误：调列宽/`p{}`/`tabularx`/字号/列间距；慎用 `\resizebox`（字号不一致、评审常反感）。
- 修复后重新编译，确认表仍被正文 `\ref` 引用；`lint` 的 `table_column_mismatch` 应清零或说明原因。

## 5. 文献与 BibTeX/Biber

- 先确认工具：`\bibliography{refs}`（BibTeX）vs `biblatex` 的 `\addbibresource{refs.bib}`（biber 后端）。检查 `\bibliographystyle` / `style=` 与模板一致。
- `.bib` 常见语法错误：缺逗号、花括号不平衡、`@article` 拼写、key 不一致、字段中的 `&`/`%`/未转义、作者 `and` 大小写。修正后重新运行 `build`（自动调用 BibTeX/Biber 并检测是否需要重跑）。
- `I didn't find a database entry for "key"` / `Citation 'key' undefined`：核对 `\cite{key}` 与 `.bib` 的 key（大小写、连字符、下划线）；确认 `refs.bib` 放在解析路径；若是外部提供的 `.bbl` 场景，检查 `.bbl` 是否过期。
- `Empty bibliography` / `There were undefined references`：检查是否运行 bibtex/biber（`build` 会做）；`.aux` 中是否有 `\citation`/`\bibdata`/`\bibstyle`；biblatex 是否需要 `\printbibliography`；是否有 `\nocite{*}` 之外的空引用。
- `.blg` 位置：通常与主文件同目录（工作副本）；在报告目录也可能有复制日志。报错后重新构建一次，工具会按 aux/bbl 状态决定是否重跑；不要手动只删 `.bbl` 后装作已修。
- 不编造文献条目或把缺 key 改成无关已有 key；参考文献样式不要自行换成别的模板样式。缺文献信息时保留 key 并记录缺口，或按题目明确指示处理。
- 引用 undefined 但在 `build` 成功后消失：通常是第一轮 aux 未生成；看 `runs` 和最终 `unresolved_citations`，以 `clean=true` 为准。
- 如果 `.bib` 改动后仍显示旧文献：确认没有把旧的 `.bbl` 当作交付源覆盖新生成结果；重新构建并检查 `bib_problems` 与 `bib_progress`。

## 6. 字体、中文与编码

- 中文：优先 `xelatex` + `ctex`/`ctexart` 或模板的 `xeCJK` 设置；`fontspec` 需要 xelatex/lualatex；pdflatex 不支持直接中文（除非 `CJKutf8` 等特殊方案且模板要求）。
- 字体缺失：`fc-list :lang=zh`（若有）或 `kpsewhich` 找可用字体；用模板/系统已有字体（Fandol、Noto、TeX Gyre、Latin Modern）；替换时保持正文字体一致，记录到 `validation`。
- `Missing character: There is no ... in font ...`：字符不在当前字体；换字体/命令/引擎，或把该字符改为 LaTeX 表达式（如 `\textmu`、`\degree`，需包）。不要忽略关键符号缺字。
- 编码：源文件 UTF-8（无 BOM 更稳）；xelatex 不需要 `inputenc` 处理中文；pdflatex 下 `inputenc` 非 latin 字符会报错。转换编码是源文件编辑，不要改系统区域设置。
- 中文与英文混排标点/空格、断行由 `ctex`/xeCJK 配置控制；不要为了消除 overfull 乱删模板设置。

## 7. `lint` 类别与定位

`lint` 输出 JSON 中 `errors[]`/`warnings[]` 有 `file`/`line`/`category`/`message`；常见：

- `missing_graphics`：`\includegraphics` 文件不存在（检查路径/扩展名/`\graphicspath`/大小写）。
- `missing_input_file`：`\input`/`\include` 目标不存在；生成文件型 `\input`（如 `.toc`/表格）属于外部生成时，确认构建流程会生成它，否则记 `uncertainty`。
- `brace_unbalanced`：文件内花括号数量/栈不平衡；从报错位置向前查 `{`/`}`（注释里的括号不参与）。跨文件问题需结合 build。
- `math_unbalanced`：`$`/`$$`/`\(`/`\)`/`\[`/`\]` 或数学环境不平衡；定位报告行附近；与 build 的 `math_delimiter` 交叉检查。
- `environment_unbalanced`：`\begin{x}`/`\end{x}` 不配对或错名；检查子文件边界、默认环境 `document`、模板自定义环境是否有特殊定义。
- `duplicate_label`：标签重复；保留语义正确的一处，更新引用或重命名另一处，不要只删定义导致引用失效。
- `undefined_reference`：`\ref`/`\eqref`/`\autoref`/`\cref` 等找不到 `\label`；补标签或修引用键；若标签由外部生成/条件编译，确认构建后是否出现。
- `citation_key_not_in_bib` / `citation_without_bib`：文献键不在本地 `.bib` 或项目没有 `.bib`；检查 key/bib 路径/外部 `.bbl`；不靠删 `\cite` 消除。
- `table_column_mismatch`：静态估算的 `&` 数与列 spec 不符；查 `\multicolumn`/`\multirow`/嵌套 tabular/转义 `\&`。
- `placeholder`：TODO/FIXME/待补/模板占位符；按任务补全或记录未解决项。
- `package_not_found_local`：本地 `kpsewhich` 找不到可能只是评测环境差异；报告给 `build` 验证，必要时记 `validation.limitations`。
- `missing_bib_file` / `missing_bib_file_with_bbl`：显式 `\bibliography{...}` 文件缺；后者项目已有 `.bbl` 可编译，确认 `.bbl` 与文章匹配，需要改引用时仍要补 `.bib` 或按题目处理。
- `unused_labels`：仅 info 级，不是 error；除非清理未被引用的冗余标签（题目要求）否则可保留。
- 所有 lint 结果都是辅助：若与 `build` 冲突（例如 biblatex `.bbl` 静态无法解析），以真实编译 `clean` 和源文件分析为准，并在 `validation` 说明。

## 8. 多轮编译不收敛

1. 看 `build_report.json` 的 `runs`、最终日志和 `rerun_hint_in_final_log`；以及 `unresolved_references`/`unresolved_citations` 是否每轮变化。
2. 若提示 `Label(s) may have changed. Rerun`/`There were undefined references` 在最后一轮仍有，说明还有未稳定的标签/引用/目录；检查是否有标签只在条件分支/外部文件生成、重复标签、`\pageref` 循环、toc 不更新。
3. 若 aux/bbl 状态异常：在**工作副本**里用干净源副本（仅源文件、无 `.aux/.bbl/.log/.out/.toc` 等）重新 `build`，判断是否陈旧产物导致；不要删除 `/input` 原始文件。
4. 若 BibTeX/Biber 反复提示重跑：检查 `.bib` 是否随构建被修改、是否有多个 bib 文件、`\addbibresource` 路径错误、biber 缓存/版本差异；看 `.blg` 最后几行。
5. 增大 `--max-runs`（如 6）只解决正常需要多轮的文档（目录/交叉引用），不能修复真正的循环；超过仍不 clean 就记录剩余 `unresolved_*` 并 `status=partial`，不要伪造 clean。

## 9. 超时、引擎不可用与进度控制

- `doctor` 退出 4/无可用引擎：无法编译，转 `lint`+人工检查，状态 `partial`（除非契约另有要求）；在 `uncertainty` 记录。
- 引擎每次运行时间过长：首次长文档/大图正常；检查是否有无限循环宏/`\foreach`/minted 高亮。先 `--timeout` 适当调大（不超总预算），不要重复运行同一超时命令。
- 缺 `latexmk`/`kpsewhich` 不影响脚本核心编译（脚本直接调用引擎/bibtex/biber）；`kpsewhich` 缺失时 `lint` 的包提示会减少，记录限制。
- 单轮 `--timeout 240`、总预算有限：中间迭代可以 `--max-runs 3` 加快反馈，最终构建/验证用足够轮次；不要在每次小改动后运行 `verify`。
- 若平台/容器禁止写某些目录，使用工作区允许的目录并在 `result.json` 中反映实际交付路径；不要尝试绕过文件系统限制。

## 10. 修复原则总结

1. 一次只修一组相关根因；变更后重新 `build`，看 `delta_vs_previous`。
2. 不靠删除内容/引用/模板命令来消除错误；保持模板身份与事实可追溯。
3. 不能修复时如实报告：错误信息、已尝试、仍缺什么、可交付的部分（`partial`/`failed`）。
4. `lint` 辅助定位、`build` 最终判定、`verify` 综合门禁；全部以实际运行结果为准。
