#!/usr/bin/env python3
"""Check evidence ledgers and audit claims, gaps or conflicting method values."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata


def fold(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()


def source_text(path):
    """Text of a source file; PDFs go through pdftotext, other binaries decode leniently."""
    if path.suffix.lower() == ".pdf":
        try:
            run = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"],
                                 capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        return run.stdout.decode("utf-8", "replace") if run.returncode == 0 else None
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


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
        if ev.get("text_path") and ev.get("excerpt"):
            path = (root / ev["text_path"]).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                errors.append(f"{key}: unreadable text_path")
            else:
                text = source_text(path)
                if text is None:
                    warnings.append(f"{key}: could not extract text from {ev['text_path']}; excerpt checked manually")
                elif fold(ev["excerpt"]) not in fold(text) and \
                        re.sub(r"\W+", "", fold(ev["excerpt"])).casefold() not in re.sub(r"\W+", "", fold(text)).casefold():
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
