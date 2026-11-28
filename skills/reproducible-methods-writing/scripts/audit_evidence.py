#!/usr/bin/env python3
"""Check evidence ledgers and audit claims, gaps or conflicting method values."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata


def fold(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()


def audit(data, root):
    errors = []
    warnings = []
    lookup = {}
    for ev in data.get("evidence", []):
        key = ev["id"]
        if key in lookup:
            errors.append(f"duplicate evidence: {key}")
        lookup[key] = ev
        if not ev.get("source") or not ev.get("locator") or not ev.get("excerpt"):
            errors.append(f"{key}: needs source, locator and excerpt")
        if not ev.get("excerpt"):
            continue
        source_name = ev.get("text_path") or ev.get("source")
        if not isinstance(source_name, str):
            continue
        path = (root / source_name).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            if ev.get("text_path"):
                errors.append(f"{key}: unreadable text_path")
            continue
        if not ev.get("text_path") and path.suffix.lower() not in {
            ".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".ini", ".cfg",
            ".yaml", ".yml", ".log", ".py", ".toml"
        }:
            continue
        body = path.read_text(encoding="utf-8-sig")
        # A textual line locator refers to this file. PDF/page locators can
        # instead point to an extracted-text companion using text_path.
        line_range = re.match(
            r"^(?:lines?\s+|L)([1-9]\d*)(?:\s*[-–—]\s*L?([1-9]\d*))?(?=$|[,;: (])",
            str(ev.get("locator", "")), re.IGNORECASE)
        if line_range:
            first = int(line_range[1])
            last = int(line_range[2] or first)
            lines = body.splitlines()
            if first > last or last > len(lines):
                errors.append(f"{key}: line range outside {source_name}")
                continue
            body = "\n".join(lines[first-1:last])
        if fold(ev["excerpt"]) not in fold(body):
            errors.append(f"{key}: excerpt absent from indicated source location")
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
    for item in data.get("items", []):
        for link in item.get("depends_on", []):
            if link == item["id"] or link not in ids:
                errors.append(f"{item['id']}: invalid dependency {link}")
    grouped = defaultdict(list)
    for item in data.get("items", []):
        if item.get("parameter") and "value" in item:
            k = tuple(fold(str(item.get(part, ""))).casefold()
                      for part in ("scope", "run", "parameter", "value_role"))
            grouped[k].append(item)
    for (scope, run, parameter, value_role), entries in grouped.items():
        values = {(fold(str(x["value"])), fold(str(x.get("unit", "")))) for x in entries}
        if len(values) > 1:
            warnings.append({"kind":"same-context alternatives", "scope":scope, "run":run,
                             "parameter":parameter, "value_role":value_role, "items":[x["id"] for x in entries]})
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
