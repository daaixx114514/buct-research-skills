#!/usr/bin/env python3
"""Find bibliographic identity candidates and audit numeric citations after human/agent matching."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote

MARK = re.compile(r"\[\s*(\d+(?:\s*[-–—]\s*\d+)?(?:\s*[,;]\s*\d+(?:\s*[-–—]\s*\d+)?)*)\s*\]")
DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.I)


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFKC", str(value)).casefold() if c.isalnum())


def doi(value):
    clean = unquote(str(value).strip())
    clean = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", clean, flags=re.I)
    return clean.casefold() if DOI.fullmatch(clean) else ""


def creator(record):
    authors = record.get("authors", [])
    if not authors:
        return ""
    value = authors[0] if isinstance(authors, list) else authors.split(";")[0]
    if isinstance(value, dict):
        value = value.get("family") or value.get("literal", "")
    return norm(value)


def candidates(records):
    flags = []
    for record in records:
        if record.get("doi") and not doi(record["doi"]):
            flags.append({"id":record["id"], "reason":"malformed DOI; verify with the source"})
    pairs = []
    grouped = defaultdict(list)
    for record in records:
        if doi(record.get("doi", "")):
            grouped[("doi", doi(record["doi"]))].append(record)
        title, first, year = norm(record.get("title", "")), creator(record), str(record.get("year", ""))
        if len(title) >= 7 and first and year:
            grouped[("metadata", title, first, year)].append(record)
    seen = set()
    for key, group in grouped.items():
        for x, y in combinations(group, 2):
            ids = tuple(sorted([x["id"], y["id"]]))
            xd, yd = doi(x.get("doi", "")), doi(y.get("doi", ""))
            if ids in seen:
                continue
            if key[0] == "doi":
                reason = "same normalized DOI"
            elif xd and yd and xd != yd:
                reason = "similar metadata, distinct DOIs: confirm versions or collision"
            else:
                reason = "same normalized title, first author and year; verify original records"
            seen.add(ids)
            pairs.append({"ids":ids, "reason":reason, "dois":[xd or None, yd or None]})
    return {"record_count":len(records), "candidate_pairs":pairs, "review":flags}


def brackets(text):
    for match in MARK.finditer(text):
        indices = []
        for component in re.split(r"[,;]", match.group(1)):
            start, *end = map(int, re.split(r"\s*[-–—]\s*", component.strip()))
            if end and (end[0] < start or end[0]-start > 200):
                raise ValueError(f"invalid citation range at offset {match.start()}: {component}")
            indices.extend(range(start, end[0]+1) if end else [start])
        yield match.start(), indices


def audit_numeric(text, bibliography):
    numbers = [row["number"] for row in bibliography]
    mentions = list(brackets(text))
    cited = list(dict.fromkeys(i for _, indices in mentions for i in indices))
    expected = list(range(1, len(numbers)+1))
    return {"citation_markers":len(mentions), "first_seen":cited,
            "duplicates":[n for n, count in Counter(numbers).items() if count > 1],
            "unresolved":[n for n in cited if n not in numbers],
            "uncited":[n for n in numbers if n not in cited],
            "bibliography_contiguous":numbers == expected,
            "order_consistent":cited == expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    dedup = sub.add_parser("candidates")
    dedup.add_argument("records", type=Path)
    check = sub.add_parser("numeric")
    check.add_argument("body", type=Path)
    check.add_argument("bibliography", type=Path)
    args = parser.parse_args()
    read = lambda path: json.loads(path.read_text(encoding="utf-8-sig"))
    if args.command == "candidates":
        records = read(args.records)
        ids = [row["id"] for row in records]
        if len(ids) != len(set(ids)):
            raise ValueError("record IDs must be unique")
        report = candidates(records)
    else:
        report = audit_numeric(args.body.read_text(encoding="utf-8-sig"), read(args.bibliography))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"citation audit: {error}", file=sys.stderr)
        sys.exit(2)
