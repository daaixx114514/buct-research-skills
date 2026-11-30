#!/usr/bin/env python3
"""Check evidence ledgers and audit claims, gaps or conflicting method values."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata

TEXT_SOURCES = {".txt", ".log", ".md", ".csv", ".tsv", ".json", ".yaml", ".yml", ".toml", ".ini", ".py"}


def fold(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()


def locator_excerpt(text, locator):
    """Limit explicit line-number locators to the specified physical lines."""
    form = re.fullmatch(r"(?:lines?\s+|第\s*)(\d+)(?:\s*[-–]\s*(\d+))?\s*(?:行)?",
                        str(locator).strip(), re.IGNORECASE)
    if not form:
        return text
    first, last = int(form[1]), int(form[2] or form[1])
    lines = text.splitlines()
    return "\n".join(lines[first - 1:last]) if 1 <= first <= last <= len(lines) else ""


def mismatched_scope(item, evidence):
    return [field for field in ("run", "scope", "value_origin")
            if item.get(field) and evidence.get(field)
            and fold(str(item[field])).casefold() != fold(str(evidence[field])).casefold()]


def audit(data, root):
    errors = []
    warnings = []
    lookup = {}
    root = root.resolve()
    for ev in data.get("evidence", []):
        key = ev["id"]
        if key in lookup:
            errors.append(f"duplicate evidence: {key}")
        lookup[key] = ev
        if not ev.get("source") or not ev.get("locator") or not ev.get("excerpt"):
            errors.append(f"{key}: needs source, locator and excerpt")
        text_path = ev.get("text_path")
        declared = (root / str(ev.get("source", ""))).resolve()
        if declared.suffix.lower() in TEXT_SOURCES and (declared.is_file() or not text_path):
            text_path = ev.get("source")
        if text_path and ev.get("excerpt"):
            path = (root / text_path).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                errors.append(f"{key}: unreadable text_path")
            else:
                try:
                    text = path.read_text(encoding="utf-8-sig")
                    if fold(ev["excerpt"]) not in fold(locator_excerpt(text, ev.get("locator", ""))):
                        errors.append(f"{key}: excerpt absent from the indicated source or line range")
                except UnicodeError:
                    errors.append(f"{key}: source needs a UTF-8 excerpt file or manual verification")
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
        if status == "conflict" and len(set(links)) < 2:
            errors.append(f"{key}: conflict requires two independently located records")
        if status in {"inference", "conflict", "missing", "not_reported"} and not item.get("reason"):
            errors.append(f"{key}: {status} requires reason")
        for link in links:
            if link not in lookup:
                errors.append(f"{key}: unknown evidence {link}")
            elif status == "supported" and item.get("parameter") and "value" in item:
                mismatch = mismatched_scope(item, lookup[link])
                if mismatch:
                    errors.append(f"{key}: parameter evidence {link} differs in {', '.join(mismatch)}")
    for item in data.get("items", []):
        for link in item.get("depends_on", []):
            if link == item["id"] or link not in ids:
                errors.append(f"{item['id']}: invalid dependency {link}")
    grouped = defaultdict(list)
    for item in data.get("items", []):
        if item.get("parameter") and "value" in item:
            k = tuple(fold(str(item.get(part, ""))).casefold()
                      for part in ("scope", "run", "parameter", "value_origin"))
            grouped[k].append(item)
    for (scope, run, parameter, origin), entries in grouped.items():
        values = {(fold(str(x["value"])), fold(str(x.get("unit", "")))) for x in entries}
        if len(values) > 1:
            warning = {"kind": "same-context alternatives", "scope": scope, "run": run,
                       "parameter": parameter, "items": [x["id"] for x in entries]}
            if origin:
                warning["value_origin"] = origin
            warnings.append(warning)
    return {"ok": not errors, "evidence_count":len(lookup), "item_count":len(ids),
            "errors":errors, "review":warnings}



def check_document_lines(document, root):
    anchors = re.compile(
        r"(?<![\w./-])((?:[\w.-]+/)*[\w.-]+\.[A-Za-z0-9]+)"
        r"(?::|,\s*lines?\s+)(\d+)(?:\s*[-–]\s*(\d+))?(?![\w/-]|\.\w)",
        re.IGNORECASE,
    )
    root = root.resolve()
    counts = {}
    errors = []
    checked = 0
    for number, line in enumerate(document.read_text(encoding="utf-8-sig").splitlines(), 1):
        for name, start, stop in anchors.findall(line):
            path = (root / name).resolve()
            if not path.is_relative_to(root) or path.suffix.lower() not in TEXT_SOURCES:
                continue
            checked += 1
            if not path.is_file():
                errors.append(f"{document.name}:{number}: source {name} is unavailable")
                continue
            try:
                if path not in counts:
                    counts[path] = len(path.read_text(encoding="utf-8-sig").splitlines())
                first, last = int(start), int(stop or start)
                if not 1 <= first <= last <= counts[path]:
                    errors.append(f"{document.name}:{number}: {name}:{start}-{stop or start} exceeds the original line range")
            except (OSError, UnicodeError) as error:
                errors.append(f"{document.name}:{number}: could not check {name}: {error}")
    return checked, errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("--source-root", type=Path, default=Path.cwd())
    p.add_argument("--out", type=Path)
    p.add_argument("--document", type=Path, action="append", default=[])
    args = p.parse_args()
    report = audit(json.loads(args.ledger.read_text(encoding="utf-8-sig")), args.source_root)
    if args.document:
        report["document_line_anchors_checked"] = 0
        for document in args.document:
            count, errors = check_document_lines(document, args.source_root)
            report["document_line_anchors_checked"] += count
            report["errors"].extend(errors)
        report["ok"] = not report["errors"]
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
