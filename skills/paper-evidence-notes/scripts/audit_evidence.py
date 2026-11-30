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


def page_text(path, number):
    """Return the native text of one physical PDF page, or None if unavailable."""
    try:
        import fitz
    except ImportError:
        if not shutil.which("pdftotext"):
            return None
        result = subprocess.run(
            ["pdftotext", "-f", str(number), "-l", str(number), "-layout", "-enc", "UTF-8", str(path), "-"],
            capture_output=True, timeout=30, check=False,
        )
        if result.returncode != 0:
            raise ValueError("page extraction failed")
        return result.stdout.decode("utf-8")
    with fitz.open(path) as doc:
        if number > len(doc):
            raise ValueError("page outside PDF")
        return doc[number - 1].get_text(sort=True)


def evidence_location(evidence, root):
    source = (root / evidence["source"]).resolve()
    if "line_start" in evidence:
        start = evidence["line_start"]
        return source, ("lines", str(start), str(evidence.get("line_end", start)))
    locator = fold(evidence.get("locator", "")).casefold()
    return source, ("locator", str(evidence.get("page", "")), locator)


def audit(data, root):
    errors = []
    warnings = []
    lookup = {}
    root = root.resolve()
    pages = {}
    source_lines = {}
    for ev in data.get("evidence", []):
        key = ev["id"]
        if key in lookup:
            errors.append(f"duplicate evidence: {key}")
        lookup[key] = ev
        if not ev.get("source") or not ev.get("locator") or not ev.get("excerpt"):
            errors.append(f"{key}: needs source, locator and excerpt")
        if ("line_start" in ev or "line_end" in ev) and ev.get("source") and ev.get("excerpt"):
            path = (root / ev["source"]).resolve()
            start = ev.get("line_start")
            end = ev.get("line_end", start)
            if type(start) is not int or type(end) is not int or not 1 <= start <= end:
                errors.append(f"{key}: source lines need positive inclusive indices")
            elif not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() == ".pdf":
                errors.append(f"{key}: source lines require the readable original text file")
            else:
                try:
                    if path not in source_lines:
                        source_lines[path] = path.read_text(encoding="utf-8-sig").splitlines()
                    lines = source_lines[path]
                    if end > len(lines):
                        errors.append(f"{key}: source line range exceeds the original text")
                    elif fold(ev["excerpt"]) not in fold("\n".join(lines[start - 1:end])):
                        errors.append(f"{key}: excerpt absent from declared source lines {start}-{end}")
                except (OSError, UnicodeError) as error:
                    errors.append(f"{key}: failed to read original text: {error}")
        if ev.get("text_path") and ev.get("excerpt"):
            path = (root / ev["text_path"]).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                errors.append(f"{key}: unreadable text_path")
            elif fold(ev["excerpt"]) not in fold(path.read_text(encoding="utf-8-sig")):
                errors.append(f"{key}: excerpt absent from indicated extracted source")
        number = ev.get("page")
        if number is None or not ev.get("source") or not ev.get("excerpt"):
            continue
        path = (root / ev["source"]).resolve()
        if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() != ".pdf":
            errors.append(f"{key}: physical page needs a readable PDF source under input root")
            continue
        if type(number) is not int or number < 1:
            errors.append(f"{key}: physical page must be a positive integer")
            continue
        try:
            cache_key = (path, number)
            if cache_key not in pages:
                pages[cache_key] = page_text(path, number)
            original = pages[cache_key]
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
            errors.append(f"{key}: failed to open physical page {number}: {error}")
            continue
        if ev.get("origin") in {"ocr", "visual"} or not original or not fold(original):
            warnings.append({"kind": "page_visual_check", "id": key, "page": number})
        elif fold(ev["excerpt"]) not in fold(original):
            errors.append(f"{key}: excerpt absent from declared physical page {number}")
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
        if status == "conflict":
            locations = {evidence_location(lookup[link], root) for link in links
                         if link in lookup and lookup[link].get("source")}
            if len(locations) < 2:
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
