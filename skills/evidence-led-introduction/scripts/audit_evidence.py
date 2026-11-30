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


def page_number(locator):
    match = re.match(r"^\s*(?:(?:physical\s+)?p(?:age)?\.?|物理(?:第)?|第)\s*(\d+)", str(locator), re.I)
    return int(match[1]) if match else None


def extract_text(path, locator):
    if path.suffix.casefold() != ".pdf":
        text = path.read_text(encoding="utf-8-sig")
        span = re.match(r"^\s*(?:lines?\s+|第\s*)(\d+)(?:\s*[-–]\s*(\d+))?", str(locator), re.I)
        if not span:
            return text
        first, last = int(span[1]), int(span[2] or span[1])
        lines = text.splitlines()
        if not 1 <= first <= last <= len(lines):
            raise ValueError(f"source line range {first}-{last} is outside the file")
        return "\n".join(lines[first - 1:last])
    page = page_number(locator)
    bounds = ["-f", str(page), "-l", str(page)] if page else []
    result = subprocess.run(
        ["pdftotext", "-layout", "-enc", "UTF-8", *bounds, str(path), "-"],
        capture_output=True, check=True, timeout=20,
    )
    return result.stdout.decode("utf-8")


def audit(data, root):
    errors = []
    warnings = []
    lookup = {}
    checked = {}
    for ev in data.get("evidence", []):
        key = ev["id"]
        if key in lookup:
            errors.append(f"duplicate evidence: {key}")
        lookup[key] = ev
        if not ev.get("source") or not ev.get("locator") or not ev.get("excerpt"):
            errors.append(f"{key}: needs source, locator and excerpt")
        source = ev.get("source")
        raw = source if isinstance(source, str) and (root / source).is_file() else ev.get("text_path")
        if raw and ev.get("excerpt"):
            path = (root / raw).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                errors.append(f"{key}: unreadable text_path")
            else:
                # Cache the actual page/locator, including failures, during one audit.
                location = ev["locator"]
                if path.suffix.casefold() == ".pdf":
                    lexical = page_number(location)
                    explicit = ev.get("page", lexical)
                    if explicit is not None and (type(explicit) is not int or explicit < 1):
                        errors.append(f"{key}: physical page must be a positive integer")
                        continue
                    if lexical is not None and explicit != lexical:
                        errors.append(f"{key}: physical page disagrees with locator")
                        continue
                    if explicit is not None:
                        location = f"page {explicit}"
                cache_key = path, location
                if cache_key not in checked:
                    try:
                        checked[cache_key] = fold(extract_text(path, location))
                    except UnicodeError:
                        checked[cache_key] = ""
                    except ValueError as error:
                        checked[cache_key] = error
                    except (OSError, subprocess.SubprocessError):
                        checked[cache_key] = ""
                text = checked[cache_key]
                if isinstance(text, ValueError):
                    errors.append(f"{key}: {text}")
                    continue
                if not text:
                    warnings.append(f"{key}: source text unavailable; inspect the original and record a manual check")
                elif fold(ev["excerpt"]) not in text:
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
