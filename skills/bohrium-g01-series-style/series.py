#!/usr/bin/env python3
"""Stages a validated G01 graph series and reusable working records.

This does not call the image model and does not synthesize the case's result.json.
Run the actual image tool separately as directed by SKILL.md when the case calls
for adapting or editing a reference image. Use the case's own output_contract.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import guard

HERE = Path(__file__).resolve().parent

def stable_json(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       indent=2, allow_nan=False) + "\n").encode("utf-8")

def digest(path):
    h = sha256()
    with path.open("rb") as data:
        for block in iter(lambda: data.read(262144), b""):
            h.update(block)
    return h.hexdigest()

def run_script(name, args):
    done = subprocess.run([sys.executable, "-B", str(HERE / name), *map(str, args)],
                          capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if done.returncode:
        raise ValueError(done.stderr.strip() or f"{name} failed ({done.returncode})")
    try:
        report = json.loads(done.stdout)
    except ValueError as exc:
        raise ValueError(f"{name} produced no parseable diagnostics") from exc
    if not isinstance(report, dict):
        raise ValueError(f"{name} returned invalid diagnostics")
    return report

def release_findings(plan, render_report, audit_report):
    """A preview clone or successful XML audit alone cannot clear release."""
    font = render_report.get("font_advisory")
    panels = audit_report.get("panels")
    if not isinstance(font, dict) or not isinstance(panels, list):
        raise ValueError("render or audit diagnostics are missing")
    if [p["id"] for p in panels] != [f["id"] for f in plan["figures"]]:
        raise ValueError("audit reports do not cover every planned figure")
    blocks = []
    if any(n["label"] for f in plan["figures"] for n in f["nodes"]):
        requested = plan["style"]["font_family"].strip()
        primary = font.get("local_primary") or ""
        aliases = {s.strip().casefold() for s in primary.split(",") if s.strip()}
        if not aliases or type(font.get("missing_count")) is not int:
            blocks.append("font: could not verify the named font and glyph coverage (requires Fontconfig)")
        else:
            if requested.casefold() not in aliases:
                blocks.append(f"font: unapproved substitution: requested {requested!r}, local primary {primary!r}")
            if font["missing_count"]:
                sample = ", ".join(font.get("missing_sample", []))
                blocks.append(f"font: approved font chain does not cover {font['missing_count']} required code point(s): {sample}")
    for panel in panels:
        if not isinstance(panel.get("warnings"), list):
            raise ValueError(f"layout diagnostics missing for {panel['id']}")
        blocks.extend(f"layout {panel['id']}: {w}" for w in panel["warnings"])
    return blocks

def verify_replacement(plan, previous, replace, allow_new_masters=()):
    """Check two validated plans; the caller's ID list is not proof of approval."""
    if stable_json(plan["style"]) != stable_json(previous["style"]):
        raise ValueError("Replacement must preserve the reviewed style")
    old_order = [f["id"] for f in previous["figures"]]
    if replace not in old_order or [f["id"] for f in plan["figures"]] != old_order:
        raise ValueError("Replacement must target exactly one existing figure without reordering others")
    # Python equality alone misses -0.0 vs 0, which serialize to different SVG.
    for old, new in zip(previous["figures"], plan["figures"]):
        if old["id"] != replace and stable_json(old) != stable_json(new):
            raise ValueError(f"Replacement changed a non-target figure: {old['id']}")
    before, after = previous["assets"], plan["assets"]
    for aid, original in before.items():
        if aid not in after or stable_json(after[aid]) != stable_json(original):
            raise ValueError(f"Replacement changed or removed old master: {aid}")
    if not isinstance(allow_new_masters, (list, tuple)) or not all(
            isinstance(a, str) for a in allow_new_masters):
        raise ValueError("Expected a list of new master IDs")
    allowed = set(allow_new_masters)
    if len(allowed) != len(allow_new_masters):
        raise ValueError("Duplicate --allow-new-master ID")
    added = after.keys() - before.keys()
    if allowed != added:
        raise ValueError("Replacement requires exactly the new IDs via --allow-new-master: "
                         f"undeclared={sorted(added - allowed)}, not new={sorted(allowed - added)}")
    taken = {aid.casefold() for aid in before}
    target = plan["figures"][old_order.index(replace)]
    used = {n["asset"] for n in target["nodes"]}
    for aid in sorted(added):
        if aid.casefold() in taken:
            raise ValueError(f"New master ID collides ignoring case: {aid}")
        taken.add(aid.casefold())
        if aid not in used:
            raise ValueError(f"New master is not placed in the replacement: {aid}")
    return sorted(added)

def baseline_files(old_root, staged, previous, replace, png):
    """Prove untouched final files match the supplied baseline, not just its plan."""
    if old_root.is_symlink() or not old_root.is_dir():
        raise ValueError("--baseline-output must be a real directory")
    for name in ("style.json", "audit-summary.json", "figures"):
        if (old_root / name).is_symlink():
            raise ValueError(f"unsafe baseline output entry: {name}")
    audit = guard.load(old_root / "audit-summary.json")
    if audit.get("release_gate", {}).get("status") != "passed":
        raise ValueError("baseline output was not cleared for local release")
    if audit.get("png_profile_requested") is not png:
        raise ValueError("baseline output used a different PNG mode; preserve the format")
    style = guard.load(old_root / "style.json")
    expected = {"format":"g01-working-style-v1", "style":previous["style"], "assets":previous["assets"]}
    if stable_json(style) != stable_json(expected):
        raise ValueError("baseline output style or master library does not match the baseline plan")
    verified = []
    for fig in previous["figures"]:
        if fig["id"] == replace:
            continue
        for ext in (["svg", "png"] if png else ["svg"]):
            rel = "figures/figure-" + fig["id"] + "." + ext
            old, new = old_root / rel, staged / rel
            if old.is_symlink() or not old.is_file():
                raise ValueError(f"missing or unsafe baseline file: {rel}")
            h = digest(old)
            if h != digest(new):
                raise ValueError(f"baseline output bytes changed: {rel}; do not republish untouched figures")
            verified.append({"path":rel,"sha256":h})
    return verified


def package(plan_file, output, baseline=None, png=False, replace=None, draft=False,
            allow_new_masters=(), baseline_output=None):
    plan_file = plan_file.resolve(strict=True)
    base_file = baseline.resolve(strict=True) if baseline else None
    if baseline_output is not None and base_file is None:
        raise ValueError("--baseline-output requires --baseline")
    plan = guard.load(plan_file)
    previous = guard.load(base_file) if base_file else None
    if base_file is not None and previous is None:
        raise ValueError("Invalid --baseline: expected an earlier plan, not null")
    added = []
    if replace is not None:
        if previous is None:
            raise ValueError("--replace requires --baseline")
        guard.validate(previous)
        guard.validate(plan)
        added = verify_replacement(plan, previous, replace, allow_new_masters)
    else:
        if allow_new_masters:
            raise ValueError("--allow-new-master requires --baseline and --replace")
        guard.validate(plan, previous)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists; use a new directory to avoid stale or overwritten files")
    if output.parent.exists() and not output.parent.is_dir():
        raise ValueError("Output parent is not a directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".g01-", dir=output.parent))
    try:
        art = tmp / "figures"
        opt = ["--png"] if png else []
        rd = run_script("render.py", [plan_file, "--out", art, *opt])
        # PNG and SVG must agree; decoding a non-empty PNG is insufficient.
        verify_opt = ["--compare-pixels"] if png and rd.get("preview_engine") == "inkscape" else opt
        ad = run_script("audit.py", [plan_file, art, *verify_opt])
        if png and not ad.get("same_host_pixels"):
            ad["panels"][0]["warnings"].append("PNG lacks same-host SVG pixel verification")
        blocks = release_findings(plan, rd, ad)
        if blocks and not draft:
            head = "\n  ".join(blocks[:12])
            more = f"\n  ... plus {len(blocks)-12} more" if len(blocks) > 12 else ""
            raise ValueError("release blocked; fix diagnostics or use --draft for inspection only"
                             f"\n  {head}{more}")
        baseline_verified = baseline_files(baseline_output, tmp, previous, replace, png) if baseline_output else None
        paths = []
        mapping = []
        for fig in plan["figures"]:
            fid = fig["id"]
            for ext in (["svg", "png"] if png else ["svg"]):
                artifact = art / ("figure-" + fid + "." + ext)
                if not artifact.is_file():
                    raise ValueError(f"Missing validated figure: {artifact.name}")
                paths.append({"path": "figures/" + artifact.name, "sha256": digest(artifact),
                              "bytes": artifact.stat().st_size})
            mapping.append({
                "figure_id": fid, "orientation": fig["orientation"],
                "nodes": [{k: n[k] for k in ("id", "asset", "label", "stage") if k in n}
                          for n in fig["nodes"]],
                "edges": [{k: e[k] for k in ("id", "source", "target")} for e in fig["edges"]],
            })
        rules = {"format": "g01-working-style-v1", "style": plan["style"], "assets": plan["assets"]}
        model = {"format": "g01-working-map-v1", "figures": mapping}
        for name, obj in [("style.json", rules), ("asset-map.json", model)]:
            file = tmp / name
            file.write_bytes(stable_json(obj))
            paths.append({"path": name, "sha256": digest(file), "bytes": file.stat().st_size})
        (tmp / "audit-summary.json").write_bytes(stable_json({
            "format": "g01-working-audit-v1", "intermediate_only": True,
            "plan_sha256": digest(plan_file), "baseline_sha256": digest(base_file) if base_file else None,
            "baseline_check": "replace" if replace else ("append" if base_file else None),
            "baseline_file_check": ("bytes-verified" if baseline_verified else "no-untouched-panels")
                                   if baseline_verified is not None else ("plan-only" if base_file else None),
            "baseline_verified_files": baseline_verified,
            "replacement_figure_id": replace,
            "replacement_new_master_ids": added,
            "replacement_new_master_sha256": {
                aid: sha256(stable_json(plan["assets"][aid])).hexdigest() for aid in added},
            "source_approval_verified_by_this_program": False,
            "local_svg_structure_passed": True, "png_profile_requested": png,
            "same_host_pixels": ad.get("same_host_pixels", False),
            "release_gate": {"mode": "draft" if draft else "strict",
                             "status": "draft-only" if draft else "passed",
                             "blockers": blocks},
            "font_verification": rd["font_advisory"],
            "figure_diagnostics": ad["panels"],
            "image_model_called_by_this_program": False,
            "scope": "Reviewed graph plan and actual generated files; not an independent input-to-graph judgement or official score.",
            "outputs": paths,
        }))
        if output.exists() or output.is_symlink():
            raise ValueError("Output appeared during execution; will not replace it")
        tmp.rename(output)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise

def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("plan", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--baseline", type=Path, action="append")
    p.add_argument("--baseline-output", type=Path,
                   help="also require untouched figure bytes to match a prior clean output directory")
    p.add_argument("--replace", metavar="FIGURE_ID", action="append")
    p.add_argument("--allow-new-master", action="append", default=[], metavar="ID",
                   help="replacement only; repeat for each explicitly permitted new master used in the target")
    p.add_argument("--png", action="store_true")
    p.add_argument("--draft", action="store_true",
                   help="create inspection previews only; never marks the release gate passed")
    args = p.parse_args()
    if len(args.replace or []) > 1 or len(args.baseline or []) > 1:
        p.error("use at most one --baseline and one --replace")
    try:
        package(args.plan, args.out, args.baseline[0] if args.baseline else None, args.png,
                args.replace[0] if args.replace else None, args.draft,
                allow_new_masters=args.allow_new_master, baseline_output=args.baseline_output)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        p.exit(1, f"series: {e}\n")
    if args.draft:
        print(f"Draft only (not cleared for release): {args.out}; see audit-summary.json")
    else:
        print(f"Local release checks passed in {args.out}; source proof and case contract remain separate.")

if __name__ == "__main__":
    main()
