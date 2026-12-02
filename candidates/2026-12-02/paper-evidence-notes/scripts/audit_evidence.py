#!/usr/bin/env python3
"""Check evidence ledgers and audit claims, gaps or conflicting method values."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata


def fold(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()


PAGE = re.compile(r"(?:^|[\s,;])(?:physical\s+)?(?:page|p\.?)\s*(\d+)\b", re.I)
LINE = re.compile(r"(?:^|[\s,;])lines?\s+(\d+)(?:\s*[-–]\s*(\d+))?\b", re.I)


def original_location(ev):
    locator = str(ev.get("locator", ""))
    if Path(str(ev.get("source", ""))).suffix.casefold() == ".pdf":
        match = PAGE.search(locator)
        declared = (int(match[1]),) if match else ()
        explicit = (ev["page"],) if "page" in ev else ()
        kind = "page"
    else:
        match = LINE.search(locator)
        declared = (int(match[1]), int(match[2] or match[1])) if match else ()
        explicit = (ev.get("line_start"), ev.get("line_end", ev.get("line_start"))) \
            if "line_start" in ev or "line_end" in ev else ()
        kind = "lines"
    bounds = explicit or declared
    if bounds and (any(type(number) is not int or number < 1 for number in bounds)
                   or bounds[0] > bounds[-1] or (explicit and declared and explicit != declared)):
        raise ValueError(f"invalid or inconsistent {kind} locator")
    return (kind, *bounds) if bounds else (fold(locator).casefold(),)


def original_text(path, location):
    kind, *bounds = location
    if kind == "lines":
        first, last = bounds
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        if last > len(lines):
            raise ValueError("line range exceeds original file")
        return "\n".join(lines[first - 1:last])
    page = bounds[0]
    try:
        import fitz
    except ImportError:
        if not shutil.which("pdftotext"):
            return None
        result = subprocess.run(
            ["pdftotext", "-f", str(page), "-l", str(page), "-layout", "-enc", "UTF-8", str(path), "-"],
            capture_output=True, check=False, timeout=30,
        )
        if result.returncode:
            raise ValueError("physical page extraction failed")
        return result.stdout.decode("utf-8")
    with fitz.open(path) as doc:
        if page > len(doc):
            raise ValueError("page exceeds original PDF")
        return doc[page - 1].get_text(sort=True)


def audit(data, root):
    errors = []
    warnings = []
    lookup = {}
    root = root.resolve()
    locations, scoped_text = {}, {}
    for ev in data.get("evidence", []):
        key = ev["id"]
        if key in lookup:
            errors.append(f"duplicate evidence: {key}")
        lookup[key] = ev
        if not ev.get("source") or not ev.get("locator") or not ev.get("excerpt"):
            errors.append(f"{key}: needs source, locator and excerpt")
            continue
        source = (root / str(ev["source"])).resolve()
        try:
            locator = original_location(ev)
            locations[key] = (source, locator)
            if len(locator) > 1:
                if not source.is_relative_to(root) or not source.is_file():
                    raise ValueError("physical locator needs the original file under the input root")
                cache_key = (source, locator)
                if cache_key not in scoped_text:
                    scoped_text[cache_key] = original_text(source, locator)
                excerpt_scope = scoped_text[cache_key]
                if locator[0] == "page" and not fold(excerpt_scope or ""):
                    warnings.append({"kind": "page_visual_check", "id": key, "page": locator[1]})
                elif fold(ev["excerpt"]) not in fold(excerpt_scope):
                    errors.append(f"{key}: excerpt absent from declared original {locator[0]} {locator[1:]}")
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
            errors.append(f"{key}: {error}")
        if ev.get("text_path") and ev.get("excerpt"):
            path = (root / ev["text_path"]).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                errors.append(f"{key}: unreadable text_path")
            elif fold(ev["excerpt"]) not in fold(path.read_text(encoding="utf-8-sig")):
                errors.append(f"{key}: excerpt absent from indicated extracted source")
    ids = set()
    for item in data.get("items", []):
        key = item["id"]
        if key in ids:
            errors.append(f"duplicate item: {key}")
        ids.add(key)
        links = item.get("evidence_ids", [])
        status = item.get("status", "supported")
        if status in {"supported", "inference", "conflict"} and not links:
            errors.append(f"{key}: {status} requires evidence")
        if status == "conflict" and len({locations[link] for link in links if link in locations}) < 2:
            errors.append(f"{key}: conflict requires two independently located records")
        if status in {"inference", "conflict", "missing", "not_reported"} and not item.get("reason"):
            errors.append(f"{key}: {status} requires reason")
        for link in links:
            if link not in lookup:
                errors.append(f"{key}: unknown evidence {link}")
    for item in data.get("items", []):
        for link in item.get("depends_on", []):
            if link == item["id"] or link not in ids:
                errors.append(f"{item['id']}: invalid dependency {link}")
    grouped = defaultdict(list)
    for item in data.get("items", []):
        if item.get("parameter") and "value" in item:
            k = tuple(fold(str(item.get(part, ""))).casefold()
                      for part in ("scope", "run", "parameter"))
            grouped[k].append(item)
    for (scope, run, parameter), entries in grouped.items():
        values = {(fold(str(x["value"])), fold(str(x.get("unit", "")))) for x in entries}
        if len(values) > 1:
            warnings.append({"kind":"same-context alternatives", "scope":scope, "run":run,
                             "parameter":parameter, "items":[x["id"] for x in entries]})
    return {"ok": not errors, "evidence_count":len(lookup), "item_count":len(ids),
            "errors":errors, "review":warnings}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("--source-root", type=Path, default=Path.cwd())
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    report = audit(json.loads(args.ledger.read_text(encoding="utf-8-sig")), args.source_root)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"evidence ledger: {error}", file=sys.stderr)
        sys.exit(2)
