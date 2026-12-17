# 示例说明（合成数据，非评测样例）

本目录是 `latex-surgeon` Skill 的**自造演示用例**，用于展示输入、工作流和 `result.json` 契约如何衔接。它不是挑战题目的官方测试用例，也不包含任何真实论文、真实作者信息或评测答案。

## 文件

- `demo_project/main.tex`：合成的小型 article 文档，含一个公式、一个三列表格、交叉引用与一条 BibTeX 引用。文件头注释已标明 `Illustrative example`。
- `demo_project/refs.bib`：合成参考文献条目（Knuth 1984，真实出版的示例条目，仅用于演示引用解析）。
- `demo_input/case.json`：示例任务描述与输出契约（`deliverables`、`summary`、`sources`、`uncertainty`）。
- `demo_result.json`：与示例契约对应的结果样例，`example_only: true`，`status: completed`。

## 演示流程（在 Linux/评测环境中；Windows 下把路径换成实际路径）

```bash
SKILL_DIR=/skills/weekly-skill
WORK=/tmp/latex_surgeon_demo
rm -rf "$WORK"; mkdir -p "$WORK"
cp -a examples/demo_project "$WORK/project"
cp -a examples/demo_input "$WORK/input"

python3 "$SKILL_DIR/scripts/latex_surgeon.py" doctor
python3 "$SKILL_DIR/scripts/latex_surgeon.py" inspect \
  --project "$WORK/project" --report "$WORK/.latex_surgeon/inspect.json"
python3 "$SKILL_DIR/scripts/latex_surgeon.py" build \
  --project "$WORK/project" --max-runs 5 \
  --report "$WORK/.latex_surgeon/build_report.json"
python3 "$SKILL_DIR/scripts/latex_surgeon.py" lint \
  --project "$WORK/project" --report "$WORK/.latex_surgeon/lint_report.json"
python3 "$SKILL_DIR/scripts/latex_surgeon.py" scaffold \
  --input "$WORK/input" --out "$WORK/result.json" --project "$WORK/project"
# 用 examples/demo_result.json 的字段补全 result.json，然后：
python3 "$SKILL_DIR/scripts/latex_surgeon.py" verify \
  --project "$WORK/project" --input "$WORK/input" --result "$WORK/result.json" \
  --report "$WORK/.latex_surgeon/verify_report.json"
```

`demo_project` 从干净目录构建时，第一轮生成 aux、运行 BibTeX，随后一到两轮收敛；已有正确 aux/bbl 时 `runs` 会较少（通常为 1）。`verify` 成功后 `result.json` 的 `validation` 按实际运行结果填写。

## 与真实评测的区别

- 真实评测的 `/input/case.json` 更复杂，`output_contract` 字段名/路径可能不同；始终以实际 `case.json` 和 `task.md` 为准，不要照搬本示例的字段名。
- 真实案例可能包含模板目录、模板 `.cls`/`.sty`、图片、中文、多个子文件、BibTeX 或 biblatex 后端；按 `references/` 的清单处理。
- 本示例中的 `sources`/`changes` 是演示用合成记录，不应复制进真实答案。

## 本地验证

仓库根目录的 `tests/run_smoke.py` 会在临时目录对示例和错误夹具执行 smoke test（需要本机 TeX 引擎）。它不是 Skill 的一部分运行时依赖，只用于交付前自检。
