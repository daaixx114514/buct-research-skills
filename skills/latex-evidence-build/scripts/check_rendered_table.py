"""Compare every selected row in a data table to its labelled value in the rendered PDF."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess
import sys


def number(value):
    n = Decimal(value.strip().replace("−", "-"))
    if not n.is_finite():
        raise ValueError("expected a finite number")
    return n


def check(args):
    delimiter = args.delimiter or ("\t" if args.source.suffix.lower() == ".tsv" else ",")
    filters = {}
    for item in args.where:
        col, eq, value = item.partition("=")
        if not col or not eq or col in filters:
            raise ValueError("--where requires a distinct column=value")
        filters[col] = value
    expected = {}
    with args.source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=delimiter)
        headings = reader.fieldnames or []
        if len(headings) != len(set(headings)) or not {args.key, args.value, *filters} <= set(headings):
            raise ValueError("source columns missing or duplicated")
        for row in reader:
            if all(row[k] == v for k, v in filters.items()):
                key = (row[args.key] or "").strip()
                if not key or key in expected:
                    raise ValueError("source keys missing or duplicated after filtering")
                expected[key] = (reader.line_num, number(row[args.value]))
    if not expected:
        raise ValueError("source selection empty")
    if "{key}" not in args.row or "(?P<value>" not in args.row:
        raise ValueError("--row needs {key} and a named (?P<value>...) capture")
    if args.first_page < 1 or (args.last_page is not None and args.last_page < args.first_page):
        raise ValueError("invalid PDF page range")
    command = ["pdftotext", "-layout", "-enc", "UTF-8", "-f", str(args.first_page)]
    if args.last_page:
        command.extend(["-l", str(args.last_page)])
    result = subprocess.run([*command, str(args.pdf), "-"], check=True, capture_output=True, timeout=45)
    pages = result.stdout.decode("utf-8").split("\f")
    checks = []
    for key, (source_line, source_value) in expected.items():
        pattern = re.compile(args.row.replace("{key}", re.escape(key)))
        hits = []
        for page_number, page in enumerate(pages, args.first_page):
            if args.header and args.header not in " ".join(page.split()):
                continue
            for line_number, line in enumerate(page.splitlines(), 1):
                for hit in pattern.finditer(line):
                    hits.append({"page": page_number, "line": line_number, "text": line.strip(),
                                 "value": hit.group("value")})
        state = "unverified"
        if len(hits) == 1:
            state = "match" if number(hits[0]["value"]) == source_value else "mismatch"
        checks.append({"key": key, "source_line": source_line, "expected": str(source_value),
                       "state": state, "rendered_matches": hits})
    return {"source": args.source.name, "pdf": args.pdf.name, "key": args.key,
            "column": args.value, "filters": filters, "required_rows": len(expected), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--key", required=True)
    parser.add_argument("--value", required=True)
    parser.add_argument("--row", required=True, help="line pattern with {key} and (?P<value>...)")
    parser.add_argument("--where", action="append", default=[])
    parser.add_argument("--first-page", type=int, default=1)
    parser.add_argument("--last-page", type=int)
    parser.add_argument("--header", help="expected caption, unit or header on the PDF page, whitespace collapsed")
    parser.add_argument("--delimiter")
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = check(args)
        failures = sum(row["state"] != "match" for row in report["checks"])
        code = int(bool(failures))
        print(f"{report['required_rows'] - failures}/{report['required_rows']} rows match")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, re.error,
            InvalidOperation, csv.Error, subprocess.SubprocessError) as error:
        report, code = {"error": str(error), "checks": []}, 2
        print(str(error), file=sys.stderr)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
