#!/usr/bin/env python3
"""latex_surgeon.py - deterministic checks and builds for LaTeX authoring tasks.

Stdlib only. Run `python3 latex_surgeon.py <command> -h` for options.

Commands:
  doctor        Show available TeX tools and versions.
  intake        Summarise /input (case.json, task.md, TeX project) without changes.
  inspect       Detect main file, engine, template signals, packages, children, bibs, graphics.
  build         Compile with convergence loop (bibtex/biber aware), parse log, record manifest.
  lint          Static checks: structure, citations, references, tables, math, graphics, placeholders.
  verify        build + lint + result.json contract check, one report.
  result-check  Check result.json against case.json output_contract (heuristic).
  scaffold      Create an empty result.json skeleton with case_id / contract fields.
  diff          Unified diff between a pristine baseline and the edited project.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:  # keep stdout UTF-8 on Windows consoles where possible
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SURGEON_DIR = ".latex_surgeon"
ENGINE_NAMES = ("xelatex", "lualatex", "pdflatex")
TEXT_EXTS = {".tex", ".ltx", ".bib", ".cls", ".sty", ".bst", ".md", ".txt", ".yaml", ".yml", ".json", ".csv", ".bbl", ".cbx", ".bbx", ".lbx", ".cfg", ".def"}
GENERATED_EXTS = {".aux", ".log", ".out", ".toc", ".lof", ".lot", ".fls", ".fdb_latexmk", ".synctex.gz", ".pdf", ".xdv", ".dvi", ".blg", ".bcf", ".run.xml", ".nav", ".snm", ".vrb", ".idx", ".ilg", ".ind", ".glo", ".glg", ".gls", ".bbl", ".brf", ".loa", ".lol", ".listing", ".dep", ".dpth", ".md5", ".bfh", ".pyg", ".pygtex", ".w18", ".wrt"}
CITE_COMMANDS = (
    "cite", "citep", "citet", "citealp", "citealt", "citeauthor", "citeyear", "citeyearpar",
    "Citep", "Citet", "Citealp", "Citealt", "Citeauthor", "Citeyear", "nocite",
    "parencite", "Parencite", "textcite", "Textcite", "autocite", "Autocite",
    "footcite", "Footcite", "smartcite", "supercite", "fullcite", "footfullcite",
    "autoparencite", "citeA", "citeNP", "citeN", "shortcite", "shortciteA", "shortciteN",
)
REF_COMMANDS = (
    "ref", "eqref", "pageref", "autoref", "Autoref", "nameref", "Nameref", "vref", "Vref",
    "cref", "Cref", "cpageref", "Cpageref", "namecref", "labelcref", "lcnamecref",
)


# --------------------------------------------------------------------------- utils

def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, UnicodeError):
        try:
            return path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, UnicodeError):
            return path.read_text(encoding="latin-1", errors="replace")


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(path))


def sha256_file(path: Path) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def which(name: str) -> Optional[str]:
    return shutil.which(name)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def rel(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve())).replace("\\", "/")
    except Exception:
        return str(path)


def tail_lines(text: str, n: int) -> List[str]:
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    return lines[-n:]


def run_cmd(cmd: List[str], cwd: Optional[Path] = None, timeout: Optional[int] = None) -> Dict[str, Any]:
    started = time.time()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        out = proc.stdout.decode("utf-8", errors="replace")
        return {"cmd": cmd, "returncode": proc.returncode, "output": out, "timed_out": False, "seconds": round(time.time() - started, 2)}
    except FileNotFoundError:
        return {"cmd": cmd, "returncode": 127, "output": "", "error": "command not found: " + str(cmd[0]), "timed_out": False, "seconds": round(time.time() - started, 2)}
    except subprocess.TimeoutExpired as exc:
        raw = exc.stdout or b""
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        return {"cmd": cmd, "returncode": -9, "output": raw, "timed_out": True, "error": "timed out after %ss" % timeout, "seconds": round(time.time() - started, 2)}
    except OSError as exc:
        return {"cmd": cmd, "returncode": 126, "output": "", "error": str(exc), "timed_out": False, "seconds": round(time.time() - started, 2)}


def tool_version(name: str) -> Optional[str]:
    path = which(name)
    if not path:
        return None
    res = run_cmd([path, "--version"], timeout=20)
    lines = [ln.strip() for ln in res.get("output", "").splitlines() if ln.strip()]
    return lines[0][:200] if lines else "present"


# --------------------------------------------------------------------------- source helpers

def iter_project_files(project: Path, exts: Optional[Iterable[str]] = None) -> List[Path]:
    exts = set(exts) if exts else None
    found: List[Path] = []
    skip_dirs = {".git", ".hg", ".svn", "node_modules", SURGEON_DIR, "__pycache__", ".venv", "venv"}
    for root, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs)
        for name in sorted(files):
            p = Path(root) / name
            if exts is None or p.suffix.lower() in exts:
                found.append(p)
    return found


def strip_comments(text: str) -> str:
    out_lines = []
    for line in text.splitlines():
        cut = len(line)
        bs = 0
        for i, ch in enumerate(line):
            if ch == "\\":
                bs += 1
            elif ch == "%":
                if bs % 2 == 0:
                    cut = i
                    break
                bs = 0
            else:
                bs = 0
        out_lines.append(line[:cut])
    return "\n".join(out_lines) + ("\n" if text.endswith("\n") else "")


def _blank(match: "re.Match[str]") -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def sanitize(text: str) -> str:
    """Comments removed, verbatim-like content blanked; line numbers preserved."""
    t = strip_comments(text)
    patterns = [
        r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted|comment)\}.*?\\end\{\1\}",
        r"\\verb\*?([^\w\s])(.*?)\1",
    ]
    for pat in patterns:
        t = re.sub(pat, _blank, t, flags=re.S)
    return t


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def brace_groups_after(text: str, start: int) -> List[Tuple[str, int]]:
    """Return consecutive top-level {...} groups starting at/after start (skipping spaces)."""
    groups: List[Tuple[str, int]] = []
    i = start
    n = len(text)
    while i < n:
        while i < n and text[i] in " \t\r\n":
            i += 1
        if i < n and text[i] == "[":
            depth = 0
            j = i
            while j < n:
                if text[j] == "[" and (j == 0 or text[j - 1] != "\\"):
                    depth += 1
                elif text[j] == "]" and (j == 0 or text[j - 1] != "\\"):
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            i = j + 1
            continue
        if i < n and text[i] == "{":
            depth = 0
            j = i
            while j < n:
                if text[j] == "{" and (j == 0 or text[j - 1] != "\\"):
                    depth += 1
                elif text[j] == "}" and (j == 0 or text[j - 1] != "\\"):
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if j >= n:
                break
            groups.append((text[i + 1:j], i))
            i = j + 1
            continue
        break
    return groups


# --------------------------------------------------------------------------- inspect

def tex_files(project: Path) -> List[Path]:
    return sorted(iter_project_files(project, {".tex", ".ltx"}))


def select_main(project: Path, explicit: Optional[str] = None) -> Optional[Path]:
    if explicit:
        p = (project / explicit) if not Path(explicit).is_absolute() else Path(explicit)
        return p if p.exists() else None
    best = None
    best_score = -1
    for f in tex_files(project):
        text = read_text(f)
        clean = strip_comments(text)
        score = 0
        if re.search(r"\\documentclass\b", clean):
            score += 100
        if re.search(r"\\begin\s*\{document\}", clean):
            score += 100
        if "\\documentclass" in clean and "\\begin{document}" in clean:
            score += 50
        if f.stem.lower() in {"main", "paper", "manuscript", "article", "report", "thesis", "ms", "submission"}:
            score += 10
        if f.parent == project:
            score += 5
        if score > best_score:
            best_score = score
            best = f
    if best is None or best_score < 100:
        return None
    return best


def parse_docclass(text: str) -> Optional[Dict[str, Any]]:
    m = re.search(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}", strip_comments(text))
    if not m:
        return None
    return {"name": m.group(2).strip(), "options": [o.strip() for o in (m.group(1) or "").split(",") if o.strip()]}


def parse_packages(text: str) -> List[Dict[str, Any]]:
    clean = strip_comments(text)
    out = []
    for m in re.finditer(r"\\(?:usepackage|RequirePackage)\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}", clean):
        opts = [o.strip() for o in (m.group(1) or "").split(",") if o.strip()]
        for name in m.group(2).split(","):
            name = name.strip()
            if name:
                out.append({"name": name, "options": opts, "line": line_of(clean, m.start())})
    return out


def parse_children(main: Path, project: Path) -> List[Dict[str, Any]]:
    text = strip_comments(read_text(main))
    out = []
    pat = re.compile(r"\\(input|include|subfile|import|subimport)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}(?:\s*\{([^}]*)\})?")
    for m in pat.finditer(text):
        cmd, arg1, arg2 = m.group(1), m.group(2).strip(), (m.group(3) or "").strip()
        if cmd in ("import", "subimport") and arg2:
            base = main.parent / arg1
            child = base / arg2
        else:
            child = main.parent / arg1
        candidates = [child] if child.suffix else [child.with_suffix(".tex"), child]
        hit = next((c for c in candidates if c.exists()), None)
        out.append({
            "command": cmd, "raw": arg1 + (" / " + arg2 if arg2 else ""),
            "resolved": rel(hit, project) if hit else None,
            "exists": bool(hit), "line": line_of(text, m.start()),
        })
    return out


def parse_bib_files(main: Path, project: Path) -> List[Dict[str, Any]]:
    text = strip_comments(read_text(main))
    out = []
    for m in re.finditer(r"\\(bibliography|addbibresource|addglobalbib|addsectionbib)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", text):
        cmd = m.group(1)
        items = m.group(2).split(",") if cmd == "bibliography" else [m.group(2)]
        for raw in items:
            raw = raw.strip()
            if not raw or "#" in raw:
                if raw:
                    out.append({"command": cmd, "raw": raw, "resolved": None, "exists": None, "dynamic": True, "line": line_of(text, m.start())})
                continue
            p = main.parent / raw
            cands = [p] if p.suffix else [p.with_suffix(".bib"), p]
            hit = next((c for c in cands if c.exists()), None)
            out.append({"command": cmd, "raw": raw, "resolved": rel(hit, project) if hit else None, "exists": bool(hit), "line": line_of(text, m.start())})
    return out


def gather_tex_text(project: Path, main: Optional[Path]) -> Dict[str, str]:
    cache: Dict[str, str] = {}
    if main is None:
        return cache
    todo = [main]
    seen = set()
    while todo:
        f = todo.pop(0)
        key = str(f.resolve()) if f.exists() else str(f)
        if key in seen:
            continue
        seen.add(key)
        if not f.exists() or f.suffix.lower() not in {".tex", ".ltx"}:
            continue
        text = strip_comments(read_text(f))
        cache[rel(f, project)] = text
        for m in re.finditer(r"\\(input|include|subfile|import|subimport)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}(?:\s*\{([^}]*)\})?", text):
            cmd, a1, a2 = m.group(1), m.group(2).strip(), (m.group(3) or "").strip()
            child = (f.parent / a1 / a2) if cmd in ("import", "subimport") and a2 else (f.parent / a1)
            for cand in ([child] if child.suffix else [child.with_suffix(".tex"), child]):
                if cand.exists() and cand.suffix.lower() in {".tex", ".ltx"}:
                    todo.append(cand)
                    break
    return cache


def parse_graphicspaths(text: str) -> List[str]:
    clean = strip_comments(text)
    paths = []
    for m in re.finditer(r"\\graphicspath\s*\{((?:\s*\{[^}]*\})+)\s*\}", clean):
        paths.extend(re.findall(r"\{([^}]*)\}", m.group(1)))
    return [p.strip() for p in paths if p.strip()]


def parse_graphics(project: Path, main: Optional[Path], texts: Dict[str, str]) -> List[Dict[str, Any]]:
    out = []
    found = []
    raw_texts = texts if texts else ({rel(f, project): strip_comments(read_text(f)) for f in tex_files(project)} if main is None else texts)
    for relf, text in raw_texts.items():
        f = project / relf
        gp = parse_graphicspaths(text) + [""]
        for m in re.finditer(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", text):
            raw = m.group(1).strip()
            if not raw or "\\" in raw or "#" in raw:
                out.append({"file": relf, "line": line_of(text, m.start()), "raw": raw, "resolved": None, "exists": None, "dynamic": True})
                continue
            hit = None
            for base in [f.parent] + [f.parent / g for g in gp]:
                p = base / raw
                cands = [p] if p.suffix else [p.with_suffix(e) for e in (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps", ".svg")]
                for c in cands:
                    if c.exists():
                        hit = c
                        break
                if hit:
                    break
            exists = hit is not None
            out.append({"file": relf, "line": line_of(text, m.start()), "raw": raw, "resolved": rel(hit, project) if hit else None, "exists": exists})
            if exists:
                found.append(rel(hit, project))
    return out


def detect_engine(project: Path, main: Optional[Path], texts: Dict[str, str], packages: List[Dict[str, Any]], docclass: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    joined = "\n".join(texts.values()) if texts else (strip_comments(read_text(main)) if main else "")
    pkg_names = {p["name"] for p in packages}
    reasons: List[str] = []
    order: List[str] = []

    def add(engine: str, why: str) -> None:
        if engine not in order:
            order.append(engine)
        reasons.append(why)

    explicit = None
    raw_main = read_text(main) if main else joined
    for m in re.finditer(r"%!\s*(?:TeX|TEX)\s+(?:TS-)?program\s*=\s*(\w+)", raw_main):
        explicit = m.group(1).lower()
    rc = None
    for name in ("latexmkrc", ".latexmkrc"):
        p = project / name
        if p.exists():
            rtxt = read_text(p)
            for eng in ("xelatex", "lualatex", "pdflatex"):
                if eng in rtxt.lower():
                    rc = eng
    if explicit in ENGINE_NAMES:
        add(explicit, "magic comment %!TeX program = %s" % explicit)
    elif rc:
        add(rc, "latexmkrc references %s" % rc)

    cjk_pkgs = {"ctex", "xeCJK", "xeCJKfntef", "CJKutf8", "luatexja", "luatexja-fontspec", "fontspec", "polyglossia", "unicode-math"}
    if pkg_names & cjk_pkgs or (docclass and docclass["name"] in {"ctexart", "ctexrep", "ctexbook", "ctexbeamer"}):
        matched = set(pkg_names & cjk_pkgs)
        if docclass and docclass["name"] in {"ctexart", "ctexrep", "ctexbook", "ctexbeamer"}:
            matched.add(docclass["name"])
        add("xelatex", "CJK/font packages or class: " + ", ".join(sorted(matched)))
    if "luatexja" in pkg_names or re.search(r"\\directlua\b", joined):
        add("lualatex", "LuaTeX-specific content detected")
    cjk_chars = re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", joined)
    if cjk_chars and not ({"ctex", "xeCJK", "CJKutf8", "luatexja"} & pkg_names) and not (docclass and docclass["name"].startswith("ctex")):
        add("xelatex", "CJK characters in source without a CJK package")
        add("lualatex", "fallback engine for CJK characters")
    add("pdflatex", "default PDFLaTeX candidate")
    if "xelatex" not in order and (docclass and docclass["name"] not in {"ctexart", "ctexrep", "ctexbook"}):
        order.append("xelatex")
    if "lualatex" not in order:
        order.append("lualatex")
    available = {e: bool(which(e)) for e in ENGINE_NAMES}
    return {"recommended": order[0], "candidates": order, "available": available, "reasons": reasons}


def inspect_project(project: Path, main_explicit: Optional[str] = None) -> Dict[str, Any]:
    project = project.resolve()
    main = select_main(project, main_explicit)
    all_tex = tex_files(project)
    texts = gather_tex_text(project, main) if main else {}
    packages: List[Dict[str, Any]] = []
    docclass = None
    if main:
        main_text = read_text(main)
        docclass = parse_docclass(main_text)
        for relf, text in texts.items():
            for pkg in parse_packages(text):
                pkg["file"] = relf
                packages.append(pkg)
        if not packages:
            packages = parse_packages(main_text)
    children = parse_children(main, project) if main else []
    bibs = parse_bib_files(main, project) if main else []
    graphics = parse_graphics(project, main, texts)
    engine_info = detect_engine(project, main, texts, packages, docclass)
    main_text = strip_comments(read_text(main)) if main else ""
    signals = {
        "has_title": bool(re.search(r"\\title\b", main_text)),
        "has_author": bool(re.search(r"\\author\b", main_text)),
        "has_abstract": bool(re.search(r"\\begin\s*\{abstract\}", main_text)),
        "has_maketitle": bool(re.search(r"\\maketitle\b", main_text)),
        "has_keywords": bool(re.search(r"\\keywords\b|\\begin\s*\{keywords\}", main_text)),
        "has_bibliography_command": bool(re.search(r"\\(bibliography|printbibliography|addbibresource)\b", main_text)),
        "has_document_end": bool(re.search(r"\\end\s*\{document\}", main_text)),
    }
    local_templates = sorted(rel(p, project) for p in iter_project_files(project, {".cls", ".sty", ".bst", ".bbx", ".cbx", ".cfg"}))
    kpsewhich = which("kpsewhich")
    template_locations = {}
    if kpsewhich and docclass:
        res = run_cmd([kpsewhich, docclass["name"] + ".cls"], timeout=20)
        loc = res.get("output", "").strip().splitlines()
        template_locations["class_file"] = loc[0].strip() if loc and res.get("returncode") == 0 else None
    return {
        "project": str(project),
        "main_file": rel(main, project) if main else None,
        "all_tex_files": [rel(p, project) for p in all_tex],
        "engine": engine_info,
        "documentclass": docclass,
        "packages": packages,
        "child_files": children,
        "bib_files": bibs,
        "graphics": [g for g in graphics if g.get("exists") is not True or g.get("dynamic")],
        "graphics_count": len(graphics),
        "template_files": local_templates,
        "template_locations": template_locations,
        "signals": signals,
    }


# --------------------------------------------------------------------------- log parsing

FILENAME_RE = r"(?:[A-Za-z]:)?[^:\n]*\.(?:tex|ltx|sty|cls|bbl|aux|def|cfg|clo|fd|bib|ltx)"

CATEGORY_SUGGESTIONS = {
    "missing_package": "Install the missing package/class (tlmgr install <pkg>) or choose an installed template; do not replace a document class with article.",
    "missing_file": "The source references a file that is absent. Check spelling and relative path; list unresolved dependencies instead of inventing content.",
    "missing_asset": "A figure, input file or bibliography file is missing. Point to an existing file or mark the gap honestly.",
    "undefined_command": "Usually a typo or a missing \\usepackage. Check the command name and load the providing package before its first use.",
    "missing_environment": "Usually a missing \\usepackage{...} for the environment or a typo in the environment name.",
    "runaway_argument": "Balanced braces are broken or a command is missing its closing argument. Inspect the reported line and preceding macro definition.",
    "brace_or_argument": "Check unbalanced braces around the reported line; fix one root cause before rescanning.",
    "math_delimiter": "An inline/display math delimiter is missing or unbalanced. Pair $...$, \\(...\\) or \\[...\\] and check the reported line.",
    "math_syntax": "LaTeX math syntax error (alignment tab, superscript/subscript placement, missing argument). Fix the reported math expression.",
    "missing_font": "The requested font/glyph is unavailable. Use an installed font or switch engine (xelatex/lualatex) and record the dependency.",
    "encoding_engine": "Source encoding or Unicode character is unsupported. Use UTF-8 and xelatex/lualatex or add the correct inputenc/ctex setup.",
    "package_conflict": "Two packages/options conflict. Load options once, reorder package loading, or remove the duplicate package.",
    "package_option": "Unsupported package option or outdated package. Check the class documentation and package version.",
    "fatal": "The engine aborted. Read the first error above; the later errors are usually cascade effects.",
    "macro_or_context": "Fragile command used in a wrong context or a macro definition is malformed. Check the macro/environment around the reported line.",
    "layout_syntax": "A layout command is malformed (e.g. stray \\\\ or \\newline in a place that does not allow it).",
    "table_alignment": "A table row has more '&' cells than the column specification allows. Count the cells or merge with \\multicolumn, then rebuild.",
    "bibliography": "BibTeX/Biber could not resolve a citation/database. Check .bib keys, the bibliography command and the .blg log.",
    "engine_failed": "The engine returned nonzero without a parsed error. Inspect the saved raw log/stdout.",
    "latex_error": "Read the reported line and the surrounding source; fix the first error, then rebuild to avoid chasing cascades.",
}


def classify_error(message: str, context: str = "") -> Tuple[str, str]:
    low = (message + " " + context).lower()
    if "option clash" in low:
        return "package_conflict", CATEGORY_SUGGESTIONS["package_conflict"]
    if "alignment tab" in low:
        return "table_alignment", CATEGORY_SUGGESTIONS["table_alignment"]
    if "font" in low and ("not found" in low or "cannot be found" in low or "not loadable" in low or "not available" in low):
        return "missing_font", CATEGORY_SUGGESTIONS["missing_font"]
    if "encoding" in low or "unicode character" in low or "invalid utf-8" in low or "inputenc error" in low:
        return "encoding_engine", CATEGORY_SUGGESTIONS["encoding_engine"]
    if "not found" in low or "i can't find file" in low or "cannot find file" in low or "no file" in low:
        if ".sty" in low or ".cls" in low or ".clo" in low:
            return "missing_package", CATEGORY_SUGGESTIONS["missing_package"]
        if any(ext in low for ext in (".png", ".jpg", ".jpeg", ".pdf", ".eps", ".ps", ".svg", ".bib", ".tex", ".tikz", ".pgf")):
            return "missing_asset", CATEGORY_SUGGESTIONS["missing_asset"]
        return "missing_file", CATEGORY_SUGGESTIONS["missing_file"]
    if "undefined control sequence" in low:
        return "undefined_command", CATEGORY_SUGGESTIONS["undefined_command"]
    if "environment" in low and "undefined" in low:
        return "missing_environment", CATEGORY_SUGGESTIONS["missing_environment"]
    if "runaway argument" in low or "file ended while scanning" in low:
        return "runaway_argument", CATEGORY_SUGGESTIONS["runaway_argument"]
    if "missing $ inserted" in low or "extra }, or forgotten $" in low or "display math should end" in low or "math mode" in low or "double superscript" in low or "double subscript" in low or "misplaced alignment tab" in low or "missing number" in low or "limit controls must follow" in low or "bad mathchar" in low:
        return "math_syntax", CATEGORY_SUGGESTIONS["math_syntax"]
    if "missing } inserted" in low or "missing { inserted" in low or "extra }" in low or "argument of \\" in low and "has an extra" in low or "paragraph ended before" in low:
        return "brace_or_argument", CATEGORY_SUGGESTIONS["brace_or_argument"]
    if "unknown option" in low:
        return "package_option", CATEGORY_SUGGESTIONS["package_option"]
    if "fatal error" in low or "emergency stop" in low or "job aborted" in low:
        return "fatal", CATEGORY_SUGGESTIONS["fatal"]
    if "you can't use" in low or "forbidden control sequence" in low or "illegal parameter number" in low or "macro" in low and ("already defined" in low or "undefined" in low):
        return "macro_or_context", CATEGORY_SUGGESTIONS["macro_or_context"]
    if "no line here to end" in low or "misplaced" in low and "no line" in low:
        return "layout_syntax", CATEGORY_SUGGESTIONS["layout_syntax"]
    return "latex_error", CATEGORY_SUGGESTIONS["latex_error"]


def parse_tex_log(log_text: str, main_name: str, project: Path, base_dir: Optional[Path] = None) -> Dict[str, Any]:
    lines = log_text.splitlines()
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    ref_undef: List[str] = []
    cite_undef: List[str] = []
    multiply_labels: List[str] = []
    last_file = main_name
    file_open_re = re.compile(r"\((?P<f>(?:[A-Za-z]:)?[^\(\)\s]*\.(?:tex|ltx|sty|cls))")
    fl_error = re.compile(r"^(?P<file>" + FILENAME_RE + r"):(?P<line>\d+):\s*(?P<msg>.+)$")
    ctx_re = re.compile(r"^l\.(\d+)\s?(.*)$")

    def norm_file(f: Optional[str]) -> Optional[str]:
        if not f:
            return f
        s = str(f).strip().strip('"').replace("\\", "/")
        while s.startswith("./"):
            s = s[2:]
        p = Path(s)
        if not p.is_absolute() and base_dir is not None:
            p = base_dir / s
        try:
            return str(p.resolve().relative_to(project.resolve())).replace("\\", "/")
        except Exception:
            return s

    def add_error(file: str, line: Optional[int], msg: str, context: str = "", raw: str = "") -> None:
        cat, sug = classify_error(msg, context)
        errors.append({"file": norm_file(file), "line": line, "message": msg.strip()[:500], "context": context.strip()[:300], "category": cat, "suggestion": sug, "raw": raw[:800]})

    def add_warning(kind: str, message: str, **extra: Any) -> None:
        d = {"kind": kind, "message": message.strip()[:500]}
        d.update(extra)
        warnings.append(d)

    for i, raw in enumerate(lines):
        line = raw.rstrip("\r")
        for fo in file_open_re.finditer(line):
            cand = fo.group("f")
            if cand and not cand.startswith(("/", "\\")):
                last_file = cand.lstrip("./")
        m = fl_error.match(line)
        if m:
            file_s, ln, msg = m.group("file"), int(m.group("line")), m.group("msg").strip()
            ctx = ""
            for j in range(i + 1, min(i + 5, len(lines))):
                cm = ctx_re.match(lines[j].strip())
                if cm:
                    ctx = cm.group(2)
                    break
            add_error(file_s, ln, msg, ctx, raw)
            continue
        if line.startswith("! "):
            msg = line[2:].strip()
            ln = None
            ctx = ""
            for j in range(i + 1, min(i + 14, len(lines))):
                cm = ctx_re.match(lines[j].strip())
                if cm:
                    ln = int(cm.group(1))
                    ctx = cm.group(2)
                    break
            add_error(last_file, ln, msg, ctx, raw)
            continue
        # warnings
        matched_specific = False
        for pat, kind in (
            (r"LaTeX Warning: Reference [`']([^`']+)[`'] on page \d+ undefined", "undefined_reference"),
            (r"LaTeX Warning: Citation [`']([^`']+)[`'] on page \d+ undefined", "undefined_citation"),
            (r"Package \w+ Warning: Citation [`']([^`']+)[`'] on page \d+ undefined", "undefined_citation"),
            (r"Package natbib Warning: Citation [`']([^`']+)[`'] on page \d+ undefined", "undefined_citation"),
            (r"LaTeX Warning: Label [`']([^`']+)[`'] multiply defined", "multiply_defined_label"),
        ):
            wm = re.search(pat, line)
            if wm:
                key = wm.group(1)
                if kind == "undefined_reference":
                    ref_undef.append(key)
                elif kind == "undefined_citation":
                    cite_undef.append(key)
                elif kind == "multiply_defined_label":
                    multiply_labels.append(key)
                add_warning(kind, line.strip(), key=key)
                matched_specific = True
                break
        if line.startswith("LaTeX Warning:") and not matched_specific:
            add_warning("latex_warning", line.strip())
        om = re.match(r"Overfull \\([hv])box \(([^)]*)\) (.*)$", line)
        if om:
            loc = re.search(r"(?:at lines?|detected at line) (\d+)", om.group(3))
            add_warning("overfull_" + om.group(1) + "box", line.strip()[:400], amount=om.group(2), line_hint=int(loc.group(1)) if loc else None)
        um = re.match(r"Underfull \\([hv])box \(([^)]*)\) (.*)$", line)
        if um:
            loc = re.search(r"(?:at lines?|detected at line) (\d+)", um.group(3))
            add_warning("underfull_" + um.group(1) + "box", line.strip()[:400], amount=um.group(2), line_hint=int(loc.group(1)) if loc else None)
        if "Missing character: There is no " in line:
            add_warning("missing_glyph", line.strip())
        pm = re.match(r"Package (\S+) (Warning|Error): (.*)$", line)
        if pm and "Font Warning" not in line:
            msg = pm.group(3).strip()
            low = msg.lower()
            if any(x in low for x in ("undefined", "not found", "not loadable", "invalid", "missing")):
                add_warning("package_" + pm.group(2).lower(), "%s: %s" % (pm.group(1), msg))
        if line.startswith("LaTeX Font Warning:"):
            add_warning("font_warning", line.strip())
        if "There were undefined references" in line or "There were undefined citations" in line or "Citation(s) have been changed" in line or "Label(s) may have changed" in line or "Rerun to get" in line or "Please rerun" in line:
            # keep a short record; do not treat as fatal
            pass

    # dedupe errors/warnings while keeping order
    seen_e = set()
    dedup_e = []
    for e in errors:
        key = (e["file"], e["line"], e["message"])
        if key in seen_e:
            continue
        seen_e.add(key)
        dedup_e.append(e)
    seen_w = set()
    dedup_w = []
    for w in warnings:
        key = (w["kind"], w["message"], w.get("key"), w.get("line_hint"))
        if key in seen_w:
            continue
        seen_w.add(key)
        dedup_w.append(w)

    package_versions = {}
    for ln in lines:
        pm = re.match(r"Package: (\S+) (\S+)(?: (\S+))?", ln)
        if pm:
            package_versions[pm.group(1)] = pm.group(3) or pm.group(2)
        dm = re.match(r"Document Class: (\S+) (\S+)(?: (\S+))?", ln)
        if dm:
            package_versions["class:" + dm.group(1)] = dm.group(3) or dm.group(2)
    return {
        "errors": dedup_e,
        "warnings": dedup_w,
        "unresolved_references": sorted(set(ref_undef)),
        "unresolved_citations": sorted(set(cite_undef)),
        "multiply_defined_labels": sorted(set(multiply_labels)),
        "package_versions": package_versions,
        "warning_count": len(dedup_w),
    }


def needs_rerun(log_text: str) -> bool:
    patterns = (
        r"Rerun to get", r"Label\(s\) may have changed", r"There were undefined references",
        r"Citation\(s\) may have changed", r"Please rerun LaTeX", r"No file .*\.(?:toc|out|lof|lot)\.",
        r"Package rerunfilecheck Warning", r"Package biblatex Warning: Please \(re\)run",
        r"Please \(re\)run Biber", r"Rerun LaTeX", r"undefined on input line",
    )
    return any(re.search(p, log_text) for p in patterns)


def error_fingerprints(errors: List[Dict[str, Any]]) -> List[str]:
    fps = []
    for e in errors:
        fps.append("%s:%s:%s" % (e.get("file"), e.get("line"), e.get("message")))
    return fps


# --------------------------------------------------------------------------- build

def source_manifest(project: Path, main: Path) -> Dict[str, str]:
    files = []
    for p in iter_project_files(project):
        if p.suffix.lower() in GENERATED_EXTS:
            continue
        files.append(p)
    files.sort()
    out = {}
    for p in files[:500]:
        h = sha256_file(p)
        if h:
            out[rel(p, project)] = h
    return out


def run_bibliography(job: Path, project: Path, logs_dir: Path, run_tag: str, log_text: str = "", state: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Run biber (bcf) or bibtex (aux \\bibdata) if needed. Returns record or None."""
    state = state if state is not None else {}
    bcf = job.with_suffix(".bcf")
    aux = job.with_suffix(".aux")
    bbl = job.with_suffix(".bbl")
    if state.get("bib_tool_unavailable"):
        return None
    use_biber = bcf.exists()
    use_bibtex = False
    bibtex_pending_sig = None
    if use_biber:
        # Biber is only needed before a .bbl exists or when the engine asks for it.
        if bbl.exists() and not re.search(r"Please \(re\)run Biber|Please rerun Biber|Please \(re\)run biber", log_text):
            return None
    elif aux.exists():
        aux_text = read_text(aux)
        if "\\bibdata" in aux_text and ("\\citation" in aux_text or "\\bibstyle" in aux_text):
            sig_lines = re.findall(r"^\\(?:citation|bibdata|bibstyle)\{[^}]*\}\s*$", aux_text, flags=re.M)
            sig = sha256_text("\n".join(sorted(sig_lines)))
            if not bbl.exists():
                use_bibtex = True
            elif state.get("bibtex_sig") != sig:
                need = False
                if state.get("bibtex_sig") is None:
                    bbl_text = read_text(bbl)
                    bbl_keys = set(re.findall(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", bbl_text))
                    bbl_keys |= set(re.findall(r"\\entry\s*\{([^}]*)\}", bbl_text))
                    cited = set()
                    for cm in re.finditer(r"\\citation\{([^}]*)\}", aux_text):
                        cited |= {k.strip() for k in cm.group(1).split(",") if k.strip()}
                    need = bool(cited - bbl_keys)
                else:
                    need = True
                use_bibtex = need
            if use_bibtex:
                bibdata = ",".join(re.findall(r"\\bibdata\{([^}]*)\}", aux_text))
                names = [n.strip() for n in bibdata.split(",") if n.strip()]
                have_bib = any(
                    (job.parent / n).exists() or (job.parent / (n + ".bib")).exists() or (job.parent / n).with_suffix(".bib").exists()
                    for n in names
                ) if names else any(job.parent.glob("*.bib"))
                if not have_bib and bbl.exists():
                    state["bibtex_sig"] = sig
                    return None
                bibtex_pending_sig = sig
            else:
                # Existing .bbl already covers the citations in this aux.
                state["bibtex_sig"] = sig
    if use_biber:
        tool = which("biber") or which("biber.exe")
        if not tool:
            state["bib_tool_unavailable"] = True
            return {"tool": "biber", "returncode": 127, "messages": ["biber not found"], "missing_tool": True}
        res = run_cmd([tool, job.stem], cwd=job.parent, timeout=180)
    elif use_bibtex:
        tool = which("bibtex") or which("bibtex.exe")
        if not tool:
            state["bib_tool_unavailable"] = True
            return {"tool": "bibtex", "returncode": 127, "messages": ["bibtex not found"], "missing_tool": True}
        res = run_cmd([tool, job.stem], cwd=job.parent, timeout=120)
    else:
        return None
    if use_bibtex and bibtex_pending_sig is not None:
        state["bibtex_sig"] = bibtex_pending_sig
    out = res.get("output", "")
    (logs_dir / (run_tag + "_" + ("biber" if use_biber else "bibtex") + ".log")).write_text(out, encoding="utf-8")
    messages = []
    blg = job.with_suffix(".blg")
    if blg.exists():
        blg_text = read_text(blg)
        for ln in blg_text.splitlines():
            if re.search(r"(error message|warning--|i didn't find a database entry|couldn't open|error)", ln, re.I):
                messages.append(ln.strip()[:300])
        if res.get("returncode", 1) != 0:
            messages.extend(tail_lines(blg_text, 10))
    if res.get("returncode", 1) != 0:
        messages.extend(tail_lines(out, 10))
    # biber writes to stdout/stderr; surface fatal lines
    for ln in out.splitlines():
        if re.search(r"^(ERROR|FATAL|WARN)", ln):
            messages.append(ln.strip()[:300])
    return {"tool": "biber" if use_biber else "bibtex", "returncode": res.get("returncode"), "messages": list(dict.fromkeys(messages))[:30], "missing_tool": bool(res.get("returncode") == 127)}


def build_project(project: Path, main_explicit: Optional[str], engine: str, max_runs: int, timeout: int, report_path: Path, history_path: Optional[Path]) -> Dict[str, Any]:
    project = project.resolve()
    main = select_main(project, main_explicit)
    report: Dict[str, Any] = {"project": str(project), "started_at": now_iso()}
    if main is None:
        report.update({"success": False, "clean": False, "engine": None, "runs": 0, "errors": [{"file": None, "line": None, "message": "No main .tex file with \\documentclass and \\begin{document} was found.", "category": "no_main_file", "suggestion": "Pass --main relative/path.tex or inspect the project structure."}], "warnings": [], "unresolved_references": [], "unresolved_citations": []})
        write_json(report_path, report)
        return report
    info = inspect_project(project, main_explicit)
    eng = engine
    if engine == "auto":
        eng = next((c for c in info["engine"]["candidates"] if which(c)), info["engine"]["recommended"])
    if not which(eng):
        report.update({"success": False, "clean": False, "engine": eng, "runs": 0, "errors": [{"file": None, "line": None, "message": "TeX engine not found: %s" % eng, "category": "missing_tool", "suggestion": "Install TeX Live (or pass an available --engine) and rerun."}], "warnings": [], "unresolved_references": [], "unresolved_citations": [], "main_file": rel(main, project), "available_engines": {e: bool(which(e)) for e in ENGINE_NAMES}})
        write_json(report_path, report)
        return report

    logs_dir = report_path.parent / (report_path.stem + "_logs")
    logs_dir.mkdir(parents=True, exist_ok=True)
    main_name = main.name
    job = main
    log_file = job.with_suffix(".log")
    pdf_file = job.with_suffix(".pdf")
    start_ts = time.time()
    if pdf_file.exists():
        try:
            pdf_file.unlink()
        except OSError:
            pass
    cmd_base = [which(eng), "-interaction=nonstopmode", "-file-line-error", main_name]
    runs: List[Dict[str, Any]] = []
    bib_records: List[Dict[str, Any]] = []
    bib_state: Dict[str, Any] = {}
    final_parsed: Dict[str, Any] = {"errors": [], "warnings": [], "unresolved_references": [], "unresolved_citations": [], "multiply_defined_labels": [], "package_versions": {}, "warning_count": 0}
    prev_state = None
    rerun_hint = False
    for idx in range(1, max_runs + 1):
        res = run_cmd(cmd_base, cwd=job.parent, timeout=timeout)
        (logs_dir / ("run-%d.log" % idx)).write_text((res.get("output") or "")[:2_000_000], encoding="utf-8")
        run_rec = {"run": idx, "returncode": res.get("returncode"), "timed_out": res.get("timed_out"), "seconds": res.get("seconds")}
        if res.get("error"):
            run_rec["error"] = res["error"]
        log_text = read_text(log_file) if log_file.exists() else ""
        if log_text and idx == 1:
            (logs_dir / "run-1-tex.log").write_text(log_text[:2_000_000], encoding="utf-8")
        parsed_now = parse_tex_log(log_text, main_name, project, job.parent)
        bib_res = None
        # bibliography only when the engine produced aux/bcf and no fatal errors
        if not parsed_now["errors"]:
            bib_res = run_bibliography(job, project, logs_dir, "run-%d" % idx, log_text=log_text, state=bib_state)
            if bib_res:
                bib_records.append(bib_res)
        run_rec["bib"] = bib_res["tool"] if bib_res else None
        runs.append(run_rec)
        aux = job.with_suffix(".aux")
        bbl = job.with_suffix(".bbl")
        state = (
            sha256_file(aux) if aux.exists() else None,
            sha256_file(bbl) if bbl.exists() else None,
            tuple(parsed_now["unresolved_references"]),
            tuple(parsed_now["unresolved_citations"]),
        )
        # decide whether another pass is useful
        if parsed_now["errors"]:
            final_parsed = parsed_now
            break
        if res.get("timed_out") or res.get("returncode") not in (0,):
            final_parsed = parsed_now
            break
        final_parsed = parsed_now
        hint = needs_rerun(log_text)
        rerun_hint = hint
        need_more = hint or bool(bib_res) or bool(parsed_now["unresolved_references"]) or bool(parsed_now["unresolved_citations"])
        if not need_more:
            break
        if state == prev_state and not bib_res:
            # nothing changed and unresolved items remain: further passes will not help
            break
        prev_state = state
    # final log is the latest engine run's log
    log_text = read_text(log_file) if log_file.exists() else ""
    if log_text:
        (logs_dir / "final-tex.log").write_text(log_text[:2_000_000], encoding="utf-8")
    final_parsed = parse_tex_log(log_text, main_name, project, job.parent)
    last = runs[-1] if runs else {"returncode": None}
    if final_parsed["errors"]:
        pass
    elif last.get("returncode") not in (0,) or last.get("timed_out"):
        raw_out = read_text(logs_dir / ("run-%d.log" % len(runs))) if (logs_dir / ("run-%d.log" % len(runs))).exists() else ""
        tail = tail_lines(raw_out, 8)
        final_parsed["errors"].append({
            "file": rel(main, project), "line": None,
            "message": "Engine exited with code %s without a parsed TeX error. Tail: %s" % (last.get("returncode"), " | ".join(tail)[:600]),
            "category": "engine_failed", "suggestion": CATEGORY_SUGGESTIONS["engine_failed"], "raw": "",
        })
    pdf_exists = pdf_file.exists()
    pdf_fresh = pdf_exists and pdf_file.stat().st_mtime >= start_ts - 2
    if not final_parsed["errors"] and not (pdf_exists and pdf_fresh):
        reason = "No fresh PDF was produced."
        final_parsed["errors"].append({"file": rel(main, project), "line": None, "message": reason, "category": "engine_failed", "suggestion": CATEGORY_SUGGESTIONS["engine_failed"], "raw": ""})
    bib_problems = []
    for br in bib_records:
        if br.get("returncode") != 0 or br.get("missing_tool"):
            bib_problems.extend(br.get("messages", []))
    success = (not final_parsed["errors"]) and pdf_exists and pdf_fresh
    unresolved_refs = final_parsed["unresolved_references"]
    unresolved_cites = final_parsed["unresolved_citations"]
    clean = success and not unresolved_refs and not unresolved_cites and not rerun_hint
    engine_ver = tool_version(eng)
    report = {
        "project": str(project),
        "started_at": report.get("started_at"),
        "finished_at": now_iso(),
        "main_file": rel(main, project),
        "engine": eng,
        "engine_version": engine_ver,
        "engine_available": {e: bool(which(e)) for e in ENGINE_NAMES},
        "command": " ".join(cmd_base),
        "runs": len(runs),
        "run_records": runs,
        "success": success,
        "clean": clean,
        "rerun_hint_in_final_log": rerun_hint,
        "pdf": {"path": rel(pdf_file, project), "exists": pdf_exists, "fresh": pdf_fresh, "bytes": pdf_file.stat().st_size if pdf_exists else None, "sha256": sha256_file(pdf_file) if pdf_exists else None},
        "errors": final_parsed["errors"],
        "warnings": final_parsed["warnings"],
        "warning_count": final_parsed["warning_count"],
        "unresolved_references": unresolved_refs,
        "unresolved_citations": unresolved_cites,
        "multiply_defined_labels": final_parsed["multiply_defined_labels"],
        "package_versions": final_parsed["package_versions"],
        "bib_records": bib_records,
        "bib_problems": bib_problems[:30],
        "source_hashes": source_manifest(project, main),
        "log_files": [rel(logs_dir / p.name, project) for p in sorted(logs_dir.glob("*.log"))],
        "tool_versions": {t: tool_version(t) for t in ("bibtex", "biber", "latexmk") if which(t)},
    }
    # regression delta vs previous build record
    delta = None
    if history_path is not None:
        prev = None
        if history_path.exists():
            for ln in read_text(history_path).splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    prev = json.loads(ln)
                except Exception:
                    continue
        if prev and isinstance(prev, dict):
            prev_fps = set(prev.get("error_fingerprints") or [])
            cur_fps = set(error_fingerprints(report["errors"]))
            prev_refs = set(prev.get("unresolved_references") or [])
            prev_cites = set(prev.get("unresolved_citations") or [])
            delta = {
                "previous_success": prev.get("success"),
                "previous_clean": prev.get("clean"),
                "new_errors": sorted(cur_fps - prev_fps)[:20],
                "resolved_errors": sorted(prev_fps - cur_fps)[:20],
                "new_unresolved_references": sorted(set(unresolved_refs) - prev_refs)[:20],
                "new_unresolved_citations": sorted(set(unresolved_cites) - prev_cites)[:20],
                "resolved_unresolved_references": sorted(prev_refs - set(unresolved_refs))[:20],
                "resolved_unresolved_citations": sorted(prev_cites - set(unresolved_cites))[:20],
                "warning_count_delta": report["warning_count"] - int(prev.get("warning_count", 0)),
            }
        rec = {
            "timestamp": report["finished_at"], "engine": eng, "success": success, "clean": clean, "runs": len(runs),
            "error_count": len(report["errors"]), "warning_count": report["warning_count"],
            "unresolved_references": unresolved_refs, "unresolved_citations": unresolved_cites,
            "pdf_sha256": report["pdf"]["sha256"], "error_fingerprints": error_fingerprints(report["errors"]),
        }
        try:
            history_path.parent.mkdir(parents=True, exist_ok=True)
            with history_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass
    report["delta_vs_previous"] = delta
    report["history"] = str(history_path) if history_path else None
    write_json(report_path, report)
    return report


def summarize_build(report: Dict[str, Any], report_path: Path) -> Dict[str, Any]:
    return {
        "success": report.get("success"),
        "clean": report.get("clean"),
        "engine": report.get("engine"),
        "main_file": report.get("main_file"),
        "runs": report.get("runs"),
        "pdf": report.get("pdf"),
        "error_count": len(report.get("errors") or []),
        "errors": [{"file": e.get("file"), "line": e.get("line"), "category": e.get("category"), "message": e.get("message"), "context": e.get("context"), "suggestion": e.get("suggestion")} for e in (report.get("errors") or [])[:20]],
        "warning_count": report.get("warning_count"),
        "warnings_top": [{"kind": w.get("kind"), "message": w.get("message"), "key": w.get("key"), "line_hint": w.get("line_hint")} for w in (report.get("warnings") or [])[:15]],
        "unresolved_references": report.get("unresolved_references"),
        "unresolved_citations": report.get("unresolved_citations"),
        "bib_problems": report.get("bib_problems"),
        "delta_vs_previous": report.get("delta_vs_previous"),
        "report": str(report_path),
        "next": "fix the first error(s) with smallest targeted edit, rebuild, then run lint" if not report.get("success") else ("compile ok but unresolved references/citations remain" if not report.get("clean") else "build clean; run lint/verify and author result.json"),
    }


# --------------------------------------------------------------------------- lint

def brace_balance_check(clean: str, relfile: str) -> List[Dict[str, Any]]:
    out = []
    stack: List[int] = []
    line = 1
    i = 0
    n = len(clean)
    while i < n:
        ch = clean[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch == "\\":
            # skip escaped char, keep track of newline (line continuation is rare in source)
            if i + 1 < n and clean[i + 1] == "\n":
                line += 1
            i += 2
            continue
        if ch == "{":
            stack.append(line)
        elif ch == "}":
            if stack:
                stack.pop()
            else:
                out.append({"file": relfile, "line": line, "issue": "unexpected_closing_brace", "message": "Unmatched '}' at this line."})
        i += 1
    for ln in stack[:10]:
        out.append({"file": relfile, "line": ln, "issue": "unclosed_brace", "message": "Brace opened here is never closed."})
    return out


def math_balance_check(clean: str, relfile: str) -> List[Dict[str, Any]]:
    out = []
    # remove escaped dollar signs
    t = re.sub(r"\\\$", "  ", clean)
    open_line = None
    line = 1
    for i, ch in enumerate(t):
        if ch == "\n":
            line += 1
        elif ch == "$":
            if open_line is None:
                open_line = line
            else:
                open_line = None
    if open_line is not None:
        out.append({"file": relfile, "line": open_line, "issue": "unpaired_dollar", "message": "Inline/display '$' opened here is never closed."})
    for opener, closer, name in ((r"\(", r"\)", "paren_math"), (r"\[", r"\]", "bracket_math")):
        stack = []
        for m in re.finditer(re.escape(opener) + "|" + re.escape(closer), t):
            if m.group(0) == opener:
                stack.append(m.start())
            elif stack:
                stack.pop()
            else:
                out.append({"file": relfile, "line": line_of(t, m.start()), "issue": name + "_unmatched_close", "message": "Closing %s without matching %s." % (closer, opener)})
        for pos in stack[:5]:
            out.append({"file": relfile, "line": line_of(t, pos), "issue": name + "_unclosed", "message": "Math opener %s is never closed." % opener})
    return out


def env_balance_check(clean: str, relfile: str) -> List[Dict[str, Any]]:
    out = []
    stack: List[Tuple[str, int]] = []
    for m in re.finditer(r"\\(begin|end)\s*\{([^}]+)\}", clean):
        kind, name = m.group(1), m.group(2).strip()
        ln = line_of(clean, m.start())
        if kind == "begin":
            stack.append((name, ln))
        else:
            if not stack:
                out.append({"file": relfile, "line": ln, "issue": "unexpected_end", "message": "\\end{%s} without a matching \\begin." % name})
            else:
                top_name, top_line = stack[-1]
                if top_name == name:
                    stack.pop()
                else:
                    # try to recover: pop until match, report mismatch
                    idx = None
                    for k in range(len(stack) - 1, -1, -1):
                        if stack[k][0] == name:
                            idx = k
                            break
                    if idx is None:
                        out.append({"file": relfile, "line": ln, "issue": "unexpected_end", "message": "\\end{%s} does not match open \\begin{%s} from line %d." % (name, top_name, top_line)})
                    else:
                        out.append({"file": relfile, "line": ln, "issue": "mismatched_environment", "message": "\\end{%s} closes \\begin{%s} from line %d while %s opened at line %d is still open." % (name, name, stack[idx][1], top_name, top_line)})
                        del stack[idx:]
    for name, ln in stack[:10]:
        out.append({"file": relfile, "line": ln, "issue": "unclosed_environment", "message": "\\begin{%s} is never closed." % name})
    return out


def strip_braces_content(s: str) -> str:
    """Remove contents of nested {...} groups to a fixed point (for column specs)."""
    prev = None
    cur = s
    while prev != cur:
        prev = cur
        cur = re.sub(r"\{[^{}]*\}", "", cur)
    return cur


def count_columns(spec: str, depth: int = 0) -> int:
    if depth > 6:
        return 0
    s = spec.strip()
    # handle *{n}{spec}
    total = 0
    i = 0
    while i < len(s):
        ch = s[i]
        if ch.isspace() or ch == "|":
            i += 1
            continue
        if ch == "*":
            groups = brace_groups_after(s, i + 1)
            if len(groups) >= 2:
                try:
                    n = int(groups[0][0].strip())
                except ValueError:
                    n = 0
                total += n * count_columns(groups[1][0], depth + 1)
                # advance past the two groups: find second group end roughly
                pos = groups[1][1]
                # find closing brace for group 2
                depth_b = 0
                j = pos
                while j < len(s):
                    if s[j] == "{":
                        depth_b += 1
                    elif s[j] == "}":
                        depth_b -= 1
                        if depth_b == 0:
                            break
                    j += 1
                i = j + 1
                continue
            i += 1
            continue
        if ch in "pmb" and i + 1 < len(s) and s[i + 1] == "{":
            total += 1
            depth_b = 0
            j = i + 1
            while j < len(s):
                if s[j] == "{":
                    depth_b += 1
                elif s[j] == "}":
                    depth_b -= 1
                    if depth_b == 0:
                        break
                j += 1
            i = j + 1
            continue
        if ch in "@!><" and i + 1 < len(s) and s[i + 1] == "{":
            depth_b = 0
            j = i + 1
            while j < len(s):
                if s[j] == "{":
                    depth_b += 1
                elif s[j] == "}":
                    depth_b -= 1
                    if depth_b == 0:
                        break
                j += 1
            i = j + 1
            continue
        if ch in "lcrXSY":
            total += 1
            i += 1
            continue
        if ch in "DL" and i + 1 < len(s) and s[i + 1] == "{":
            total += 1
            depth_b = 0
            j = i + 1
            while j < len(s):
                if s[j] == "{":
                    depth_b += 1
                elif s[j] == "}":
                    depth_b -= 1
                    if depth_b == 0:
                        break
                j += 1
            i = j + 1
            continue
        # unknown token: skip
        i += 1
    return total


def check_tables(clean: str, relfile: str) -> List[Dict[str, Any]]:
    out = []
    envs = ("tabular", "tabular*", "tabularx", "tabulary", "longtable", "array")
    pat = re.compile(r"\\begin\{(" + "|".join(re.escape(e) for e in envs) + r")\}")
    for m in pat.finditer(clean):
        env = m.group(1)
        groups = brace_groups_after(clean, m.end())
        spec = groups[-1][0] if groups else ""
        ncols = count_columns(spec)
        end_m = re.search(r"\\end\s*\{" + re.escape(env) + r"\}", clean[m.end():])
        if not end_m:
            continue
        body_start = m.end()
        body_end = m.end() + end_m.start()
        body = clean[body_start:body_end]
        # split rows at top level \\ (not \\* or \\[len]); ignore escaped double backslash? simple scanner
        rows = []
        start = 0
        depth = 0
        i = 0
        while i < len(body):
            ch = body[i]
            if ch == "\\" and i + 1 < len(body) and body[i + 1] == "\\":
                # check preceding backslash parity
                if depth == 0:
                    rows.append((start, i))
                    i += 2
                    while i < len(body) and body[i] in "*[]0123456789ptexcm. ":
                        # consume optional star/len until non optional; be conservative: if '[' consume to ']'
                        if body[i] == "[":
                            j = body.find("]", i)
                            if j == -1:
                                break
                            i = j + 1
                        elif body[i] == "*":
                            i += 1
                        else:
                            break
                    start = i
                    continue
                i += 2
                continue
            if ch == "\\" and i + 1 < len(body):
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            i += 1
        rows.append((start, len(body)))
        if ncols:
            for (rs, re_) in rows:
                row = body[rs:re_]
                # ignore rows that are only rules/spacing
                stripped = re.sub(r"\\(hline|toprule|midrule|bottomrule|addlinespace|cline|specialrule|endhead|endfirsthead|endfoot|endlastfoot)\b(?:\[[^\]]*\])?(?:\{[^}]*\})?", "", row)
                stripped = re.sub(r"\s+", " ", stripped).strip()
                if not stripped:
                    continue
                d = 0
                amps = 0
                j = 0
                while j < len(row):
                    c = row[j]
                    if c == "\\" and j + 1 < len(row):
                        j += 2
                        continue
                    if c == "{":
                        d += 1
                    elif c == "}":
                        d -= 1
                    elif c == "&" and d == 0:
                        amps += 1
                    j += 1
                extra = 0
                for mm in re.finditer(r"\\multicolumn\s*\{\s*(\d+)\s*\}", row):
                    try:
                        extra += int(mm.group(1)) - 1
                    except ValueError:
                        pass
                got = amps + 1 + extra
                if got != ncols:
                    line = line_of(clean, body_start + rs)
                    out.append({"file": relfile, "line": line, "issue": "table_column_mismatch", "message": "Row has %d columns but tabular spec declares %d (spec: %r). Check & and \\multicolumn." % (got, ncols, spec.strip())})
        # resizebox detection around table
    for m in re.finditer(r"\\(resizebox|scalebox)\b[^\n]{0,160}", clean):
        snippet = m.group(0)
        if re.search(r"\\begin\{(tabular|tabularx|longtable|tabulary)\}", clean[m.start():m.start() + 600]):
            out.append({"file": relfile, "line": line_of(clean, m.start()), "issue": "scaled_table", "message": "Table is scaled with \\%s; fix column widths/typography instead of hiding overflow." % m.group(1)})
    return out


def parse_bib_entries(text: str) -> Tuple[Dict[str, int], List[Dict[str, Any]]]:
    entries: Dict[str, int] = {}
    dups: List[Dict[str, Any]] = []
    for m in re.finditer(r"@\s*([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,", text):
        typ = m.group(1).lower()
        if typ in ("comment", "string", "preamble"):
            continue
        key = m.group(2).strip()
        ln = line_of(text, m.start())
        if key in entries:
            dups.append({"key": key, "line": ln, "first_line": entries[key]})
        entries[key] = entries.get(key, ln)
    return entries, dups


def lint_project(project: Path, main_explicit: Optional[str], report_path: Optional[Path]) -> Dict[str, Any]:
    project = project.resolve()
    info = inspect_project(project, main_explicit)
    main = (project / info["main_file"]) if info["main_file"] else None
    files = tex_files(project)
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    info_items: Dict[str, Any] = {}

    def err(relfile: Optional[str], line: Optional[int], category: str, message: str, **extra: Any) -> None:
        d = {"file": relfile, "line": line, "category": category, "message": message}
        d.update(extra)
        errors.append(d)

    def warn(relfile: Optional[str], line: Optional[int], category: str, message: str, **extra: Any) -> None:
        d = {"file": relfile, "line": line, "category": category, "message": message}
        d.update(extra)
        warnings.append(d)

    if main is None:
        err(None, None, "no_main_file", "No .tex file with \\documentclass and \\begin{document} was found.")
        result = {"project": str(project), "main_file": None, "errors": errors, "warnings": warnings, "info": info_items, "ok": False, "error_count": len(errors), "warning_count": len(warnings)}
        if report_path:
            write_json(report_path, result)
        return result

    main_rel = rel(main, project)
    main_clean = strip_comments(read_text(main))
    if not re.search(r"\\begin\s*\{document\}", main_clean):
        err(main_rel, None, "missing_document_begin", "Main file has no \\begin{document}.")
    if not re.search(r"\\end\s*\{document\}", main_clean):
        err(main_rel, None, "missing_document_end", "Main file has no \\end{document}.")
    if not info["documentclass"]:
        err(main_rel, None, "missing_documentclass", "Main file has no \\documentclass.")

    # structure: per-file sanitized parse
    parsed_texts: Dict[str, str] = {}
    for f in files:
        rf = rel(f, project)
        clean = sanitize(read_text(f))
        parsed_texts[rf] = clean
        for issue in brace_balance_check(clean, rf):
            errors.append({"file": issue["file"], "line": issue["line"], "category": "brace_unbalanced", "message": issue["message"]})
        for issue in math_balance_check(clean, rf):
            errors.append({"file": issue["file"], "line": issue["line"], "category": "math_unbalanced", "message": issue["message"]})
        for issue in env_balance_check(clean, rf):
            cat = "environment_unbalanced"
            if issue["issue"] == "mismatched_environment":
                cat = "environment_mismatch"
            errors.append({"file": issue["file"], "line": issue["line"], "category": cat, "message": issue["message"]})
        for issue in check_tables(clean, rf):
            warnings.append({"file": issue["file"], "line": issue["line"], "category": issue["issue"], "message": issue["message"]})

    # inputs and bibs
    for ch in info["child_files"]:
        if ch.get("exists") is False:
            err(main_rel, ch.get("line"), "missing_input_file", "\\%s{%s} not found." % (ch["command"], ch["raw"]))
    for b in info["bib_files"]:
        if b.get("exists") is False:
            if list(iter_project_files(project, {".bbl"})):
                warn(main_rel, b.get("line"), "missing_bib_file_with_bbl", "Bibliography resource %r not found, but a shipped .bbl exists; the engine can compile without running BibTeX." % b["raw"])
            else:
                err(main_rel, b.get("line"), "missing_bib_file", "Bibliography resource %r not found." % b["raw"])
    for g in info["graphics"]:
        if g.get("exists") is False:
            err(g.get("file"), g.get("line"), "missing_graphics", "\\includegraphics{%s} not found." % g.get("raw"))

    # citations and references
    cite_occ: List[Dict[str, Any]] = []
    ref_occ: List[Dict[str, Any]] = []
    label_occ: Dict[str, List[Dict[str, Any]]] = {}
    cite_re = re.compile(r"\\(" + "|".join(CITE_COMMANDS) + r")\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}")
    multicite_re = re.compile(r"\\(cites|Cites|parencites|Parencites|textcites|Textcites|autocites|Autocites|footcites|Footcites|smartcites|Smartcites|supercites|Supercites|fullcites|Fullcites)\*?")
    ref_re = re.compile(r"\\(" + "|".join(REF_COMMANDS) + r")\*?\s*\{([^}]*)\}")
    for rf, clean in parsed_texts.items():
        for m in cite_re.finditer(clean):
            if m.group(1) == "nocite" and m.group(2).strip() == "*":
                continue
            for key in [k.strip() for k in m.group(2).split(",") if k.strip()]:
                cite_occ.append({"file": rf, "line": line_of(clean, m.start()), "key": key})
        for m in multicite_re.finditer(clean):
            pos = m.end()
            limit = min(len(clean), pos + 4000)
            keys_found: List[str] = []
            while pos < limit:
                while pos < limit and clean[pos] in " \t\r\n":
                    pos += 1
                if pos >= limit:
                    break
                ch = clean[pos]
                if ch == "(":
                    depth_p = 0
                    while pos < limit:
                        if clean[pos] == "(" and (pos == 0 or clean[pos - 1] != "\\"):
                            depth_p += 1
                        elif clean[pos] == ")" and (pos == 0 or clean[pos - 1] != "\\"):
                            depth_p -= 1
                            if depth_p == 0:
                                pos += 1
                                break
                        pos += 1
                    continue
                if ch == "[":
                    j = clean.find("]", pos)
                    if j == -1:
                        break
                    pos = j + 1
                    continue
                if ch == "{":
                    depth_b = 0
                    j = pos
                    while j < limit:
                        if clean[j] == "{" and (j == 0 or clean[j - 1] != "\\"):
                            depth_b += 1
                        elif clean[j] == "}" and (j == 0 or clean[j - 1] != "\\"):
                            depth_b -= 1
                            if depth_b == 0:
                                break
                        j += 1
                    if j >= limit:
                        break
                    for key in [k.strip() for k in clean[pos + 1:j].split(",") if k.strip()]:
                        if key != "*":
                            keys_found.append(key)
                    pos = j + 1
                    continue
                break
            for key in keys_found:
                cite_occ.append({"file": rf, "line": line_of(clean, m.start()), "key": key})
        for m in ref_re.finditer(clean):
            for key in [k.strip() for k in m.group(2).split(",") if k.strip()]:
                ref_occ.append({"file": rf, "line": line_of(clean, m.start()), "key": key, "command": m.group(1)})
        for m in re.finditer(r"\\hyperref\s*\[([^\]]*)\]", clean):
            key = m.group(1).strip()
            if key:
                ref_occ.append({"file": rf, "line": line_of(clean, m.start()), "key": key, "command": "hyperref"})
        for m in re.finditer(r"\\label\s*\{([^}]*)\}", clean):
            key = m.group(1).strip()
            if key:
                label_occ.setdefault(key, []).append({"file": rf, "line": line_of(clean, m.start())})
    for key, occ in label_occ.items():
        if len(occ) > 1:
            err(occ[1]["file"], occ[1]["line"], "duplicate_label", "Label %r is defined %d times (first at %s:%s)." % (key, len(occ), occ[0]["file"], occ[0]["line"]))

    bib_entries: Dict[str, int] = {}
    bib_dups: List[Dict[str, Any]] = []
    for bf in sorted(iter_project_files(project, {".bib"})):
        ents, dups = parse_bib_entries(read_text(bf))
        rf = rel(bf, project)
        for k, ln in ents.items():
            if k in bib_entries:
                bib_dups.append({"key": k, "file": rf, "line": ln})
            bib_entries.setdefault(k, ln)
        for d in dups:
            warn(rf, d["line"], "duplicate_bib_entry", "BibTeX key %r appears again (first at line %d)." % (d["key"], d["first_line"]))
    cite_keys = sorted(set(o["key"] for o in cite_occ))
    undefined_cites = [k for k in cite_keys if k not in bib_entries]
    # biblatex/biber may use a .bbl with keys not in local .bib; only flag if no bib files at all or key absent from all local bibs
    if undefined_cites and (bib_entries or any(b.get("exists") for b in info["bib_files"])):
        for o in cite_occ:
            if o["key"] in undefined_cites:
                warn(o["file"], o["line"], "citation_key_not_in_bib", "Citation key %r is not in any local .bib file." % o["key"])
    elif undefined_cites and not bib_entries and not info["bib_files"]:
        for o in cite_occ:
            if o["key"] in undefined_cites:
                warn(o["file"], o["line"], "citation_without_bib", "Citation key %r has no local .bib file to resolve it." % o["key"])
    info_items["citation_keys"] = len(cite_keys)
    info_items["bib_entries"] = len(bib_entries)
    info_items["undefined_citations_static"] = undefined_cites

    label_keys = set(label_occ.keys())
    undefined_refs = sorted(set(o["key"] for o in ref_occ if o["key"] not in label_keys))
    for o in ref_occ:
        if o["key"] in undefined_refs:
            err(o["file"], o["line"], "undefined_reference", "\\%s{%s} has no matching \\label." % (o["command"], o["key"]))
    unused_labels = sorted(k for k in label_keys if k not in set(o["key"] for o in ref_occ))
    info_items["label_count"] = len(label_keys)
    info_items["undefined_references_static"] = undefined_refs
    info_items["unused_labels"] = unused_labels[:50]

    # placeholder / uncertainty markers
    placeholder_patterns = [
        (r"\bTODO\b", "TODO"), (r"\bFIXME\b", "FIXME"), (r"\bTBD\b", "TBD"), (r"\bXXX\b", "XXX"),
        (r"待补|待补充|待确认|待核实|待核查", "Chinese placeholder"),
        (r"\[\s*PLACEHOLDER\s*\]|\{\{\s*[A-Za-z0-9_]+\s*\}\}", "template placeholder"),
    ]
    for rf, clean in parsed_texts.items():
        original = read_text(project / rf)
        orig_clean = strip_comments(original)
        for pat, kind in placeholder_patterns:
            for m in re.finditer(pat, orig_clean):
                warn(rf, line_of(orig_clean, m.start()), "placeholder", "%s marker found: %s" % (kind, m.group(0)[:60]))

    # title/author/abstract sanity
    sig = info["signals"]
    if sig["has_maketitle"] and not sig["has_title"]:
        warn(main_rel, None, "template_required_field", "\\maketitle is used but no \\title is present.")
    if sig["has_maketitle"] and not sig["has_author"]:
        warn(main_rel, None, "template_required_field", "\\maketitle is used but no \\author is present.")

    # environment packages not found locally (engine hint only; evaluation image may differ)
    kpse = which("kpsewhich")
    if kpse:
        missing_pkgs = []
        for p in info["packages"]:
            name = p["name"]
            if any(Path(tf).name in (name + ".sty", name + ".cls") for tf in info.get("template_files", [])):
                continue
            res = run_cmd([kpse, name + ".sty"], timeout=20)
            if res.get("returncode") != 0 or not res.get("output", "").strip():
                # try cls
                res2 = run_cmd([kpse, name + ".cls"], timeout=20)
                if res2.get("returncode") != 0 or not res2.get("output", "").strip():
                    missing_pkgs.append(name)
        if missing_pkgs:
            warn(main_rel, None, "package_not_found_local", "Packages not found by kpsewhich in this environment (may exist elsewhere): " + ", ".join(sorted(set(missing_pkgs))[:20]))
    info_items["engine_candidates"] = info["engine"]["candidates"]
    info_items["engine_recommended"] = info["engine"]["recommended"]
    info_items["engine_reasons"] = info["engine"]["reasons"]
    info_items["packages_count"] = len(info["packages"])
    info_items["tex_files"] = len(files)

    result = {
        "project": str(project),
        "main_file": main_rel,
        "engine_recommended": info["engine"]["recommended"],
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "info": info_items,
        "citation_occurrences": len(cite_occ),
        "reference_occurrences": len(ref_occ),
    }
    if report_path:
        write_json(report_path, result)
    return result


def summarize_lint(result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": result.get("ok"),
        "error_count": result.get("error_count"),
        "warning_count": result.get("warning_count"),
        "errors": (result.get("errors") or [])[:30],
        "warnings": (result.get("warnings") or [])[:30],
        "info": result.get("info"),
    }


# --------------------------------------------------------------------------- result contract

def find_case_json(input_dir: Path) -> Optional[Path]:
    for name in ("case.json",):
        p = input_dir / name
        if p.exists():
            return p
    cands = sorted(input_dir.glob("**/case.json"))
    return cands[0] if cands else None


def detect_required_fields(contract: Any) -> List[str]:
    if isinstance(contract, dict):
        for key in ("properties",):
            if isinstance(contract.get(key), dict):
                return list(contract[key].keys())
        for key in ("required", "fields", "required_fields", "output_fields", "keys"):
            if key in contract:
                val = contract[key]
                if isinstance(val, list):
                    return [str(v) if isinstance(v, str) else str((v or {}).get("name") or (v or {}).get("field") or (v or {}).get("key") or "") for v in val if v]
                if isinstance(val, dict):
                    return [str(k) for k in val.keys()]
        # if it looks like a schema (type=object) without properties, no required list
        if contract.get("type") == "object" and not contract.get("properties"):
            return []
        keys = [str(k) for k in contract.keys() if not str(k).startswith("_")]
        return keys
    if isinstance(contract, list):
        out = []
        for item in contract:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key") or item.get("id")
                if name:
                    out.append(str(name))
        return out
    if isinstance(contract, str):
        return []
    return []


def detect_case_id(case: Any, input_dir: Path) -> Optional[str]:
    if isinstance(case, dict):
        for key in ("case_id", "caseId", "caseID", "id"):
            if isinstance(case.get(key), (str, int)) and str(case.get(key)).strip():
                return str(case.get(key))
    return input_dir.name if input_dir.exists() else None


def check_result(input_dir: Path, result_path: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {"input_dir": str(input_dir), "result_path": str(result_path), "ok": False, "errors": [], "warnings": [], "detected_required_fields": []}
    case_path = find_case_json(input_dir) if input_dir.exists() else None
    case = None
    if case_path:
        try:
            case = json.loads(read_text(case_path))
            out["case_json"] = str(case_path)
        except Exception as exc:
            out["warnings"].append("case.json is not valid JSON: %s" % exc)
    else:
        out["warnings"].append("case.json not found under %s; contract fields cannot be detected." % input_dir)
    case_id = detect_case_id(case, input_dir)
    out["expected_case_id"] = case_id
    required: List[str] = []
    if isinstance(case, dict):
        oc = case.get("output_contract")
        if oc is None and isinstance(case.get("contract"), dict):
            oc = case["contract"].get("output_contract")
        required = detect_required_fields(oc)
        # also include explicit output_contract_fields if present
        for key in ("output_contract_fields", "required_fields"):
            if isinstance(case.get(key), list):
                for v in case[key]:
                    if isinstance(v, str) and v not in required:
                        required.append(v)
    out["detected_required_fields"] = required
    if not result_path.exists():
        out["errors"].append("result.json missing at %s" % result_path)
        return out
    try:
        result = json.loads(read_text(result_path))
    except Exception as exc:
        out["errors"].append("result.json is not valid JSON: %s" % exc)
        return out
    if not isinstance(result, dict):
        out["errors"].append("result.json must be a JSON object at top level.")
        return out
    out["result_keys"] = list(result.keys())
    if case_id is not None and "case_id" not in result:
        out["errors"].append("result.json has no case_id (expected %r)." % case_id)
    elif case_id is not None and str(result.get("case_id")) != str(case_id):
        out["errors"].append("result.json case_id %r does not match case.json %r." % (result.get("case_id"), case_id))
    missing = [k for k in required if k not in result]
    if missing:
        out["errors"].append("result.json is missing output_contract fields: " + ", ".join(missing))
    empty = [k for k in required if k in result and result[k] in (None, "", [], {})]
    if empty:
        out["warnings"].append("Contract fields present but empty/null (verify they are genuinely N/A): " + ", ".join(empty))
    for rec in ("status", "sources", "uncertainty", "changes"):
        if rec not in result:
            out["warnings"].append("Recommended structured-result field missing: " + rec)
    status = result.get("status")
    if isinstance(status, str) and status.strip().lower() in ("in_progress", "todo", "pending", "placeholder"):
        out["errors"].append("result.json status is still %r; finish the work and set an honest final status." % status)
    out["ok"] = len([e for e in out["errors"]]) == 0
    return out


def scaffold_result(input_dir: Path, result_path: Path, project: Optional[Path]) -> Dict[str, Any]:
    case_path = find_case_json(input_dir)
    case_id = None
    required: List[str] = []
    case = None
    if case_path:
        try:
            case = json.loads(read_text(case_path))
        except Exception:
            case = None
        case_id = detect_case_id(case, input_dir)
        if isinstance(case, dict):
            required = detect_required_fields(case.get("output_contract"))
    result: Dict[str, Any] = {
        "case_id": case_id or input_dir.name,
        "status": "in_progress",
        "summary": "",
        "deliverables": [],
        "sources": [],
        "changes": [],
        "uncertainty": [],
        "validation": {},
    }
    for k in required:
        result.setdefault(k, None)
    if project is not None:
        main = select_main(project)
        result["project"] = {"root": str(project), "main_file": rel(main, project) if main else None}
    write_json(result_path, result)
    return {"written": str(result_path), "case_id": result["case_id"], "required_fields": required}


# --------------------------------------------------------------------------- diff

def diff_trees(baseline: Path, current: Path, out_path: Optional[Path]) -> Dict[str, Any]:
    baseline = baseline.resolve()
    current = current.resolve()
    base_files = {rel(p, baseline): p for p in iter_project_files(baseline, TEXT_EXTS)}
    cur_files = {rel(p, current): p for p in iter_project_files(current, TEXT_EXTS)}
    changed, added, removed = [], [], []
    chunks: List[str] = []
    for name in sorted(set(base_files) | set(cur_files)):
        if name not in base_files:
            added.append(name)
        elif name not in cur_files:
            removed.append(name)
        elif sha256_file(base_files[name]) != sha256_file(cur_files[name]):
            changed.append(name)
        else:
            continue
        a = read_text(base_files[name]).splitlines(keepends=True) if name in base_files else []
        b = read_text(cur_files[name]).splitlines(keepends=True) if name in cur_files else []
        diff = list(difflib.unified_diff(a, b, fromfile="a/" + name, tofile="b/" + name, lineterm=""))
        if diff:
            chunks.append("## %s\n\n```diff\n%s\n```\n" % (name, "".join(diff)))
    summary = {"baseline": str(baseline), "current": str(current), "changed": changed, "added": added, "removed": removed, "diff_blocks": len(chunks)}
    text = "# Change record (baseline -> current)\n\n- Baseline: `%s`\n- Current: `%s`\n- Changed: %d, Added: %d, Removed: %d\n\n%s" % (baseline, current, len(changed), len(added), len(removed), "\n".join(chunks))
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        summary["out"] = str(out_path)
    else:
        print(text)
    return summary


# --------------------------------------------------------------------------- CLI

def cmd_doctor(args: argparse.Namespace) -> int:
    data = {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "cwd": os.getcwd(),
        "engines": {e: {"path": which(e), "version": tool_version(e)} for e in ENGINE_NAMES},
        "tools": {t: {"path": which(t), "version": tool_version(t)} for t in ("latexmk", "bibtex", "biber", "kpsewhich", "tlmgr")},
        "fonts": {"fc-list": which("fc-list"), "kpsewhich": which("kpsewhich")},
    }
    print(json.dumps(data, ensure_ascii=False, indent=2))
    ok = any(v["path"] for v in data["engines"].values())
    return 0 if ok else 4


def cmd_intake(args: argparse.Namespace) -> int:
    input_dir = Path(args.input).resolve()
    work_dir = Path(args.work)
    work_dir.mkdir(parents=True, exist_ok=True)
    out: Dict[str, Any] = {"input_dir": str(input_dir), "exists": input_dir.exists(), "work_dir": str(work_dir.resolve()), "files": []}
    if input_dir.exists():
        for p in sorted(input_dir.iterdir())[:80]:
            try:
                st = p.stat()
                out["files"].append({"name": p.name, "dir": p.is_dir(), "bytes": st.st_size if p.is_file() else None})
            except OSError:
                pass
        case_path = find_case_json(input_dir)
        if case_path:
            try:
                case = json.loads(read_text(case_path))
                if isinstance(case, dict):
                    out["case_json"] = str(case_path)
                    out["case_keys"] = list(case.keys())
                    out["case_id"] = detect_case_id(case, input_dir)
                    out["output_contract"] = case.get("output_contract")
                    out["required_fields"] = detect_required_fields(case.get("output_contract"))
                    previews = {}
                    for k, v in case.items():
                        if k in ("output_contract",):
                            continue
                        if isinstance(v, (str, int, float, bool)):
                            previews[k] = str(v)[:300]
                        elif isinstance(v, list):
                            previews[k] = "list[%d]" % len(v)
                        elif isinstance(v, dict):
                            previews[k] = "dict keys=%s" % (list(v.keys())[:15])
                    out["case_preview"] = previews
            except Exception as exc:
                out["case_json_error"] = str(exc)
        task_md = input_dir / "task.md"
        if task_md.exists():
            t = read_text(task_md)
            out["task_md"] = {"bytes": len(t.encode("utf-8", "replace")), "headings": [ln.strip()[:160] for ln in t.splitlines() if ln.strip().startswith("#")][:20]}
        # tex project: input dir or a single subdir containing main
        proj = input_dir
        if select_main(input_dir) is None:
            for d in sorted([p for p in input_dir.iterdir() if p.is_dir()])[:30]:
                if select_main(d) is not None:
                    proj = d
                    break
        if select_main(proj) is not None:
            info = inspect_project(proj)
            out["tex_project"] = {"root": str(proj), "main_file": info["main_file"], "engine": info["engine"], "documentclass": info["documentclass"], "child_files": info["child_files"], "bib_files": info["bib_files"], "template_files": info["template_files"], "signals": info["signals"]}
            out["tex_project_has_files"] = True
        else:
            out["tex_project"] = None
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    if not project.exists():
        print(json.dumps({"error": "project not found: %s" % project}, ensure_ascii=False))
        return 2
    info = inspect_project(project, args.main)
    if args.report:
        write_json(Path(args.report), info)
    summary = dict(info)
    summary["packages"] = info["packages"][:80]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    report_path = Path(args.report).resolve() if args.report else (project / SURGEON_DIR / "build_report.json")
    history = Path(args.history).resolve() if args.history else (report_path.parent / "build_history.jsonl")
    report = build_project(project, args.main, args.engine, args.max_runs, args.timeout, report_path, history)
    print(json.dumps(summarize_build(report, report_path), ensure_ascii=False, indent=2))
    if report.get("success"):
        return 0 if report.get("clean") else 3
    return 2


def cmd_lint(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    report_path = Path(args.report).resolve() if args.report else (project / SURGEON_DIR / "lint_report.json")
    result = lint_project(project, args.main, report_path)
    printed = summarize_lint(result)
    printed["report"] = str(report_path)
    print(json.dumps(printed, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 2


def cmd_result_check(args: argparse.Namespace) -> int:
    input_dir = Path(args.input).resolve()
    result_path = Path(args.result).resolve()
    res = check_result(input_dir, result_path)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 2


def cmd_scaffold(args: argparse.Namespace) -> int:
    input_dir = Path(args.input).resolve()
    result_path = Path(args.out).resolve()
    project = Path(args.project).resolve() if args.project else None
    res = scaffold_result(input_dir, result_path, project)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    report_path = Path(args.report).resolve() if args.report else (project / SURGEON_DIR / "verify_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    build_report_path = report_path.parent / "build_report.json"
    lint_report_path = report_path.parent / "lint_report.json"
    history_path = report_path.parent / "build_history.jsonl"
    build = build_project(project, args.main, args.engine, args.max_runs, args.timeout, build_report_path, history_path)
    lint = lint_project(project, args.main, lint_report_path)
    input_dir = Path(args.input).resolve() if args.input else None
    result_path = Path(args.result).resolve() if args.result else None
    contract = None
    if input_dir and result_path:
        contract = check_result(input_dir, result_path)
    ok = bool(build.get("success")) and bool(build.get("clean")) and bool(lint.get("ok")) and (contract is None or bool(contract.get("ok")))
    report = {
        "project": str(project), "generated_at": now_iso(), "ok": ok,
        "build": summarize_build(build, build_report_path),
        "lint": {**summarize_lint(lint), "report": str(lint_report_path)},
        "contract": contract,
    }
    write_json(report_path, report)
    print(json.dumps({
        "ok": ok,
        "build_success": build.get("success"), "build_clean": build.get("clean"),
        "lint_ok": lint.get("ok"), "contract_ok": contract.get("ok") if contract else None,
        "errors": (build.get("errors") or [])[:10],
        "lint_errors": (lint.get("errors") or [])[:10],
        "unresolved_references": build.get("unresolved_references"),
        "unresolved_citations": build.get("unresolved_citations"),
        "report": str(report_path),
        "next": "fix reported items and rerun verify; when ok, ensure result.json is complete and honest" if not ok else "all gates passed; finalize output bundle",
    }, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def cmd_diff(args: argparse.Namespace) -> int:
    out_path = Path(args.out).resolve() if args.out else None
    summary = diff_trees(Path(args.baseline), Path(args.current), out_path)
    if out_path:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="latex_surgeon", description="Deterministic LaTeX writing/build checks (stdlib only).")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("doctor", help="show available TeX tools")
    sp.set_defaults(func=cmd_doctor)

    sp = sub.add_parser("intake", help="summarise /input without modifying it")
    sp.add_argument("--input", default="/input" if Path("/input").exists() else ".")
    sp.add_argument("--work", default="/app/work")
    sp.set_defaults(func=cmd_intake)

    sp = sub.add_parser("inspect", help="detect main file, engine and resources")
    sp.add_argument("--project", default=".")
    sp.add_argument("--main", default=None)
    sp.add_argument("--report", default=None)
    sp.set_defaults(func=cmd_inspect)

    sp = sub.add_parser("build", help="compile with convergence loop and log parsing")
    sp.add_argument("--project", default=".")
    sp.add_argument("--main", default=None)
    sp.add_argument("--engine", default="auto", choices=["auto"] + list(ENGINE_NAMES))
    sp.add_argument("--max-runs", type=int, default=5)
    sp.add_argument("--timeout", type=int, default=240)
    sp.add_argument("--report", default=None)
    sp.add_argument("--history", default=None)
    sp.set_defaults(func=cmd_build)

    sp = sub.add_parser("lint", help="static LaTeX checks")
    sp.add_argument("--project", default=".")
    sp.add_argument("--main", default=None)
    sp.add_argument("--report", default=None)
    sp.set_defaults(func=cmd_lint)

    sp = sub.add_parser("verify", help="build + lint + result contract check")
    sp.add_argument("--project", required=True)
    sp.add_argument("--main", default=None)
    sp.add_argument("--engine", default="auto", choices=["auto"] + list(ENGINE_NAMES))
    sp.add_argument("--max-runs", type=int, default=5)
    sp.add_argument("--timeout", type=int, default=240)
    sp.add_argument("--report", default=None)
    sp.add_argument("--input", default=None)
    sp.add_argument("--result", default=None)
    sp.set_defaults(func=cmd_verify)

    sp = sub.add_parser("result-check", help="validate result.json against case.json")
    sp.add_argument("--input", default="/input" if Path("/input").exists() else ".")
    sp.add_argument("--result", default="/app/output/result.json")
    sp.set_defaults(func=cmd_result_check)

    sp = sub.add_parser("scaffold", help="write empty result.json skeleton")
    sp.add_argument("--input", default="/input" if Path("/input").exists() else ".")
    sp.add_argument("--out", default="/app/output/result.json")
    sp.add_argument("--project", default=None)
    sp.set_defaults(func=cmd_scaffold)

    sp = sub.add_parser("diff", help="diff baseline and current project trees")
    sp.add_argument("--baseline", required=True)
    sp.add_argument("--current", required=True)
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_diff)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except Exception as exc:  # surface a compact JSON error instead of a traceback wall
        print(json.dumps({"error": "%s: %s" % (type(exc).__name__, exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
