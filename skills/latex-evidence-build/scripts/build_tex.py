"""Run a clean LaTeX build and record its convergence as JSON."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time


ENGINES = ("pdflatex", "xelatex", "lualatex")
TRACKED_SUFFIXES = {".aux", ".bbl", ".bcf", ".lof", ".lot", ".nav", ".out", ".snm", ".toc"}
RERUN = re.compile(
    r"Label\(s\) may have changed|Rerun to get|Please (?:\(re\)run|rerun)|"
    r"file .* has changed.*Rerun|Rerun LaTeX", re.I | re.S,
)
MISSING_GLYPH = re.compile(r"Missing character:.*", re.I)
UNRESOLVED = re.compile(
    r"undefined (?:references|citations)|(?:Reference|Citation) .+? undefined|"
    r"multiply[- ]defined|There were duplicate destinations|Empty bibliography|"
    r"destination with the same identifier|Missing character:", re.I | re.S,
)
FATAL = re.compile(r"^.*?:\d+:\s|^!|^(?:ERROR|FATAL) - |^I (?:couldn't open|found no) ", re.I)
WARNING = re.compile(r"^(?:LaTeX|Package .+?|Class .+?|Font)\s+.*?Warning:|^Warning--|^(?:\[\d+\]\s+\S+>\d+\s+)?WARN - ")
ADVICE = {
    "missing_dependency": "Locate the named input, class, package, or font in the supplied project or pinned environment.",
    "unresolved_reference": "Check exact keys, paths, label placement and the bibliography backend before another build.",
    "rerun_required": "Inspect the changing auxiliary files and rerun from a fresh build directory after repair.",
    "layout": "Inspect the indicated lines and compare the PDF with the assigned template.",
    "fatal": "Inspect the first actionable error and its file and line, then repair the root cause.",
    "warning": "Inspect the full message in the build log.",
    "bibliography_data": "Check the named .bib entry against the supplied reference and the chosen bibliography style.",
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(build):
    return {
        path.relative_to(build).as_posix(): sha256(path)
        for path in sorted(build.rglob("*"))
        if path.is_file() and path.suffix in TRACKED_SUFFIXES
    }


def read_log(path):
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def diagnostics(log):
    entries = []
    lines = log.splitlines()
    for index, line in enumerate(lines):
        if not (FATAL.match(line) or WARNING.match(line) or MISSING_GLYPH.match(line)
                or line.startswith(("Overfull ", "Underfull "))):
            continue
        text = line
        for continuation in lines[index + 1:index + 5]:
            if not continuation.startswith(("(", " ", "l.")):
                break
            text += " " + continuation.strip()
        if re.search(r"not found|couldn't open|cannot find|unable to find|can't find", text, re.I):
            kind = "missing_dependency"
        elif re.search(r"Warning--(?:empty |I didn't find a database entry)|WARN - .*(?:missing|not found|didn't find)", text, re.I):
            kind = "bibliography_data"
        elif FATAL.match(line):
            kind = "fatal"
        elif UNRESOLVED.search(text):
            kind = "unresolved_reference"
        elif RERUN.search(text):
            kind = "rerun_required"
        elif line.startswith(("Overfull ", "Underfull ")):
            kind = "layout"
        else:
            kind = "warning"
        location = re.match(r"^(.*?):(\d+):\s", line)
        source_line = re.search(r"\b(?:on input line |l\.)(\d+)", text)
        entries.append({
            "kind": kind,
            "message": text.strip(),
            "file": location.group(1) if location else None,
            "line": int(location.group(2)) if location else int(source_line.group(1)) if source_line else None,
            "log_line": index + 1,
            "suggestion": ADVICE[kind],
        })
    return entries


def index_project_inputs(root, build, recorder, diagnostics_list):
    """Resolve literal keys against files TeX actually read; retain ambiguous sites."""
    sources = {}
    for line in read_log(recorder).splitlines():
        if not line.startswith("INPUT "):
            continue
        path = (root / line[6:]).resolve()
        if path.is_relative_to(root) and not path.is_relative_to(build) and path.is_file():
            sources[path.relative_to(root).as_posix()] = path
    keys = {}
    spelling = re.compile(r"(?:Reference|Citation|Label)\s+['\x60]([^'\x60]+)['\x60]", re.I)
    for diagnostic in diagnostics_list:
        match = spelling.search(diagnostic["message"])
        if match:
            keys.setdefault(match[1], []).append(diagnostic)
    token = re.compile(r"\\(label|(?:eq|auto|page|name|c|C)?ref|[A-Za-z]*cite[A-Za-z]*)\*?\s*(?:\[[^\]\n]*\]\s*){0,2}\{([^{}]+)\}")
    for name, path in sorted(sources.items()):
        if not keys or path.suffix.lower() not in {".tex", ".sty", ".cls"}:
            continue
        for index, line in enumerate(read_log(path).splitlines(), 1):
            line = re.split(r"(?<!\\)%", line, maxsplit=1)[0]
            for command in token.finditer(line):
                for key in command[2].split(","):
                    for diagnostic in keys.get(key.strip(), []):
                        diagnostic.setdefault("source_candidates", []).append(
                            {"file": name, "line": index, "command": command[1]})
    return {name: sha256(path) for name, path in sorted(sources.items())}


def bibliography_control(build, stem, requested):
    bcf = build / f"{stem}.bcf"
    aux = sorted(build.rglob("*.aux"))
    top_aux = build / f"{stem}.aux"
    if requested == "biber" or (requested == "auto" and bcf.is_file()):
        return "biber", sha256(bcf) if bcf.is_file() else None
    if requested in {"auto", "bibtex"} and top_aux.is_file():
        directives = tuple(
            line for path in aux for line in read_log(path).splitlines()
            if line.startswith((r"\bibdata{", r"\bibstyle{", r"\citation{"))
        )
        if requested == "bibtex" or any(line.startswith(r"\bibdata{") for line in directives):
            return "bibtex", hashlib.sha256("\n".join(directives).encode()).hexdigest()
    return None, None


def execute(report, build, command, cwd, label, deadline, env=None):
    log_name = f"{len(report['commands']) + 1:02d}-{label}.txt"
    step = {"command": list(map(str, command)), "cwd": str(cwd), "transcript": log_name}
    report["commands"].append(step)
    with (build / log_name).open("wb") as transcript:
        try:
            run = subprocess.run(
                command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=transcript,
                stderr=subprocess.STDOUT, env=env, timeout=max(0.1, deadline - time.monotonic()),
            )
            step["returncode"] = run.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            step["returncode"] = None
            report["state"] = "blocked"
            report["reason"] = f"{type(error).__name__}: {error}"
    return step["returncode"]


def build_document(args, root, main, build, report):
    engine = shutil.which(args.engine)
    if not engine:
        report.update(state="blocked", reason=f"{args.engine} was not found on PATH")
        return
    deadline = time.monotonic() + args.timeout
    if execute(report, build, [engine, "--version"], root, "version", deadline) != 0:
        if report["state"] != "blocked":
            report.update(state="blocked", reason="TeX engine version check failed")
        return
    relative_main = main.relative_to(root)
    command = [
        engine, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error",
        "-recorder", "-no-shell-escape", f"-output-directory={build}",
        f"./{relative_main.as_posix()}",
    ]
    previous = None
    finished_bibliography = None
    log = build / f"{main.stem}.log"
    pdf = build / f"{main.stem}.pdf"
    for pass_number in range(1, args.max_passes + 1):
        code = execute(report, build, command, root, "tex", deadline)
        report["tex_passes"] = pass_number
        report["diagnostics_log"] = log.name if log.is_file() else report["commands"][-1]["transcript"]
        report["diagnostics"] = diagnostics(read_log(build / report["diagnostics_log"]))
        if code is None:
            break
        if code != 0:
            report.update(state="failed", reason="TeX returned a nonzero exit code")
            break

        backend, control_hash = bibliography_control(build, main.stem, args.bibliography)
        report["bibliography"] = backend
        if backend and not control_hash:
            report.update(state="failed", reason=f"{backend} control file was not generated")
            break
        if backend and finished_bibliography != (backend, control_hash):
            executable = shutil.which(backend)
            if not executable:
                report.update(state="blocked", reason=f"{backend} was not found on PATH")
                break
            if backend == "biber":
                bibliography_args = [executable, f"--input-directory={build}", f"--output-directory={build}", main.stem]
                code = execute(report, build, bibliography_args, root, backend, deadline)
            else:
                env = os.environ.copy()
                for variable in ("BIBINPUTS", "BSTINPUTS"):
                    env[variable] = str(root) + os.pathsep + env.get(variable, "") + os.pathsep
                code = execute(report, build, [executable, main.stem], build, backend, deadline, env)
            bibliography_log = build / f"{main.stem}.blg"
            report["bibliography_log"] = bibliography_log.name if bibliography_log.is_file() else report["commands"][-1]["transcript"]
            report["bibliography_diagnostics"] = diagnostics(read_log(build / report["bibliography_log"]))
            if code != 0:
                if code is not None:
                    report.update(state="failed", reason=f"{backend} returned a nonzero exit code")
                break
            finished_bibliography = (backend, control_hash)
            previous = None
            continue

        current = snapshot(build)
        report["changing_auxiliary_files"] = sorted(
            name for name in current.keys() | (previous or {}).keys()
            if current.get(name) != (previous or {}).get(name)
        )
        if previous == current:
            if any(item["kind"] == "rerun_required" for item in report["diagnostics"]):
                report.update(state="needs_review", reason="Rerun warning persists with identical auxiliary files")
            elif not pdf.is_file() or not pdf.stat().st_size:
                report.update(state="failed", reason="TeX did not produce a nonempty PDF")
            elif any(item["kind"] in {"bibliography_data", "missing_dependency", "fatal"}
                     for item in report.get("bibliography_diagnostics", [])):
                report.update(state="needs_review", reason="Bibliography backend reported incomplete data or a missing input")
            elif any(item["kind"] in {"unresolved_reference", "missing_dependency"} or
                     item["message"].startswith("Overfull ") for item in report["diagnostics"]):
                report.update(state="needs_review", reason="Final log contains unresolved references, glyphs, inputs or overfull boxes")
            else:
                report.update(state="built", reason="Auxiliary files stabilized across consecutive TeX passes")
            break
        previous = current
    else:
        report.update(state="needs_review", reason="Pass limit reached before confirming convergence")

    if pdf.is_file() and pdf.stat().st_size:
        report["pdf"] = {"path": pdf.name, "sha256": sha256(pdf)}
    recorder = build / f"{main.stem}.fls"
    if recorder.is_file():
        report["dependency_recorder"] = recorder.name
        report["project_inputs_sha256"] = index_project_inputs(root, build, recorder, report.get("diagnostics", []))
    report["package_versions"] = [line.strip() for line in read_log(log).splitlines()
                                  if line.startswith(("Package:", "Document Class:"))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--main", type=Path, required=True, help="Main TeX path relative to project root")
    parser.add_argument("--run-dir", type=Path, required=True, help="New directory outside the source tree")
    parser.add_argument("--engine", choices=ENGINES, required=True)
    parser.add_argument("--bibliography", choices=("auto", "bibtex", "biber", "none"), default="auto")
    parser.add_argument("--max-passes", type=int, default=6)
    parser.add_argument("--timeout", type=float, default=150, help="Wall-clock budget in seconds")
    args = parser.parse_args()
    root = args.project.resolve()
    source = (root / args.main).resolve()
    build = args.run_dir.resolve()
    if args.main.is_absolute() or not source.is_relative_to(root) or source.suffix.lower() != ".tex" or not source.is_file():
        parser.error("--main must name an existing .tex file below --project")
    if build.is_relative_to(root) or build.exists():
        parser.error("--run-dir must be a new path outside --project")
    if args.max_passes < 2 or not 0 < args.timeout <= 3600:
        parser.error("use at least two TeX passes and a timeout between 0 and 3600 seconds")
    build.mkdir(parents=True)
    # An \include such as chapters/one needs the output subdirectory for its .aux file.
    for directory, children, _ in os.walk(root):
        children[:] = [name for name in children if not name.startswith(".") and not (Path(directory) / name).is_symlink()]
        (build / Path(directory).relative_to(root)).mkdir(exist_ok=True)
    report = {"main": args.main.as_posix(), "engine": args.engine, "commands": [], "state": "failed"}
    build_document(args, root, source, build, report)
    (build / "build-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['state']}: {report['reason']}. See {build / 'build-report.json'}")
    return {"built": 0, "blocked": 2}.get(report["state"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
