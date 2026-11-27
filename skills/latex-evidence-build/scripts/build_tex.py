"""Build and verify evidence-backed LaTeX manuscripts."""

from decimal import Decimal, DecimalException, ROUND_HALF_UP
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time


# Build tex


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


def main_build_tex(argv):
    parser = argparse.ArgumentParser(prog=f"{Path(sys.argv[0]).name} build", description='Build a TeX project and save the compiler report.')
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--main", type=Path, required=True, help="Main TeX path relative to project root")
    parser.add_argument("--run-dir", type=Path, required=True, help="New directory outside the source tree")
    parser.add_argument("--engine", choices=ENGINES, required=True)
    parser.add_argument("--bibliography", choices=("auto", "bibtex", "biber", "none"), default="auto")
    parser.add_argument("--max-passes", type=int, default=6)
    parser.add_argument("--timeout", type=float, default=150, help="Wall-clock budget in seconds")
    args = parser.parse_args(argv)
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


# Release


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


def main_release(argv):
    p = argparse.ArgumentParser(prog=f"{Path(sys.argv[0]).name} release", description='Rebuild a clean copy and export the PDF and evidence.')
    for name in ("project", "main", "work", "evidence", "pdf"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--before", type=Path, help="original editable template/project, when supplied")
    p.add_argument("--prepare", action="append", default=[], metavar="LOCAL.py",
                   help="run a trusted project-local Python data/asset generator in the clean copy; repeat in order")
    p.add_argument("--engine", choices=("pdflatex","xelatex","lualatex"), required=True)
    p.add_argument("--bibliography", choices=("auto","none","bibtex","biber"), default="auto")
    p.add_argument("--timeout", type=int, default=150)
    a = p.parse_args(argv)
    project, work, evidence, pdf = (x.resolve() for x in (a.project, a.work, a.evidence, a.pdf))
    before = a.before.resolve() if a.before else None
    if not project.is_dir() or (before and not before.is_dir()):
        p.error("source directory missing")
    if a.main.is_absolute() or not (project/a.main).resolve().is_relative_to(project):
        p.error("--main must be inside the deliverable project")
    if work.is_relative_to(project) or evidence.is_relative_to(project) or pdf.is_relative_to(evidence):
        p.error("choose separate source, work and evidence directories; keep the PDF outside evidence")
    if evidence.exists() and (not evidence.is_dir() or any(evidence.iterdir())):
        p.error("--evidence must be a new or empty directory")
    if pdf.exists() or pdf.suffix.lower() != ".pdf":
        p.error("choose a fresh PDF destination to avoid confusing an old PDF with this build")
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
        command = [sys.executable,str(Path(__file__).resolve()),"build","--project",str(copy),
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


# Check facts


@lru_cache(maxsize=128)
def read_page(path, page):
    if path.suffix.lower() == ".pdf":
        if type(page) is not int or page < 1:
            raise ValueError("specify a one-based physical PDF page")
        run = subprocess.run(
            ["pdftotext", "-f", str(page), "-l", str(page), "-layout", "-enc", "UTF-8", str(path), "-"],
            capture_output=True, timeout=30, check=True,
        )
        return run.stdout.decode("utf-8")
    if page is not None:
        raise ValueError("page applies only to PDF")
    return path.read_text(encoding="utf-8-sig")


def locate(root, spec):
    path = (root / spec["file"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"file missing or outside root: {spec['file']}")
    block = read_page(path, spec.get("page"))
    pattern = re.compile(spec["pattern"], re.MULTILINE)
    if "value" not in pattern.groupindex:
        raise ValueError("pattern needs a named (?P<value>...) capture")
    matches = pattern.finditer(block)
    match = next(matches, None)
    if match is None or next(matches, None) is not None or match.group("value") is None:
        raise ValueError(f"need one unambiguous match in {spec['file']}")
    return {"file": spec["file"], "page": spec.get("page"),
            "line": block.count("\n", 0, match.start("value")) + 1,
            "context": match.group(0), "value": match.group("value")}


def decimal(value):
    number = Decimal(value.strip().replace("−", "-"))
    if not number.is_finite():
        raise ValueError("a finite decimal is required")
    return number


def from_csv(root, spec):
    path = (root / spec["file"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError("source table must be inside source root")
    column = spec["column"]
    where = spec.get("where", {})
    records = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=spec.get("delimiter", ","))
        headings = reader.fieldnames or []
        if len(set(headings)) != len(headings) or not {column, *where}.issubset(headings):
            raise ValueError("missing or duplicate source column")
        for row in reader:
            if all(row[key] == val for key, val in where.items()):
                if row[column] is None or not row[column].strip():
                    raise ValueError(f"missing observation on line {reader.line_num}; review inclusion")
                records.append((reader.line_num, row[column]))
    values = [decimal(v) for _, v in records]
    if not values or ("expected_n" in spec and len(values) != spec["expected_n"]):
        raise ValueError(f"check group selection: found {len(values)} observations")
    mean = sum(values) / len(values)
    operation = spec["operation"]
    if operation == "mean":
        result = mean
    elif operation == "sample_sd" and len(values) >= 2:
        result = (sum((x-mean)**2 for x in values) / (len(values)-1)).sqrt()
    elif operation == "sum":
        result = sum(values)
    elif operation == "count":
        result = Decimal(len(values))
    else:
        raise ValueError("choose mean, sample_sd (n >= 2), sum or count")
    exact = str(result)
    if "places" in spec:
        places = spec["places"]
        if type(places) is not int or not 0 <= places <= 16:
            raise ValueError("places must be an integer from 0 to 16")
        result = result.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return {"file": spec["file"], "column":column, "where":where, "rows":records,
            "operation":operation, "unrounded":exact, "value":str(result)}


def audit(rule, source, output):
    record = {"id": rule.get("id"), "state": "unverified"}
    try:
        if not record["id"]:
            raise ValueError("missing fact id")
        record["source"] = (from_csv(source, rule["source"]) if "operation" in rule["source"]
                            else locate(source, rule["source"]))
        record["target"] = locate(output, rule["target"])
        old, new = (record[k]["value"] for k in ("source", "target"))
        if rule["kind"] == "decimal":
            same = decimal(old) == decimal(new)
        elif rule["kind"] == "text":
            same = old.split() == new.split()
        else:
            raise ValueError("kind must be decimal or text")
        record["state"] = "match" if same else "mismatch"
    except (OSError, UnicodeError, KeyError, TypeError, ValueError, re.error,
            DecimalException, csv.Error, subprocess.SubprocessError) as exc:
        record["reason"] = str(exc)
    return record


def main_check_facts(argv):
    parser = argparse.ArgumentParser(prog=f"{Path(sys.argv[0]).name} check-facts", description='Verify selected values against their original sources.')
    for name in ("source", "output", "map", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        raw = args.map.read_bytes()
        rules = json.loads(raw)
        if not isinstance(rules, list) or not rules or not all(isinstance(x, dict) for x in rules):
            raise ValueError("supply a nonempty array of fact checks")
        ids = [row.get("id") for row in rules]
        if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("each check needs a unique string id")
        rows = [audit(rule, args.source.resolve(), args.output.resolve()) for rule in rules]
        report = {"map_sha256": hashlib.sha256(raw).hexdigest(), "checks": rows}
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(", ".join(f"{state}={sum(r['state'] == state for r in rows)}"
                        for state in ("match", "mismatch", "unverified")))
        return int(any(r["state"] != "match" for r in rows))
    except (OSError, ValueError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


# Check delivery


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(contract, result):
    errors, manual = [], []
    if isinstance(contract, dict) and any(k in contract for k in ("properties", "$schema", "required")):
        for key in contract.get("required", []):
            if key not in result:
                errors.append(f"missing required field: {key}")
        if "properties" in contract or "$schema" in contract:
            try:
                from jsonschema.validators import validator_for
                cls = validator_for(contract)
                cls.check_schema(contract)
                errors.extend(f"{e.json_path}: {e.message}" for e in cls(contract).iter_errors(result))
            except ImportError:
                manual.append("jsonschema unavailable: inspect types, enums and nested constraints manually")
            except Exception as exc:
                manual.append(f"schema validation incomplete: {exc}")
    elif isinstance(contract, dict):
        for key in contract:
            if key not in result:
                errors.append(f"missing contract field: {key}")
        manual.append("field-map descriptions and value types require inspection against the case")
    elif isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                key = item
            elif isinstance(item, dict) and isinstance(item.get("name"), str):
                if item.get("required") is False and item["name"] not in result:
                    continue
                key = item["name"]
                kind = item.get("type")
                if key in result and isinstance(kind, str):
                    types = {"string": (str,), "array": (list,), "object": (dict,), "integer": (int,),
                             "boolean": (bool,), "number": (int, float), "null": (type(None),)}
                    if kind in types and type(result[key]) not in types[kind]:
                        errors.append(f"{key}: expected {kind}")
                    elif kind not in types:
                        manual.append(f"{key}: check case-defined type {kind}")
            else:
                manual.append("inspect the unrecognized field descriptor in the case")
                continue
            if key not in result:
                errors.append(f"missing contract field: {key}")
    else:
        manual.append("inspect the actual contract notation and reconcile every requested item")
    return errors, manual


def main_check_delivery(argv):
    parser = argparse.ArgumentParser(prog=f"{Path(sys.argv[0]).name} check-delivery", description='Check the case contract and required files.')
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--artifact", action="append", default=[], help="required file, relative to output")
    parser.add_argument("--artifacts-only", action="store_true",
                        help="local artifact task without result.json or output_contract")
    args = parser.parse_args(argv)
    root = args.output.resolve()
    try:
        case = load(args.case)
        if not isinstance(case, dict):
            raise ValueError("case must be a JSON object")
        errors, manual = [], []
        if args.artifacts_only:
            if "output_contract" in case or not args.artifact:
                raise ValueError("artifact-only checks require explicit files and a case without output_contract")
        else:
            result = load(root / "result.json")
            if not isinstance(result, dict):
                raise ValueError("result must be a JSON object")
            errors, manual = check(case.get("output_contract"), result)
            case_key = next((k for k in ("case_id", "id") if k in case), None)
            if case_key is None or "case_id" not in result or result["case_id"] != case[case_key]:
                errors.append("result.case_id missing or different from the supplied case identifier")
        for name in args.artifact:
            path = (root / name).resolve()
            if Path(name).is_absolute() or not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
                errors.append(f"missing, empty or outside output: {name}")
            elif path.suffix.lower() == ".pdf":
                with path.open("rb") as handle:
                    if handle.read(5) != b"%PDF-":
                        errors.append(f"invalid PDF header: {name}")
    except (OSError, ValueError, TypeError) as exc:
        errors, manual = [str(exc)], []
    print(json.dumps({"errors": errors, "manual_review": manual}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


# Manuscript values


ESCAPE = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
          "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
          "^": r"\textasciicircum{}"}


class ManuscriptValues:
    def __init__(self):
        self.entries = {}

    def add(self, key, value, *, source, calculation=None, unit=None, places=None):
        """Use source to identify raw cells/rows, a paper locator, or a signed record."""
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]*", key) or key in self.entries:
            raise ValueError(f"invalid or duplicate manuscript value key: {key}")
        if not source or value is None:
            raise ValueError(f"provide a value and source locator for {key}")
        raw = str(value)
        if not raw.strip() or "\n" in raw or "\r" in raw:
            raise ValueError(f"{key}: use a single-line value")
        shown = raw
        if places is not None:
            d = Decimal(raw)
            if not d.is_finite() or type(places) is not int or not 0 <= places <= 16:
                raise ValueError(f"{key}: expected finite number and 0..16 decimal places")
            shown = format(d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f")
        self.entries[key] = dict(value=raw, display=shown, unit=unit, source=source, calculation=calculation)

    def write(self, tex, ledger):
        """Write after validation so all uses of one key share the same displayed value."""
        if not self.entries:
            raise ValueError("no manuscript values")
        tex, ledger = Path(tex), Path(ledger)
        if tex.resolve() == ledger.resolve():
            raise ValueError("TeX and JSON need distinct paths")
        lines = [r"\newcommand{\ManuscriptValue}[1]{\ifcsname mval:#1\endcsname"
                 r"\csname mval:#1\endcsname\else\PackageError{manuscript-values}"
                 r"{Unknown value #1}{Check the preparation script and rerun it}\fi}"]
        for key, item in self.entries.items():
            safe = "".join(ESCAPE.get(ch, ch) for ch in item["display"])
            lines.append(r"\expandafter\def\csname mval:" + key + r"\endcsname{" + safe + "}")
        contents = [(tex, "\n".join(lines)+"\n"), (ledger, json.dumps(self.entries, ensure_ascii=False, indent=2)+"\n")]
        for path, data in contents:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf-8")


COMMANDS = {
    "build": (main_build_tex, "Build a TeX project."),
    "release": (main_release, "Export a rebuilt PDF and its evidence."),
    "check-facts": (main_check_facts, "Check facts against source material."),
    "check-delivery": (main_check_delivery, "Check the case result and output files."),
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name, (_, summary) in COMMANDS.items():
        subcommands.add_parser(name, help=summary, add_help=False)
    args = parser.parse_args(argv[:1])
    action, _ = COMMANDS[args.command]
    return action(argv[1:])


if __name__ == "__main__":
    sys.exit(main())
