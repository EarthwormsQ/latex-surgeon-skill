#!/usr/bin/env python3
"""Local smoke tests for the latex-surgeon Skill (not a runtime dependency).

Run:  python3 tests/run_smoke.py
Needs a working TeX installation for the build checks; static checks still run
without one.  All work happens in a temporary directory copied from fixtures.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
SURGEON = ROOT / "scripts" / "latex_surgeon.py"
PACKAGE_CHECK = ROOT / "scripts" / "package_check.py"
IGNORE = shutil.ignore_patterns(
    ".latex_surgeon", "__pycache__", "*.aux", "*.log", "*.out", "*.toc", "*.lof", "*.lot",
    "*.pdf", "*.bbl", "*.blg", "*.fls", "*.fdb_latexmk", "*.synctex.gz", "*.xdv",
    "*.bcf", "*.run.xml", "*.pyc", "*.nav", "*.snm", "_tmp_result.json",
)


def run(cmd: List[str], cwd: Optional[Path] = None) -> Tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, encoding="utf-8", errors="replace", capture_output=True)
    return proc.returncode, proc.stdout, proc.stderr


def surge(*args: str) -> Tuple[int, dict, str]:
    rc, out, err = run([sys.executable, str(SURGEON), *args])
    try:
        data = json.loads(out)
    except Exception:
        data = {}
    return rc, data, out + err


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def copy_project(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, ignore=IGNORE)


def make_work_root() -> Path:
    """Prefer the writable workspace next to the submission over an inherited TEMP."""
    for base in (ROOT.parent, Path(tempfile.gettempdir())):
        for _ in range(10):
            candidate = base / (".latex_surgeon_smoke_" + uuid.uuid4().hex[:10])
            try:
                os.makedirs(candidate)
                return candidate
            except FileExistsError:
                continue
            except OSError:
                break
    raise RuntimeError("cannot create a temporary work directory")


def expect_categories(items: List[dict], expected: List[str], msg: str) -> None:
    cats = [str(i.get("category")) for i in items]
    for e in expected:
        require(e in cats, "%s (found categories: %s)" % (msg, sorted(set(cats))))


def main() -> int:
    if not SURGEON.exists():
        print("FAIL: script missing:", SURGEON)
        return 2
    tmp = make_work_root()
    failures = 0
    try:
        print("workdir:", tmp)
        rc, doc, raw = surge("doctor")
        require(rc in (0, 4), "doctor returns documented exit code (rc=%s)" % rc)
        engines = [k for k, v in (doc.get("engines") or {}).items() if v.get("path")]
        print("  engines:", engines)

        # --- demo project: inspect/lint/build/verify ---
        demo = tmp / "demo_project"
        copy_project(ROOT / "examples" / "demo_project", demo)
        demo_in = tmp / "demo_input"
        copy_project(ROOT / "examples" / "demo_input", demo_in)
        rc, info, raw = surge("inspect", "--project", str(demo))
        require(rc == 0 and info.get("main_file") == "main.tex", "demo inspect finds main.tex")
        require(info.get("engine", {}).get("recommended") in {"pdflatex", "xelatex", "lualatex"}, "demo inspect recommends a real engine")
        rc, ls, raw = surge("lint", "--project", str(demo), "--report", str(tmp / "demo_lint.json"))
        require(rc == 0 and ls.get("error_count") == 0, "demo lint clean")

        demo_result = ROOT / "examples" / "demo_result.json"
        rc, chk, raw = surge("result-check", "--input", str(demo_in), "--result", str(demo_result))
        require(rc == 0 and chk.get("ok") is True, "demo result.json satisfies the example contract")

        if engines:
            rc, b, raw = surge("build", "--project", str(demo), "--max-runs", "5", "--timeout", "180", "--report", str(tmp / "demo_build.json"))
            require(rc == 0 and b.get("success") is True and b.get("clean") is True, "demo builds cleanly with real TeX")
            rc, v, raw = surge("verify", "--project", str(demo), "--input", str(demo_in), "--result", str(demo_result), "--report", str(tmp / "demo_verify.json"))
            require(rc == 0 and v.get("ok") is True and v.get("lint_ok") is True and v.get("contract_ok") is True, "demo verify passes build+lint+contract")
        else:
            print("  SKIP build/verify: no TeX engine on PATH")

        # --- schema / in_progress behavior ---
        scaffold_out = tmp / "scaffold_result.json"
        rc, sc, raw = surge("scaffold", "--input", str(demo_in), "--out", str(scaffold_out), "--project", str(demo))
        require(rc == 0 and sc.get("case_id") == "demo-example", "scaffold detects demo case_id")
        rc, chk2, raw = surge("result-check", "--input", str(demo_in), "--result", str(scaffold_out))
        require(rc != 0 and any("in_progress" in e for e in chk2.get("errors", [])), "scaffold result is rejected until status is finalized")

        # --- broken fixture: error classification, lint warnings ---
        broken = tmp / "broken"
        copy_project(ROOT / "tests" / "fixtures" / "broken", broken)
        rc, lint_b, raw = surge("lint", "--project", str(broken))
        require(rc != 0 and lint_b.get("error_count", 0) >= 1, "broken fixture lint reports errors")
        require(any(i.get("category") == "missing_graphics" for i in lint_b.get("errors", [])), "lint detects missing_graphics")
        require(any(i.get("category") == "table_column_mismatch" for i in lint_b.get("warnings", [])), "lint detects table_column_mismatch")
        if engines:
            rc, b2, raw = surge("build", "--project", str(broken), "--max-runs", "2", "--timeout", "180", "--report", str(tmp / "broken_build.json"))
            require(rc == 2 and b2.get("success") is False, "broken fixture build fails with exit 2")
            errs = b2.get("errors", [])
            expect_categories(errs, ["undefined_command", "missing_asset", "table_alignment"], "build classifies the broken fixture errors")
            require(all(not str(e.get("file", "")).startswith("./") for e in errs), "error file paths are normalized")
            require(b2.get("unresolved_citations") == ["knuth1984"] or "knuth1984" in (b2.get("unresolved_citations") or []), "broken fixture reports unresolved citation")
        else:
            print("  SKIP broken build: no TeX engine")

        # --- static lint fixture (no TeX needed) ---
        lb = tmp / "lint_bad"
        copy_project(ROOT / "tests" / "fixtures" / "lint_bad", lb)
        rc, lbr, raw = surge("lint", "--project", str(lb))
        require(rc != 0 and lbr.get("error_count") == 8, "lint_bad reports its 8 static errors")
        expect_categories(lbr.get("errors", []), ["brace_unbalanced", "math_unbalanced", "environment_unbalanced", "duplicate_label", "undefined_reference", "missing_input_file"], "lint_bad covers structural error categories")
        expect_categories(lbr.get("warnings", []), ["table_column_mismatch", "citation_without_bib"], "lint_bad covers table/citation warnings")

        # --- CJK fixture: engine recommendation and compile when xelatex present ---
        cjk = tmp / "cjk"
        copy_project(ROOT / "tests" / "fixtures" / "cjk", cjk)
        rc, ci, raw = surge("inspect", "--project", str(cjk))
        require(rc == 0 and ci.get("engine", {}).get("recommended") == "xelatex", "CJK fixture recommends xelatex")
        if "xelatex" in engines:
            rc, cb, raw = surge("build", "--project", str(cjk), "--max-runs", "5", "--timeout", "180", "--report", str(tmp / "cjk_build.json"))
            require(rc == 0 and cb.get("success") is True and cb.get("clean") is True, "CJK fixture builds cleanly with xelatex")
        else:
            print("  SKIP CJK build: xelatex not on PATH")

        # --- package self-check (only meaningful after generated files are absent) ---
        rc, pcout, raw = run([sys.executable, str(PACKAGE_CHECK), "--json"])
        try:
            pc = json.loads(pcout)
        except Exception:
            pc = {"ok": False, "errors": ["package_check did not return JSON: " + pcout[:300]]}
        require(rc == 0 and pc.get("ok") is True, "package_check passes (files=%s, errors=%s)" % (pc.get("file_count"), pc.get("errors")))
    except AssertionError as exc:
        failures += 1
        print("FAIL:", exc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if failures:
        print("SMOKE FAILED")
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
