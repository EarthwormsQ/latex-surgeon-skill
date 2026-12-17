---
name: latex-surgeon
description: "LaTeX manuscript writing, repair, template adaptation, and compilation. Use when the input contains .tex/.bib files or asks to produce, revise, fix, or compile a LaTeX document. Provides a deterministic compile/log-diagnosis loop, static math/table/citation/reference checks, and a traceable result.json workflow."
---

# LaTeX Surgeon — LaTeX 写作与编译 Skill

**统一入口：本文件 `SKILL.md`。** 确定性执行脚本是 `scripts/latex_surgeon.py`（仅 Python 标准库，兼容 Python 3.8+；需要本机有 TeX 引擎）。完整参考在 `references/`，合成示例在 `examples/`，自检脚本在 `tests/run_smoke.py`，提交包静态自检在 `scripts/package_check.py`。

## 适用场景

- 给定 `.tex` 源文件（可含 `.bib`、`.cls`、`.sty`、`.bst` 或模板目录），要求修复、改写、续写、适配模板、补齐结构或编译成 PDF。
- 输入中某处编译失败、参考文献/交叉引用异常、表格超宽、公式不平衡、字体或引擎报错。
- 输入只提供 `task.md` 和模板，需要按模板新建可编译文稿。
- 不是网页排版、Word/Excel 或纯 Markdown 任务；那类任务不要加载本 Skill 的命令流程。

## 开始前必须遵守

1. **原始输入只读**：不修改、不删除 `/input` 下的任何文件；所有编辑在副本 `/app/work/project` 或契约要求的工作区完成。先保存基线（输入目录本身也可作 diff 的 baseline）。
2. **不编造事实**：作者、单位、数字、统计结果、实验结论、引用文献只能来自输入或用户明确提供的内容。缺少事实时先写清楚缺口并标 `uncertainty`；禁止为了填满模板而编造作者、数据或参考文献。
3. **编译器是裁判**：`build` 的 `clean=true`（真实成功且无未解决引用/引用键）/ `lint` 的 `ok=true` / `verify` 的 `ok=true` 才算验证通过。不要用“看起来正确”代替编译结果；不要声称没运行的命令已经运行。
4. **契约优先**：`/input/case.json` 的字段名、输出路径、引擎、命名和 `output_contract` 优先于本文件的默认约定；`task.md` 的硬性约束优先于模板默认值。先读它们再动手。
5. **不替换模板身份**：保持原 `\documentclass`、journal 模板、必需宏包和字段；缺少宏包时先诊断，不擅自把 `elsarticle`/`IEEEtran`/`ctexart` 等换成 `article`。
6. **不联网、不上传**：本 Skill 不安装软件、不访问网络、不向外发送用户内容。

## 标准工作流

`SKILL_DIR` 是本 Skill 所在目录；评测运行时通常是 `/skills/weekly-skill`。`python3` 不可用时依次尝试 `python`、`py -3`（Windows）。所有命令把脚本路径写完整，不要依赖当前目录。

### 0. 环境体检

```bash
SKILL_DIR=/skills/weekly-skill
python3 "$SKILL_DIR/scripts/latex_surgeon.py" doctor
```

查看 `pdflatex`、`xelatex`、`lualatex`、`bibtex`、`biber`、`latexmk` 是否存在。没有任何引擎时停止尝试编译，在结果中记录环境限制并改用最接近的可用验证（`lint`），状态如实标为 `partial`。

### 1. 读题与读取输入（只读）

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" intake --input /input --work /app/work
```

然后**完整阅读** `/input/case.json`（尤其 `output_contract`、`engine`、`main_file`、`output`）以及 `/input/task.md`。用 `intake` 输出里的 `case_id`、`required_fields`、`tex_project` 确认目标；`case.json` 缺失或不是 JSON 时以 `task.md` 为准并在 `uncertainty` 记录。不要只读摘要就编辑。

### 2. 建立工作副本

```bash
mkdir -p /app/work/project /app/work/.latex_surgeon /app/output
cp -a /input/. /app/work/project/
```

- 保留输入目录的完整结构（图片、`.bib`、模板 `.sty/.cls` 一起复制）。
- 若任务契约指定了不同工作目录或输出目录，改用契约路径。
- `case.json`、`task.md` 等元数据如果被一并复制进工作区，不要删除，也不要把它们当 TeX 源；最终只按契约交付产物。
- 先做一次 `inspect`，再编辑；基线就是 `/input`（或你记录的初始副本）。

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" inspect \
  --project /app/work/project --main main.tex \
  --report /app/work/.latex_surgeon/inspect.json
```

`inspect` 给出：主文件候选、子文件（`\input`/`\include`）、文档类、宏包、推荐引擎与理由、可用引擎、BibTeX/图片依赖、本地模板文件和 `signals`（`has_title`、`has_abstract`、`has_hypersetup`、`listing_dirs`、`bibliography_engine` 等）。**引擎选择顺序**：契约/魔法注释（`%!TeX program`）> 文档类/字体指令（`ctex`、`xeCJK`、`fontspec` → xelatex；`luatexja`、`directlua` → lualatex）> 模板默认 > 本机可用候选。

### 3. 写作/修订（按 domain 查表）

按 `references/workflow.md` 的检查清单修改。至少做到：

- 结构与模板要求对齐：标题、作者、摘要、关键词、章节、基金/脚注、参考文献、附录；不删改未要求改的内容。
- 所有新增/改动的事实、数字、单位、公式、引用和标签可追溯到输入；修改处登记到 `changes`。
- 公式、表格、交叉引用和文献逐一过 `references/latex-checks.md` 的清单。
- 保持模板的标签、class option、参考文献样式和已有内容边界；用 `diff` 复核实际改动。

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" diff \
  --baseline /input --current /app/work/project \
  --out /app/work/.latex_surgeon/changes.md
```

### 4. 编译收敛

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" build \
  --project /app/work/project --main main.tex --engine auto \
  --max-runs 5 --timeout 240 \
  --report /app/work/.latex_surgeon/build_report.json
```

- 工具自动选择引擎，检测外部编译链（`bibtex`/`biber`），根据日志与辅助文件决定重跑，保存每次日志；默认最多 5 轮，单轮超时 240 秒。
- **退出码 0**：`success=true, clean=true`，可以进入下一步。
- **退出码 3**：PDF 生成了但有未解决引用/文献键或收敛后仍有重跑提示；按报告中的 `unresolved_references`、`unresolved_citations`、`bib_problems`、`next` 修复后重建。
- **退出码 2**：没有可用 PDF 或构建失败；先修 `errors[0]` 的根因，不要一口气改一串下游报错。
- 看 `errors[*]` 的 `file`/`line`/`category`/`message`/`context`/`suggestion`，对照 `references/troubleshooting.md`。每轮只改一组相关错误；用 `delta_vs_previous` 判断错误数是否下降。
- 不要反复重跑同一失败命令；工具已包含 rerun 循环。模板宏包缺失时不要伪造 `.sty`。

### 5. 静态检查

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" lint \
  --project /app/work/project --main main.tex \
  --report /app/work/.latex_surgeon/lint_report.json
```

`lint` 是补充而非编译替代品。它检查括号/数学分隔符/环境配对（跨文件）、缺失 `\input`、重复标签、未定义引用、文献键与 `.bib` 对应、表格列数、占位符、`graphics` 路径、`kpsewhich` 宏包提示等。`error_count=0` 且 `warning_count=0` 最佳；warning 中可能包括 `unused_labels` 等无害项，逐条判断并在结果中说明保留原因。

### 6. 交付与结构化结果

按契约把最终可编辑源（通常 `.tex`、`.bib`、`.cls`、`.sty`、`.bst`、图片等）复制到 `/app/output`，保持相对路径；不要把原 `case.json`/`task.md` 当作交付物，不要只交 PDF（除非契约明确要求可直接交 PDF）。临时 `.aux/.log/.out/.toc/.lof/.lot/.fls/.fdb_latexmk/.synctex.gz/.blg/.bcf/.run.xml/.xdv` 不放进交付目录；`.bbl` 可作为可编译源的一部分保留（若输入自带或没有 BibTeX 环境）。

先生成并填写 `result.json`（默认 `/app/output/result.json`；若契约规定别的文件名/路径，改用它并在 `deliverables` 中列出）：

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" scaffold \
  --input /input --out /app/output/result.json --project /app/work/project
# 然后编辑 /app/output/result.json，把 status 从 in_progress 改成真实终态
```

```json
{
  "case_id": "与 case.json 完全一致",
  "status": "completed",
  "summary": "改了什么，为什么",
  "deliverables": ["/app/output/main.tex", "/app/output/result.json"],
  "sources": [{"claim": "关键事实或修改点", "locator": "/input/paper.tex:42 或 --section 2.1"}],
  "changes": [{"file": "main.tex", "what": "修复表格列数", "why": "编译报错 alignment tab"}],
  "uncertainty": [],
  "validation": {"engine": "pdflatex", "build_clean": true, "lint_ok": true, "report": "/app/work/.latex_surgeon/verify_report.json"}
}
```

`status` 只能是 `completed`、`partial`、`failed` 之一（不要留 `in_progress`）：

- `completed`：契约要求的交付物已产出，构建 clean、lint 通过（或已明确说明不可用项），无阻断性未知。
- `partial`：交付物或验证不完整、存在已知缺口；`uncertainty`/`validation` 必须列出具体原因和尚可使用的产物。
- `failed`：没有可用交付物；仍写明尝试过的路径、错误和下一步。

契约要求的字段名若与上例不同（例如 `result` 或 `notes`），按契约增补，并保留 `case_id`、`status`、`sources`、`uncertainty`、`changes`、`validation` 这些可追溯字段。**空字段要如实写 `[]` 或说明理由，不能删除契约字段。**

### 7. 最终门禁

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" verify \
  --project /app/work/project --main main.tex --engine auto \
  --report /app/work/.latex_surgeon/verify_report.json \
  --input /input --result /app/output/result.json
```

`verify` 依次执行 build + lint + 结果契约检查；`ok=true` 才完成。若只是在交付前重命名/移动了文件，先修正路径再 verify。不要用 `verify` 代替编辑循环：它每次都会完整编译，时间有限时先靠 `build`/`lint` 收敛，最后只做一次最终门禁。

## 脚本命令速查

| 命令 | 作用 | 退出码 |
|---|---|---|
| `doctor` | 显示 Python、平台、可用 TeX 引擎与工具 | 0 有引擎；4 无可用引擎 |
| `intake --input /input --work /app/work` | 只读摘要输入目录、case.json、task.md，识别 TeX 项目 | 0 |
| `inspect --project DIR [--main FILE] [--report FILE]` | 分析主文件、引擎、宏包、依赖、模板 | 0；项目不存在 2 |
| `build --project DIR [--main FILE] [--engine auto|pdflatex|xelatex|lualatex] [--max-runs 5] [--timeout 240] [--report FILE] [--history FILE]` | 编译+BibTeX/Biber 收敛+日志分类 | 0 clean；3 有未解决引用；2 失败 |
| `lint --project DIR [--main FILE] [--report FILE]` | 静态检查 | 0 clean；2 有 error |
| `scaffold --input DIR --out FILE [--project DIR]` | 写 result.json 骨架（`status=in_progress`） | 0 |
| `result-check --input DIR --result FILE` | 校验 result.json 对契约字段与 case_id | 0 ok；2 有问题 |
| `verify --project DIR --input DIR --result FILE [...build/lint 参数]` | build + lint + 契约联合门禁 | 0 全通过；2 未通过 |
| `diff --baseline DIR --current DIR [--out FILE]` | 文本文件差异与变更记录 Markdown | 0 |

不带 `--report` 时，报告写入 `<project>/.latex_surgeon/`（`build_report.json`、`lint_report.json`、`verify_report.json`、`inspect.json`）；`build` 还会写 `build_history.jsonl` 和带时间戳的日志到 `build_report_logs/`。把 `--report` 指到 `/app/work/.latex_surgeon/` 可让报告不进入交付目录。

## 资源地图

- `references/workflow.md` — 任务分级、契约读取、工作区、迭代策略、时间预算、输出打包与最终检查清单。
- `references/latex-checks.md` — 模板/正文/公式/表格/图/引用/文献/布局/编译器的逐项检查表与修复原则。
- `references/troubleshooting.md` — 日志分类 → 根因 → 最小修复，引擎/字体/文献/BibTeX 问题。
- `references/provenance.md` — 来源与改动记录格式、`result.json` 字段语义、诚实性要求、输入不可变规则。
- `examples/` — 合成示例 `demo_project` + `demo_input` + `demo_result.json`，用于演示契约和验证链；**不是真实论文，也不是评测样例**。
- `tests/run_smoke.py` — 在临时目录运行本 Skill 的回归自检（需要本机 TeX）；交付前用于验证脚本没有退化。
- `scripts/package_check.py` — 提交包静态自检（文本文件、大小限制、禁用生成物、必需文件与 frontmatter）；只用于开发自检，不参与任务执行。

## 快速诊断口诀

先 `doctor` → `intake` + 读 `case.json`/`task.md` → `inspect` → 修第一个根因 → `build` → `lint` → 抄写交付物 → 填真实 `result.json` → `verify`。

编译错误看 `build_report.json` 的 `errors[0]`；文献问题看 `bib_problems` 与 `.blg`；字体/引擎问题看 `references/troubleshooting.md`；表格列数、数学定界符看 `lint`；冻结事实、来源、缺口看 `references/provenance.md`。**不要伪造编译通过、伪造引用或跳过最终门禁。**

## 边界与做不到时

- 无 TeX 引擎/缺关键宏包且无法在环境内解决：不要改模板凑合；产出可编辑源 + `partial`/`failed` 状态 + 明确阻塞项，说明已跑通的静态检查与未验证项。
- 输入不完整（缺图、缺 `.bib`、缺数据表、任务自相矛盾）：优先按 `references/troubleshooting.md` 查找已有资源；仍缺时在 `uncertainty` 写明，不编造内容。
- 超时或反复不收敛：查看报告里的最终日志与 `rerun_hint_in_final_log`；最多有限轮次后停下来汇报，不用无限重试烧预算。
