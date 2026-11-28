"""Compare individual source facts with independently located manuscript values."""

import argparse
import csv
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "output", "map", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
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


if __name__ == "__main__":
    sys.exit(main())
