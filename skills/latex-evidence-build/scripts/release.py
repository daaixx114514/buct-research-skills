"""Rebuild the editable delivery from a clean copy and export reviewable evidence."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


AUX = {".aux", ".bcf", ".blg", ".fdb_latexmk", ".fls", ".log", ".lof", ".lot",
       ".nav", ".out", ".snm", ".synctex", ".toc", ".xdv"}
SKIP = {".git", "__pycache__", ".venv", ".svn"}
EDITABLE = {".tex", ".bib", ".cls", ".sty", ".bst", ".csv", ".tsv"}


def inventory(root, exclude, use_bbl):
    files = {}
    for p in root.rglob("*"):
        rel = p.relative_to(root)
        if p in exclude or SKIP.intersection(rel.parts) or not p.is_file():
            continue
        if p.suffix in AUX or p.name.endswith((".synctex.gz", ".run.xml")) or (p.suffix == ".bbl" and not use_bbl):
            continue
        if not p.resolve().is_relative_to(root):
            raise ValueError(f"project input points outside the source tree: {rel}")
        files[rel.as_posix()] = p
    return files


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def diff_sources(before, after, evidence):
    if before is None:
        return
    old = inventory(before, set(), True)
    patch = []
    for name in sorted(old.keys() | after.keys()):
        if Path(name).suffix.lower() not in EDITABLE:
            continue
        def lines(files):
            return files[name].read_text(encoding="utf-8-sig", errors="replace").splitlines() if name in files else []
        patch.extend(difflib.unified_diff(lines(old), lines(after), fromfile="before/"+name,
                                          tofile="after/"+name, lineterm=""))
    (evidence / "source.diff").write_text("\n".join(patch) + ("\n" if patch else ""), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("project", "main", "work", "evidence", "pdf"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--before", type=Path, help="original editable template/project, when supplied")
    p.add_argument("--prepare", action="append", default=[], metavar="LOCAL.py",
                   help="run a trusted project-local Python data/asset generator in the clean copy; repeat in order")
    p.add_argument("--engine", choices=("pdflatex","xelatex","lualatex"), required=True)
    p.add_argument("--bibliography", choices=("auto","none","bibtex","biber"), default="auto")
    p.add_argument("--timeout", type=int, default=150)
    a = p.parse_args()
    project, work, evidence, pdf = (x.resolve() for x in (a.project, a.work, a.evidence, a.pdf))
    before = a.before.resolve() if a.before else None
    if not project.is_dir() or (before and not before.is_dir()):
        p.error("source directory missing")
    if a.main.is_absolute() or not (project/a.main).resolve().is_relative_to(project):
        p.error("--main must be inside the deliverable project")
    if work.is_relative_to(project) or evidence.is_relative_to(project) or pdf.is_relative_to(evidence):
        p.error("choose separate source, work and evidence directories; keep the PDF outside evidence")
    if pdf.suffix.lower() != ".pdf":
        p.error("--pdf must end with .pdf")
    if evidence.exists() and (not evidence.is_dir() or (any(evidence.iterdir()) and not (evidence/"release.json").is_file())):
        p.error("--evidence must be new, empty, or a previous release evidence directory")
    # A rebuild replaces the previous evidence and PDF so stale output never survives a failed build.
    if evidence.exists():
        shutil.rmtree(evidence)
    if pdf.exists():
        pdf.unlink()
    evidence.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="release-", dir=work))
    copy = trial/"project"
    copy.mkdir()
    build = trial/"build"
    info = {"state":"failed", "engine":a.engine, "main":a.main.as_posix(), "pdf_exported":False}
    try:
        files = inventory(project, {pdf, project/a.main.with_suffix(".pdf")}, a.bibliography=="none")
        for name, path in files.items():
            target = copy/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path,target)
        info["source_sha256"] = {name:digest(copy/name) for name in sorted(files)}
        diff_sources(before,files,evidence)
        info["recipe"] = {"cwd":"editable project root","main":a.main.as_posix(),
                          "engine":a.engine,"bibliography":a.bibliography,"prepare":a.prepare}
        info["preprocessing"] = []
        for index, name in enumerate(a.prepare, 1):
            script = (copy/name).resolve()
            if Path(name).is_absolute() or not script.is_relative_to(copy) or script.suffix != ".py" or not script.is_file():
                raise ValueError(f"prepare script must be a project-local Python file: {name}")
            logname = f"prepare-{index}.txt"
            with (evidence/logname).open("wb") as stream:
                prep = subprocess.run([sys.executable, str(script)], cwd=copy, timeout=a.timeout,
                                      stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
            info["preprocessing"].append({"script":name, "exit":prep.returncode, "transcript":logname})
            if prep.returncode:
                raise ValueError(f"preparation failed: {name}; see {logname}")
        command = [sys.executable,str(Path(__file__).with_name("build_tex.py")),"--project",str(copy),
                   "--main",a.main.as_posix(),"--run-dir",str(build),"--engine",a.engine,
                   "--bibliography",a.bibliography,"--timeout",str(a.timeout)]
        run = subprocess.run(command, capture_output=True, text=True, errors="replace")
        info["runner_exit"] = run.returncode
        if not (build/"build-report.json").is_file():
            raise ValueError(run.stderr.strip() or run.stdout.strip() or "runner produced no build report")
        report = json.loads((build/"build-report.json").read_text(encoding="utf-8"))
        info.update(state=report["state"], reason=report["reason"], tex_passes=report.get("tex_passes",0))
        if report.get("dependency_recorder"):
            original_reads = set()
            recorder = build/report["dependency_recorder"]
            for line in recorder.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("INPUT "):
                    read = (copy / line[6:]).resolve()
                    if read.is_relative_to(project) or (before and read.is_relative_to(before)):
                        original_reads.add(str(read))
            if original_reads:
                info["nonportable_inputs"] = sorted(original_reads)
                if info["state"] == "built":
                    info.update(state="needs_review", reason="clean copy still read files from an original source tree")
        logs = {entry["transcript"] for entry in report["commands"]}
        logs.update(report[k] for k in ("diagnostics_log","bibliography_log","dependency_recorder") if report.get(k))
        for name in sorted(logs | {"build-report.json"}):
            shutil.copyfile(build/name,evidence/name)
        if report.get("pdf") and info["state"] in ("built","needs_review"):
            pdf.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(build/report["pdf"]["path"],pdf)
            info.update(pdf_exported=True,pdf_sha256=digest(pdf))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        info.update(state="failed", reason=str(exc))
    (evidence/"release.json").write_text(json.dumps(info, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
    print(info["state"], info.get("reason",""), str(evidence/"release.json"), sep="\n")
    return {"built":0,"blocked":2}.get(info["state"],1)


if __name__ == "__main__":
    sys.exit(main())
