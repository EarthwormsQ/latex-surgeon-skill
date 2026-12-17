#!/usr/bin/env python3
"""Check the latex-surgeon Skill submission package before upload.

Checks: required files, SKILL.md frontmatter, UTF-8 text-only content, no symlinks,
file count/size limits, and common build artifacts that should not be shipped.

Usage: python3 scripts/package_check.py [--root DIR] [--json]
Exit code 0 if no errors, 2 otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List

MAX_FILES = 50
MAX_FILE_BYTES = 500_000
MAX_TOTAL_BYTES = 2_000_000

REQUIRED = [
    "SKILL.md",
    "scripts/latex_surgeon.py",
    "references/workflow.md",
    "references/latex-checks.md",
    "references/troubleshooting.md",
    "references/provenance.md",
]

FORBIDDEN_DIR_NAMES = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".latex_surgeon", ".venv", "venv", "node_modules"}
TRANSIENT_SUFFIXES = (
    ".pyc", ".pyo", ".aux", ".log", ".out", ".toc", ".lof", ".lot", ".fls",
    ".fdb_latexmk", ".synctex.gz", ".xdv", ".blg", ".bcf", ".run.xml",
    ".pdf", ".dvi", ".ps", ".eps", ".png", ".jpg", ".jpeg", ".gif", ".zip",
    ".bbl", ".nav", ".snm",
)
TRANSIENT_NAMES = {"_tmp_result.json", ".DS_Store", "Thumbs.db"}


def read_frontmatter(text: str) -> Dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fm: Dict[str, str] = {}
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in " \t":
            continue  # nested YAML, not needed here
        if ":" in line:
            key, value = line.split(":", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            fm[key.strip()] = value
    return fm


def check(root: Path) -> Dict[str, object]:
    errors: List[str] = []
    warnings: List[str] = []
    if not root.exists() or not root.is_dir():
        return {"ok": False, "root": str(root), "errors": ["root is not a directory"], "warnings": []}
    if root.is_symlink():
        errors.append("root must not be a symlink")

    files: List[Dict[str, object]] = []
    total = 0
    max_size = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for d in list(dirnames):
            p = Path(dirpath) / d
            if p.is_symlink():
                errors.append("symlink directory not allowed: %s" % p.relative_to(root))
            if d in FORBIDDEN_DIR_NAMES:
                errors.append("generated/cache directory not allowed: %s" % p.relative_to(root))
                dirnames.remove(d)
        for fn in filenames:
            p = Path(dirpath) / fn
            r = p.relative_to(root).as_posix()
            if p.is_symlink():
                errors.append("symlink file not allowed: %s" % r)
                continue
            try:
                size = p.stat().st_size
            except OSError as exc:
                errors.append("cannot stat %s: %s" % (r, exc))
                continue
            files.append({"path": r, "bytes": size})
            total += size
            max_size = max(max_size, size)
            if size > MAX_FILE_BYTES:
                errors.append("file exceeds 500 KB: %s (%d bytes)" % (r, size))
            base = fn.lower()
            if base in {n.lower() for n in TRANSIENT_NAMES}:
                errors.append("transient/generated file should not be shipped: %s" % r)
            if base.endswith(tuple(s.lower() for s in TRANSIENT_SUFFIXES)):
                errors.append("generated/binary artifact should not be shipped: %s" % r)
            data = b""
            try:
                data = p.read_bytes()
            except OSError as exc:
                errors.append("cannot read %s: %s" % (r, exc))
                continue
            if b"\x00" in data:
                errors.append("binary file (NUL bytes) not allowed: %s" % r)
                continue
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as exc:
                errors.append("not valid UTF-8 text: %s (%s)" % (r, exc))

    files.sort(key=lambda x: str(x["path"]))
    if len(files) > MAX_FILES:
        errors.append("file count %d exceeds %d" % (len(files), MAX_FILES))
    if total > MAX_TOTAL_BYTES:
        errors.append("total size %d exceeds 2 MB (%d)" % (total, MAX_TOTAL_BYTES))

    rels = {f["path"] for f in files}
    for req in REQUIRED:
        if req not in rels:
            errors.append("required file missing: %s" % req)

    skill = root / "SKILL.md"
    if skill.exists():
        try:
            fm = read_frontmatter(skill.read_text(encoding="utf-8"))
        except Exception as exc:
            fm = {}
            errors.append("cannot parse SKILL.md: %s" % exc)
        if not fm:
            errors.append("SKILL.md must start with YAML frontmatter (--- ... ---)")
        else:
            if not fm.get("name"):
                errors.append("SKILL.md frontmatter missing name")
            elif not all(c.isalnum() or c in "-_" for c in fm["name"]):
                warnings.append("SKILL.md name contains unusual characters: %r" % fm["name"])
            if not fm.get("description"):
                errors.append("SKILL.md frontmatter missing description")
            elif len(fm["description"]) < 30:
                warnings.append("SKILL.md description looks very short")
            if fm.get("name") and fm["name"] != "latex-surgeon":
                warnings.append("SKILL.md name is %r (expected latex-surgeon)" % fm["name"])
        text = skill.read_text(encoding="utf-8", errors="replace")
        for ref in ("references/workflow.md", "references/latex-checks.md", "references/troubleshooting.md", "references/provenance.md"):
            if ref not in text:
                warnings.append("SKILL.md does not mention %s" % ref)
        if "## " not in text:
            warnings.append("SKILL.md has no level-2 sections")

    return {
        "ok": len(errors) == 0,
        "root": str(root.resolve()),
        "file_count": len(files),
        "limits": {"files": MAX_FILES, "file_bytes": MAX_FILE_BYTES, "total_bytes": MAX_TOTAL_BYTES},
        "total_bytes": total,
        "max_file_bytes": max_size,
        "required_files_ok": all(r in rels for r in REQUIRED),
        "files": files,
        "errors": errors,
        "warnings": warnings,
        "frontmatter": read_frontmatter(skill.read_text(encoding="utf-8")) if skill.exists() else None,
    }


def main(argv: List[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Check latex-surgeon skill package")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true", help="print full JSON (default: compact + file list)")
    args = ap.parse_args(argv)
    res = check(Path(args.root).resolve())
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("root: %s" % res["root"])
        print("files: %s / %s, total: %s / %s bytes, max: %s / %s bytes" % (res.get("file_count"), MAX_FILES, res.get("total_bytes"), MAX_TOTAL_BYTES, res.get("max_file_bytes"), MAX_FILE_BYTES))
        for f in res.get("files", []):
            print("  %8d  %s" % (f["bytes"], f["path"]))
        print("errors (%d):" % len(res["errors"]))
        for e in res["errors"]:
            print("  - " + e)
        print("warnings (%d):" % len(res["warnings"]))
        for w in res["warnings"]:
            print("  - " + w)
        print("OK" if res["ok"] else "FAILED")
    return 0 if res["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
