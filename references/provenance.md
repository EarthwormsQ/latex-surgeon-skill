# 来源追溯、改动记录与 `result.json` 语义

本文件规定“什么可以改、依据是什么、如何让评审复核”。适用所有 LaTeX 写作/编译任务。

## 1. 输入不可变（硬规则）

- `/input` 只读：不得编辑、重命名、删除、移动、压缩或覆盖其中任何文件；不要把编译输出写进 `/input`。
- 工作副本在 `/app/work/project`（或契约目录）；临时报告和日志放 `/app/work/.latex_surgeon` 或契约允许的报告目录；最终交付放 `/app/output`。
- 若脚本/工具在 `/input` 写入了 `.aux`/`.log`，立即停止，改用副本，并在 `uncertainty` 说明意外写入与原始文件是否仍完好，不要掩盖。
- 基线：`diff --baseline /input --current /app/work/project` 是默认改动证据。若工作区/基线不是 `/input`，用你实际复制的初始副本，并在 `sources`/`changes` 中说明。
- 二进制资源（图、PDF 模板）也按同样原则：在工作副本中保留/修改，不覆盖输入原件。

## 2. 来源定位符（sources）

`result.json` 的 `sources` 说明关键事实/改动来自哪里，供人工复核。每个条目至少包含：

- `claim` 或 `what`：被支撑的陈述或具体改动（尽量短而具体，如“样本量 n=120”“修正 tab:main 列数 3→4”）。
- `locator`：可精确定位的来源。优先级：`文件路径:行号` > `文件路径:行号范围` > 章节/公式/表编号 > 页码 > DOI/URL（仅当输入提供）。例如 `/input/main.tex:42-45`、`/input/data.csv:12`、`/input/paper.pdf p.3, Table 2`、`/input/refs.bib:knuth1984`。
- 可选 `kind`：`input_fact`（来自输入的事实）、`task_requirement`（题目要求）、`template_constraint`（模板约束）、`computed`（从输入计算，说明算法）、`inferred`（推断，需标不确定）、`unchanged`（未改动但用于说明）。

规则：

- 只写你能指到具体位置的事实；不要编造页码/行号/DOI/引用。
- 对未改动的关键事实也可以列入 `sources`（用 `unchanged`），帮助 Reviewer 验证“没有私自改数字”。
- 输入缺少来源时，在 `uncertainty` 写明“输入未提供，需求要求 X”；不要塞一个猜测的 locator。
- 输入之间冲突（如 `task.md` 说 n=100，`table.tex` 说 n=120）：优先原始数据/用户明确说明；无法判定时保留冲突并在 `uncertainty` 列出两处来源，不要静默选一个。
- 计算/换算（单位、百分比、均值）必须保留原值和计算式；在 `sources` 或 `changes` 写 `computed`。
- `task.md` 的某项要求可以写成 `task_requirement`，例如 `/input/task.md:第 2 节` 或行号（如果行号稳定）。

## 3. 改动记录（changes）

`changes` 是实际编辑的清单，不是计划。每条建议含：

```json
{"file": "sections/method.tex", "what": "将 Table 1 列 spec 从 {ll} 改为 {lll} 并删去多余 &", "why": "修复 alignment tab 编译错误并保持三列数据", "evidence": "build_report.json errors[1]; diff sections/method.tex:31-38"}
```

- `file` 用相对输入/工作副本根的路径，或输出绝对路径；全文一致。
- `what` 写具体改动（改什么/改成什么）；`why` 写目的（修编译、满足要求、补交叉引用）。
- `evidence` 可选但推荐：报错类别、报告路径、diff 行、来源 locator。
- 未改动的文件不要列进 `changes`；只重排版/空白的大范围 diff 要说明原因（如统一换行不算实质改动，可回滚）。
- `diff` 命令可生成 `changes.md`，但 `result.json` 的 `changes` 应是简短结构化列表（不要把整个 diff 塞进 JSON）。
- 如果改了共享文件（`.cls`/`.sty`/`bib`/图），列出所有受影响文件；不要只列主 `.tex`。

## 4. 不确定性（uncertainty）

用数组记录真实阻塞/风险，每条具体可行动：

```json
{"item": "figures/architecture.png 缺失", "impact": "Figure 2 无法编译显示", "evidence": "inspect.json graphics; build error main.tex:55", "attempted": "在 /input 全目录搜索同名/近似文件，未找到", "next_step": "向出题方补齐图片后重新 build"}
```

可接受的 uncertainty 示例：

- 缺图/缺 `.bib`/缺数据表/缺模板 `.sty`；
- 引擎或字体不可用，某项未验证；
- 题目要求与输入矛盾、模板字段含义不确定；
- 依赖外部服务/网络无法验证；
- 未被 `verify` 覆盖的静态/人工检查项。

不可接受的做法：

- 把“我猜的”写进正文后 `uncertainty: []`；
- 用 TODO/占位符填满模板却报 `completed`；
- 编译失败却写 `build_clean: true`；
- 为了清零 warning 删除必要内容/引用。

## 5. `result.json` 字段语义

契约字段由 `/input/case.json` 的 `output_contract` 决定；以下是本 Skill 推荐的最小可追溯结构。契约字段名不同时，**保留契约字段名**，并同时保留这些通用键（除非契约禁止额外键）。

| 字段 | 类型 | 语义与要求 |
|---|---|---|
| `case_id` | string | 原样复制 `case.json` 的 `case_id`（无则为 `intake` 给出的输入标识）；不得改动大小写/前后缀 |
| `status` | string | `completed`/`partial`/`failed`，见下表；不能是 `in_progress` 或空 |
| `summary` | string | 2~5 句：任务目标、做了什么、最终验证结果；不要只写“已完成” |
| `deliverables` | list | 实际存在的交付文件路径（绝对路径或相对输出根，全文一致）；包含可编辑源；契约要求的 PDF/其他产物也列 |
| `sources` | list | 关键事实和修改的来源定位（结构见上）；空数组只在纯格式化且无新增事实时合理 |
| `changes` | list | 实际改动；每条有 file/what/why；无改动则 `[]` 并说明（例如仅验证通过） |
| `uncertainty` | list | 真实缺口/风险/未验证项；没有则 `[]`，不能藏问题 |
| `validation` | object | 验证证据：`engine`、`build_clean`、`lint_ok`、`contract_ok`、`runs`、报告路径、人工/PDF 检查说明、环境限制 |
| 契约额外字段 | 任意 | 按 `case.json`/`task.md` 要求逐一填写，不能省、不能留空占位 |

若契约要求 `result` 顶层就叫 `result` 或要求其他键，使用那些键；`scaffold` 会把检测到的字段以 `null` 写入，必须用真实值替换。`result-check` 只做结构/占位检查，不判断内容质量，所以“通过脚本检查”不等于“任务完成”。

### `status` 判定表

| 状态 | 什么时候用 | 必须写清楚 |
|---|---|---|
| `completed` | 所有契约交付物存在；`build` 成功且 clean；`lint` 无 error（warning 已判断）；`verify` 通过或唯一未通过项与主要交付无关且有记录；`uncertainty` 无阻断项 | `validation` 的真实结果与报告路径；非阻断 warning/限制可在 `uncertainty` 备注 |
| `partial` | 部分交付物/部分验证完成；有缺项但还有可用产物；例如无 TeX 引擎只跑了 lint、缺图但正文可编辑、只修好部分章节 | 哪些完成、哪些没完成、为什么、已尝试什么、如何继续；`validation` 写实际跑过的检查 |
| `failed` | 没有可交付成果，或核心产物无法生成且无法提供可用替代；环境完全不可用等 | 失败原因与证据；保留尝试产物路径（若存在）并列出，不伪造交付 |

判定与契约冲突时，以契约对 `status`/字段的明确定义为准；不要为了“看起来成功”降低标准。

## 6. validation 的诚实性

推荐内容（按实际发生的填写）：

```json
{
  "engine": "xelatex",
  "engine_selection": "ctex/xeCJK detected by inspect; xelatex available",
  "build_success": true,
  "build_clean": true,
  "runs": 3,
  "run_id": "verify-2026-...",
  "bib_tool": "bibtex",
  "bibtex_success": true,
  "lint_ok": true,
  "lint_errors": 0,
  "lint_warnings": 2,
  "contract_ok": true,
  "reports": {
    "build": "/app/work/.latex_surgeon/build_report.json",
    "lint": "/app/work/.latex_surgeon/lint_report.json",
    "verify": "/app/work/.latex_surgeon/verify_report.json"
  },
  "pdf_visual_check": "p.1-6 checked with pdftotext/pdftoppm; table width and font rendering OK",
  "limitations": []
}
```

- 数值/布尔值必须来自你实际运行后的报告；不要把计划或期望写成结果。
- 如果 `verify` 失败但仍有 PDF：`build_success` 可以 true，同时 `build_clean=false`/`lint_ok=false`/`contract_ok=false`；`status` 按实际改 `partial`/`failed` 并写原因。
- 如果 `build` 报告在编辑前生成，编辑后必须重新运行并更新证据；报告中 `generated_at`/`run_id` 或报告里的源哈希要与最终版本对应。
- 人工/PDF 检查写清工具与页数；没有做就写“未做/无工具”，不要写“已检查”。

## 7. 追溯的日常操作

1. 开始前记录输入树/关键文件的哈希（`sha256sum` 或 `inspect` 报告里已有的哈希），压缩/二进制文件也记录。
2. 每批编辑后 `diff` 一次，确认没有意外改动模板、参考文献或无关章节。
3. 把来源定位符直接写在编辑时的便签/注释里（不一定要放进最终正文），最后汇总进 `sources`。
4. 最终打包前核对：`changes` 覆盖所有非平凡改动；`deliverables` 与文件系统一致；`uncertainty` 与 `status` 一致；`validation` 与报告一致。
5. 不要删除历史验证报告来“清理”；报告放在工作区（不交付）即可，保持可追溯。

## 8. 反模式（常见失败）

- 把 `task.md` 的要求截断只做一半，`status` 写 `completed`。
- 重建整个论文为 `article` 使编译通过，丢掉原模板身份。
- 把未定义 `\cite` 的 key 改成已有 key 以“消除 warning”，但文章内容/引用意图已变。
- 用 `\nocite{*}` 或加空 `\bibitem` 掩盖缺文献。
- 删除 TODO/占位符但不补内容，也不写 `uncertainty`。
- 输出目录只放 PDF，或只放 `.tex` 丢掉图片/bib/cls。
- 报告来自旧版本编译，`result.json` 却引用旧报告路径。
- 把 `sources` 写成空列表或写“来自论文”但不给可定位位置。
- 编造审美/质量结论（“已通过期刊排版检查”）但没做过对应检查。
