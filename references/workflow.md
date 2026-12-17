# 工作流与任务契约

本文件展开 `SKILL.md` 的操作顺序、契约形状、预算和最终打包标准。脚本路径统一写作 `$SKILL_DIR/scripts/latex_surgeon.py`（评测时多半是 `/skills/weekly-skill/scripts/latex_surgeon.py`）。

## 1. 先分清任务类型

| 输入形态 | 首要目标 | 最小流程 |
|---|---|---|
| 已有 `.tex`，编译失败/日志报错 | 修到真实 clean | `doctor` → `intake` → `inspect` → `build` 循环 `errors[0]` → `lint` → 打包 → 填 `result.json` → `verify` |
| 已有 `.tex`，要求改写/续写/补章节 | 内容与模板一致、可编译 | 读 `task.md` 与源文件 → 记录原始事实 → 改 → `build`/`lint` → `diff` → 打包 → `verify` |
| 只有模板，要求按题生成 | 适配模板、不臆造 | 读模板与题目 → `inspect` 模板 → 新建源 → `build`/`lint` → `verify` |
| 多文件/模板目录/期刊 class | 保持 class、样式、字段 | `inspect` 子文件与模板文件 → 只改需要处 → `build` → `verify` |
| 编译成功但引用/文献可疑 | 收敛引用 | `build`（含 BibTeX/Biber）→ 看 `bib_problems`/`.blg` → `lint` → `verify` |
| 输入缺图/缺 bib/缺数据 | 诚实降级或找已有资源 | `inspect` 缺项 → 搜索输入内已有资产 → 无法补齐则 `partial` + `uncertainty` |

不要跳过 `intake` 直接猜：`case.json` 的字段和输出路径可能决定一切。

## 2. 读契约（`case.json` / `task.md`）

`intake` 会打印 `case_keys`、`case_preview`、`required_fields`、`task_md.headings`，但不会代替阅读。随后用读取工具完整查看 `/input/case.json` 与 `/input/task.md`（若输入不在 `/input`，改路径）。

`output_contract` 常见形状及处理：

1. **字段映射**：`{"deliverables": "...", "summary": "...", ...}` → 每个键都是 `result.json` 的必填字段。`scaffold` 会以 `null` 占位，必须补真实值；空数组/空对象会触发 `result-check` 的 warning。
2. **JSON Schema**：`{"type": "object", "properties": {...}, "required": [...]}` → `result-check` 解析 `properties` 或 `required`；以 `required` 为准，`properties` 中非必填项按题目要求决定。
3. **列表**：`["deliverables", "sources", ...]` → 直接作为必填字段。
4. **自然语言描述**：如“提交一个 JSON，包含改动的文件、说明和待确认项” → 在 `result.json` 中手动建键；保留 `case_id`、`status`、`summary`、`deliverables`、`sources`、`changes`、`uncertainty`、`validation` 这些可追溯键，并按文字要求增补。不要因为脚本未解析出字段就省掉契约内容。
5. **根本没有 `case.json`**：以 `task.md` 为准，把它的输出要求写进 `result.json` 并在 `sources` 标注“契约来自 task.md 第 N 段”；不要假设隐藏字段。

契约优先级：**`case.json`/`task.md` 明确规定 > 本 Skill 默认 > 示例模板**。契约要求直接交付 PDF 时，保留可编辑源并同时放 PDF；契约只允许某目录/文件名时严格照做。

其他常见字段：

- `engine` / `compiler` / `main_file` / `main` / `project_dir`：优先采用，传给 `--engine`、`--main` 或用对应 `--project`。
- `output` / `outputs` / `deliverables` / `result_path`：决定 `/app/output` 下的名字；如果它是相对路径，相对输出根目录解析。
- `format` / `language`：决定正文/摘要语言；不要自行翻译题目未要求的部分。
- 限制项（页数、格式、必须保留的字段、禁止替换模板）：在编辑前记到便签并逐条检查。

`case_id` 必须原样复制：字符串不要改大小写或加前后缀，数字保持数字或统一为字符串前先看 `result-check` 的预期（它按 `str()` 比较，但契约模板最好使用原类型）。若 `case.json` 顶层没有 `case_id`，使用 `intake` 给出的 `case_id`（输入目录名或契约指定）。

## 3. 工作区与基线

推荐布局（可换成契约要求的路径）：

```text
/input/                         # 只读输入：case.json、task.md、模板、图片、bib...
/app/work/project/              # 可编辑副本，保持相对路径
/app/work/.latex_surgeon/       # inspect/build/lint/verify 报告、日志、changes.md
/app/output/                    # 最终交付物 + result.json
```

```bash
mkdir -p /app/work/project /app/work/.latex_surgeon /app/output
cp -a /input/. /app/work/project/
```

- `/app/work/project` 里出现 `case.json`/`task.md` 不会影响 TeX 编译；它们只是元数据。最终交付时不要把这两个原始元数据当产物（除非契约明确要）。
- 如果 TeX 主文件位于 `/input` 的某个子目录（`intake` 的 `tex_project.root` 会指出来），把 `--project` 指向 `/app/work/project/<那个子目录>`；`/input` 仍可作为 `diff --baseline`。
- 不要以“我记住初始内容”代替基线；`diff` 需要真实文件。
- 如果工作区不允许写入契约指定的目录，记录到 `uncertainty`，并把可用产物放到允许的输出目录、在 `deliverables` 列出实际路径。

## 4. 初始摸底与引擎决策

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" doctor
python3 "$SKILL_DIR/scripts/latex_surgeon.py" intake --input /input --work /app/work
python3 "$SKILL_DIR/scripts/latex_surgeon.py" inspect \
  --project /app/work/project --main main.tex \
  --report /app/work/.latex_surgeon/inspect.json
```

`inspect` 的关键输出：

- `main_file`：唯一 `.tex` 或包含 `\documentclass` 的主文件；多候选时用 `--main` 指定，不要默认取字母序第一个。
- `all_tex_files`、`child_files`：`\input`/`\include` 展开的子文件；修改跨文件正文时都要纳入。
- `engine.recommended`、`engine.candidates`、`engine.available`、`engine.reasons`：推荐引擎和可用情况。
- `documentclass.name` / `options`：保持类名与选项；journal 类对选项/样式敏感。
- `packages`：静态解析出的 `\usepackage`；缺失包会由 `lint` 的 `kpsewhich` 检查提示。
- `bib_files`：`\bibliography`/`\addbibresource` 路径、是否存在。
- `graphics`、`graphics_count`：图片引用与存在性（含 `\graphicspath` 解析结果）。
- `template_files`、`template_locations`：项目自带/TeX 树中的 `.cls/.sty/.bst` 线索。
- `signals`：`has_title`、`has_author`、`has_abstract`、`has_hypersetup`、`listing_dirs`、`bibliography_engine` 等，辅助判断是否需要补字段。

引擎规则（与 `SKILL.md` 一致）：

- 魔法注释 `%!TeX program = xelatex`、`% !TEX program = lualatex` 优先。
- `ctex`、`xeCJK`、`fontspec`、中文正文、`\setCJKmainfont` 等 → `xelatex`（`fontspec` 也可用 lualatex）。
- `luatexja`、`directlua`、`luacode` → `lualatex`。
- 其余默认 `pdflatex`；若首选引擎不可用，脚本会选 `engine.candidates` 中第一个可用者。**替代引擎的行为与警告要写进 `validation`**；不要悄悄换引擎后不说明。
- 手动指定 `--engine` 会覆盖 auto；只在有明确理由（契约/注释/模板文档）时覆盖。

## 5. 编辑循环与预算控制

挑战题通常有 **3 个固定 case、64 次请求、900 秒总时长、单次响应约 16384 token** 的限制。尽量把只读命令合并、把编译留给工具内部循环：

- 一个 shell 工具调用里可连续执行多条只读命令（例如先 `doctor` 再 `intake`），减少往返；但不要用 `&&` 把会失败的命令串到关键命令前。
- 不要在每次改一个错别字后都跑 `verify`；`verify` 是最终门禁，重复执行会浪费编译时间。
- 一轮编辑尽量覆盖同一类相关错误：先 `build` 的 `errors[0]`，修完重跑；错误数下降再处理下一组。不要一轮改十几个无关位置导致无法定位。
- 不无限重试：连续 2 次相同根因不收敛，按 `references/troubleshooting.md` 换定位方式（看完整日志、看 `.blg`、搜索缺失文件、用 `lint` 交叉检查）。
- 时间预算：`build --timeout 240` 是单轮上限，`--max-runs 5` 是收敛上限；长文档第一次编译可能 30~90 秒。若总时间紧张，用 `--max-runs 3` 做中间检查，最后再允许完整收敛（但要保留足够时间给最终验证）。
- `build` 的报告在 `--report` 指定处；默认在项目 `.latex_surgeon/` 下。迭代时查看报告摘要即可，不必整篇打印日志；需要上下文时读 `build_report_logs/final-tex.log`（或对应运行日志）。
- 任务要求的内容改写需要比编译修复更多阅读时间：先通读全部源文件和 `task.md`，再一次性规划章节/表格/引用，减少来回。

## 6. 构建收敛的判定

`build` 返回 JSON 摘要（完整字段在报告里）：

- `success`：是否有可用 PDF（`pdf.exists` 且 `pdf.fresh` 等）；`clean`：成功且 `unresolved_references=[]`、`unresolved_citations=[]`、`rerun_hint_in_final_log` 为空。
- `runs`、`run_records`/历史：运行了几轮，每轮错误/警告是否下降。
- `errors`：按日志解析出的 `file`、`line`、`category`、`message`、`context`、`suggestion`。
- `warnings_top`、`unresolved_references`、`unresolved_citations`、`bib_problems`。
- `delta_vs_previous`：与上一次构建相比新增/减少的错误类别和数量；用它判断方向。
- `next`：下一步建议；`clean=true` 时直接提示后续。

不要只因为 `success=true` 就停下：`clean=false`（尤其未解决引用/文献键）必须处理，除非这些是题目明确允许的占位/外部依赖且你已在 `uncertainty` 说明。反过来，`lint` 的 warning 不等于编译失败，要区分：

- `unused_labels`、`placeholder`、`package_not_found_local`（本地未装但评测镜像可能有）等按语义判断，不影响门禁时可在结果中记录。
- 静态 `citation_key_not_in_bib` 可能是 biblatex `.bbl` 由外部 bib 生成；如果编译 clean 且有 `.bbl`，不要为了静态 warning 删引用。
- `table_column_mismatch` 即使编译没报（某些表格写法），也应修复并重编译。

## 7. 输出打包

默认交付根 `/app/output`；契约另有规定从其规定。复制的是**最终工作副本里的可编辑源和资源**，不是报告或临时文件。

建议复制的文件：

- 全部被修改的 `.tex`、子 `.tex`、`.bib`、项目自带 `.cls/.sty/.bst`、`.cfg/.def/.clo`、模板必需配置。
- 图片、数据文件、外部代码清单等源依赖（保持相对路径；即使未修改也要带上，二进制也复制）。
- 输入自带或编译生成的 `.bbl`（当没有可用 BibTeX/Biber 或输入本来就有，保留可编译性；这不是“只交 PDF”）。
- 契约要求的 PDF 或其他产物：放输出目录并在 `deliverables` 列出；保留源文件，证明可编辑、可复现。

不要复制：

- `.latex_surgeon/` 报告与日志、上一轮 `.aux/.log/.out/.toc/.lof/.lot/.fls/.fdb_latexmk/.synctex.gz/.blg/.bcf/.run.xml/.xdv`、编辑器缓存、`__pycache__`、`case.json`/`task.md` 副本（除非契约明确要求）。`.bbl` 是否保留按上一条判断。
- 任何临时调试文件（除非它已作为可复现的交付物列在 `deliverables` 中）。

打包后检查：`result.json` 中每个 `deliverables` 路径真实存在；复制后的 `.tex` 与工作副本中验证过的版本一致（校验或 `diff`）；重新从输出目录检查图片/bib 相对路径仍能找到（输出目录结构与工作副本关键相对路径一致）。

## 8. `result.json` 与最终门禁

字段语义、来源与诚实性详见 `references/provenance.md`。关键原则：

- 先 `scaffold`，最后填；`status` 只写真终态。
- `deliverables` 列相对输出根或绝对路径时保持一致；每个路径都必须可读取。
- `validation` 写入实际引擎、`build_clean`、`lint_ok`、报告路径；不要复制过期的旧报告状态。
- 契约要求的额外字段一个不漏；自由文本字段写具体，不写空话。
- 未决问题写进 `uncertainty`，不让它藏在代码注释里。

最终门禁（最后一次完整编译 + lint + 契约检查）：

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" verify \
  --project /app/work/project --main main.tex --engine auto \
  --report /app/work/.latex_surgeon/verify_report.json \
  --input /input --result /app/output/result.json
```

- 退出码 0 且 `ok=true`：build clean、lint ok、契约 ok。检查 `verify_report.json`，把最终结论同步到 `result.json` 的 `validation`（引擎、`build_clean`、`lint_ok`、`report`）。
- 退出码 2：按 `errors`/`lint_errors`/`contract` 修复，重新打包与验证。**不要修改 `verify` 的输入来绕开门禁，也不要手写 `ok: true` 到报告里。**
- 时间不够时：确保至少有一次真实 build 报告和 lint 报告；在 `uncertainty` 与 `status` 中如实说明未完成的验证，不要把失败改写成通过。

## 9. 最终检查清单

- [ ] 原始 `/input` 未被修改；改动仅在 `/app/work`（及 `/app/output` 交付）。
- [ ] 已完整阅读 `task.md` 与 `case.json`；契约字段、输出路径、引擎、命名均已遵循。
- [ ] 模板的 documentclass、类选项、必需宏包、参考文献样式与必需字段未被擅自替换。
- [ ] 所有新增/修改的事实、数值、公式、引用可在 `sources` 找到来源；无编造的作者/数据/文献。
- [ ] 编译真实成功且 `clean=true`（无未解决交叉引用、文献键、重跑提示）；警告已分类处理。
- [ ] `lint` 的 error 为 0；warning 已逐项判断并记录（保留的 warning 有原因）。
- [ ] 公式、表格、图片、标签、引用、文献和模板字段已按 `latex-checks.md` 检查。
- [ ] 输出目录含可编辑源与资源，路径与报告一致，没有临时日志/缓存混入。
- [ ] `result.json` 含 `case_id` 和全部契约字段；`status` 与真实情况一致；`uncertainty`、`changes`、`sources`、`validation` 完整。
- [ ] 最后运行过一次 `verify`（或明确记录无法运行的原因），结果如实写入。
