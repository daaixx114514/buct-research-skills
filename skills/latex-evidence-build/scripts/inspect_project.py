"""Find the build entry, engine, bibliography backend, documented recipe and environment gaps of a TeX project.

Read-only. Prints JSON; use it before editing so the release build follows the project's own recipe.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

RECIPE_FILES = ("README.md", "README.txt", "README", "recipe.txt", "BUILD.md", "Makefile", "latexmkrc", ".latexmkrc")
WINDOWS_FONTS = ("Times New Roman", "SimSun", "SimHei", "KaiTi", "FangSong", "Microsoft YaHei", "Arial", "Calibri", "Cambria")


def strip_comments(text):
    return "\n".join(re.split(r"(?<!\\)%", line, maxsplit=1)[0] for line in text.splitlines())


def read(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return path.read_text(encoding="gb18030", errors="replace")


def inputs_of(root, tex, seen):
    """Follow \\input/\\include/\\subfile from an entry; report missing files."""
    found, missing = [], []
    text = strip_comments(read(tex))
    for name in re.findall(r"\\(?:input|include|subfile|import\{[^}]*\})\s*\{([^}]+)\}", text):
        cand = [(tex.parent / name), (root / name)]
        cand += [c.with_suffix(c.suffix + ".tex") if c.suffix != ".tex" else c for c in list(cand)]
        hit = next((c for c in cand if c.is_file()), None)
        if hit is None:
            missing.append(name)
            continue
        rel = hit.resolve().relative_to(root).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        found.append(rel)
        sub_found, sub_missing = inputs_of(root, hit, seen)
        found += sub_found
        missing += sub_missing
    return found, missing


def kpse(name):
    exe = shutil.which("kpsewhich")
    if not exe:
        return None
    try:
        run = subprocess.run([exe, name], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return (run.stdout or "").strip()


def font_available(name):
    exe = shutil.which("fc-list")
    if not exe:
        return None
    try:
        run = subprocess.run([exe, name], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return bool((run.stdout or "").strip())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    a = p.parse_args()
    root = a.project.resolve()
    texs = sorted(x for x in root.rglob("*.tex") if x.is_file())
    entries = []
    for tex in texs:
        text = strip_comments(read(tex))
        if re.search(r"\\documentclass", text) and re.search(r"\\begin\{document\}", text):
            entries.append(tex)
    report = {"project": str(root), "entries": []}
    recipe_text = {}
    for base in (root, root.parent):
        for name in RECIPE_FILES:
            f = base / name
            if f.is_file():
                key = name if base == root else "../" + name
                recipe_text[key] = read(f)[:4000]
    magic = {}
    for tex in entries:
        text = read(tex)
        body = strip_comments(text)
        rel = tex.relative_to(root).as_posix()
        program = re.search(r"%\s*!TEX\s+(?:TS-)?program\s*=\s*(\w+)", text, re.I)
        cls = re.search(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}", body)
        packages = re.findall(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", body)
        children, missing = inputs_of(root, tex, set())
        whole = body + "\n".join(strip_comments(read(root / c)) for c in children)
        all_packages = sorted({x.strip() for group in re.findall(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", whole)
                               for x in group.split(",")})
        needs_unicode = bool(re.search(r"fontspec|xeCJK|\\setmainfont|\\setCJK|unicode-math|ctex", whole))
        engine = program.group(1).lower() if program else ("xelatex" if needs_unicode else "pdflatex")
        if re.search(r"\\usepackage(?:\[[^\]]*\])?\{biblatex\}", whole):
            backend = "biber" if not re.search(r"backend\s*=\s*bibtex", whole) else "bibtex"
        elif re.search(r"\\bibliography\{", whole):
            backend = "bibtex"
        else:
            backend = "none"
        fonts = sorted({f for f in WINDOWS_FONTS if f in whole})
        font_status = {f: font_available(f) for f in fonts}
        if re.search(r"fontset\s*=\s*windows", whole):
            font_status["ctex fontset=windows (needs SimSun, SimHei, KaiTi, FangSong)"] = (
                None if font_available("SimSun") is None else
                all(font_available(f) for f in ("SimSun", "SimHei", "KaiTi", "FangSong")))
        local_classes = {x.stem for x in root.rglob("*.cls")}
        class_name = cls.group(1) if cls else None
        class_path = None
        if class_name and class_name not in local_classes:
            class_path = kpse(class_name + ".cls")
        entry = {
            "main": rel, "class": class_name,
            "class_status": "project" if class_name in local_classes else ("installed" if class_path else ("missing" if class_path == "" else "unknown")),
            "suggested_engine": engine, "engine_source": "magic comment" if program else "packages",
            "bibliography_backend": backend,
            "bib_files": sorted(x.relative_to(root).as_posix() for x in root.rglob("*.bib")),
            "inputs": children, "missing_inputs": missing,
            "packages": all_packages,
            "missing_packages": [x for x in all_packages if kpse(x + ".sty") == ""],
            "windows_fonts": font_status,
        }
        report["entries"].append(entry)
    report["documented_recipe"] = recipe_text
    conflicts = []
    for e in report["entries"]:
        joined = "\n".join(recipe_text.values()).lower()
        if e["bibliography_backend"] == "bibtex" and "biber" in joined:
            conflicts.append(f"{e['main']}: README mentions biber but the source uses \\bibliography (BibTeX); the source decides, record the discrepancy")
        if e["bibliography_backend"] == "biber" and re.search(r"\bbibtex\b", joined):
            conflicts.append(f"{e['main']}: README mentions bibtex but the source loads biblatex (biber)")
        if any(v is False for v in e["windows_fonts"].values()):
            conflicts.append(f"{e['main']}: Windows-only fonts are not installed here; see references/build-guide.md#字体缺失")
    report["notes"] = conflicts
    report["tools"] = {t: bool(shutil.which(t)) for t in ("pdflatex", "xelatex", "lualatex", "bibtex", "biber", "latexmk", "pdftotext", "pdftoppm", "kpsewhich", "fc-list")}
    sys.stdout.buffer.write((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
