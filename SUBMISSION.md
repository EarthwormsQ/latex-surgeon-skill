# LaTeX 写作与编译 Skill 交付说明

本目录是挑战 **product-arena-07-865de7e4（写作 13｜LaTeX 写作与编译）** 的提交包。核心交付物是 `SKILL.md`，可驱动的工具是 `scripts/latex_surgeon.py`，其余目录是可选的参考资料、合成示例和本地自检。

## 交付思路

1. **先把任务契约放在第一位**：`case.json` 的 `output_contract`、输入/输出/工作目录、引擎和命名优先于 Skill 默认约定；`task.md` 的硬性约束优先于模板默认值。
2. **编译器是最终裁判**：`build` 真实调用 pdflatex/xelatex/lualatex，自动处理 BibTeX/Biber 和必要的重跑，返回结构化错误、未解析引用/文献键、PDF 新鲜度和退出码，而不是只做静态“看起来能编译”的判断。
3. **先修根因，再迭代**：错误按类别和文件:行号输出；每轮只改一组相关错误，避免把级联报错一起改坏。
4. **事实可追溯**：不编造作者、数据、结论或文献；改动登记在 `changes`，缺失写入 `uncertainty`，来源写入 `sources`。
5. **交付前有门禁**：`verify` 依次执行真实编译、静态检查和 `result.json` 契约检查；脚本不联网、不上传用户内容。

## 目录结构

```text
submission/
├── SKILL.md                       # 运行时入口（YAML frontmatter + 工作流）
├── SUBMISSION.md                  # 本说明（不参与运行时）
├── scripts/
│   ├── latex_surgeon.py           # 标准库 Python 工具，仅依赖本机 TeX
│   └── package_check.py           # 提交包静态自检（开发自检用）
├── references/
│   ├── workflow.md                # 契约、工作区、预算、交付与打包
│   ├── latex-checks.md            # 写作/公式/表格/引用/文献/版面检查
│   ├── troubleshooting.md         # 编译错误分类到最小修复
│   └── provenance.md              # result.json、来源与不确定性
├── examples/
│   ├── demo_project/              # 合成 LaTeX 项目（非真实论文）
│   ├── demo_input/                # 合成输入契约
│   ├── demo_result.json           # 合成 result.json
│   └── README.md
└── tests/
    ├── fixtures/                  # broken / lint_bad / cjk 自测输入
    └── run_smoke.py               # 端到端回归自检（需要本机 TeX）
```

## 运行时契约

- 评测时 Skill 目录通常被安装为 `/skills/weekly-skill`；运行时命令都通过 `SKILL_DIR` 指向它，不依赖当前工作目录。
- 输入目录为 `/input`：先完整阅读 `/input/case.json` 和 `/input/task.md`；`/input` 只读，不修改。
- 工作目录为 `/app/work`，项目副本在 `/app/work/project`；报告放在 `/app/work/.latex_surgeon/`，避免进入交付目录。
- 输出目录为 `/app/output`：按契约放置最终可编辑源和 `result.json`；字段至少覆盖 `case_id`、`status`、`summary`、`deliverables`、`sources`、`changes`、`uncertainty`、`validation`，契约另有字段时按契约增补。
- `result.json` 的 `status` 只能为 `completed`、`partial`、`failed`；脚本生成的 `in_progress` 只是骨架，正式提交前必须改为真实终态。
- 任务执行预算：每例约 64 次请求、900 秒；Skill 的默认 build 最多 5 轮，鼓励一次只改一组根因，避免把预算耗在重复编译上。

最小使用路径：

```bash
python3 "$SKILL_DIR/scripts/latex_surgeon.py" doctor
python3 "$SKILL_DIR/scripts/latex_surgeon.py" intake --input /input --work /app/work
python3 "$SKILL_DIR/scripts/latex_surgeon.py" inspect --project /app/work/project --main main.tex
python3 "$SKILL_DIR/scripts/latex_surgeon.py" build --project /app/work/project --main main.tex --engine auto --report /app/work/.latex_surgeon/build_report.json
python3 "$SKILL_DIR/scripts/latex_surgeon.py" lint --project /app/work/project --main main.tex --report /app/work/.latex_surgeon/lint_report.json
python3 "$SKILL_DIR/scripts/latex_surgeon.py" scaffold --input /input --out /app/output/result.json --project /app/work/project
python3 "$SKILL_DIR/scripts/latex_surgeon.py" verify --project /app/work/project --input /input --result /app/output/result.json --report /app/work/.latex_surgeon/verify_report.json
```

## 本地自测结果

测试环境：Windows 工作区；Python 3.14.6（`D:\Develop\Anaconda\python.exe`）；TeX Live 2026，含 pdflatex/xelatex/lualatex/bibtex/biber/latexmk/kpsewhich。以下结果均为本地合成样例自测，**不是**正式评测成绩。

- `scripts/package_check.py`：通过静态包检查（文件数、总大小、单文件大小、文本编码、禁用生成物、frontmatter、必需文件），提交包在 50 文件 / 500 KB 单文件 / 2 MB 总量限制内。
- `tests/run_smoke.py`：全部通过。覆盖 doctor、合成 demo 的 inspect/lint/build/verify、broken fixture 的真实编译错误分类、lint_bad fixture 的结构错误、CJK 夹具的 xelatex 推荐与真实构建，以及最终 package_check。
- 合成 demo（`examples/demo_project`）：真实 LaTeX 构建 `success=true`、`clean=true`，`verify` 通过。
- broken fixture：真实构建返回 2，错误被归一化为 `main.tex:16` 未定义命令、`main.tex:19` 缺失图片资源、`main.tex:29` 表格列对齐；未解析文献键也被报告。
- 对照基线：对同一个干净 demo 项目只运行一次 pdflatex 时，进程退出码为 0、TeX 错误为 0，但仍有 3 个未解析交叉引用、1 个未解析文献键和 8 类警告。这正是 Skill 使用多轮构建与结构化检查而非“退出码 0 即完成”的原因。

本地复验命令（在 `submission` 目录执行）：

```bash
python scripts/package_check.py
python tests/run_smoke.py
```

`tests/run_smoke.py` 只在临时工作目录写文件，并在结束时清理；`package_check.py` 会拒绝 `.aux/.log/.pdf/...` 等生成物和 `__pycache__`，提交前请保持提交目录干净。

## 好任务 / 好作品 / 好效果对照

- **好任务**：选择真实的 LaTeX 写作与编译场景：既要遵守输入契约和不可编造事实，又要让文稿真正通过编译与文献解析；Skill 把“任务理解—编辑—编译—契约输出”串成可执行步骤，并给出明确的边界与阻塞处理。
- **好作品**：入口 SKILL.md 精炼但可操作，参考文档分工明确；核心脚本只依赖 Python 标准库和本机 TeX，输出结构化 JSON，有稳定退出码、变化历史、错误分类、引擎自动选择和离线约束；附带合成示例、测试夹具、回归自检与提交包检查。
- **好效果**：本地对照显示，原始的单次 pdflatex 方案虽然退出码为 0，却留下 3 个未解析交叉引用、1 个未解析文献键和 8 类警告；本 Skill 的 `build` 会继续多轮收敛并把这些缺口显式报告。CJK 夹具能自动推荐并真实运行 xelatex；杂乱 TeX 日志被归一为可定位的修复建议；最终 `verify` 把真实编译、静态检查、结果契约绑定为交付门禁。

## 已知边界与待确认事项

- 未进行官方 3 个固定评测用例的运行，也没有官方评分；上述数字全部来自本地合成测试。
- 本机 Python 3.14.6 的 `tempfile.mkdtemp` 在 DSH 沙箱下创建的子目录无法继续创建子目录，因此自测脚本使用 `os.makedirs` 显式创建工作目录；这是本地测试实现细节，不是 Skill 运行时依赖。
- Skill 运行不联网，不安装 TeX 宏包；缺引擎、缺关键宏包或字体时按 SKILL.md 的边界处理，用 `partial`/`failed` 和 `uncertainty` 如实记录。
- PDF 视觉审阅依赖评测环境是否提供 pdftotext/pdftoppm 等工具；没有时使用 `inspect`/`lint`/结构化日志和可获得的 TeX 日志，不伪造视觉检查结果。

## AI 声明

本仓库的 AI 使用说明见 [AI_DISCLOSURE.md](AI_DISCLOSURE.md)。
