"""Run: python -B qc.py run|verify SOURCE PLAN NEW_DIRECTORY. Standard library only."""

import csv
import hashlib
import io
import json
import platform
import sys
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path

from engine import clean, coefficient, require, token

VERSION = "4.0"
LINEAGE = [
    "record",
    "line_end",
    "source_id",
    "key",
    "group",
    "decision",
    "survivor",
    "output_record",
    "reasons",
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(x, indent=None):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, indent=indent)


def load(data):
    def unique(pairs):
        d = dict(pairs)
        require(len(d) == len(pairs), "Duplicate JSON key")
        return d

    def invalid(v):
        raise ValueError("Non-finite JSON: " + v)

    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)


def read_table(data, encoding="utf-8-sig", delimiter=",", allow_empty=False):
    require(len(delimiter) == 1, "delimiter must be a single character")
    s = data.decode(encoding, errors="strict")
    require("\x00" not in s, "NUL detected; check encoding")
    reader = csv.reader(io.StringIO(s, newline=""), delimiter=delimiter, strict=True)
    header = next(reader, [])
    require(
        header and all(x.strip() for x in header) and len(set(header)) == len(header),
        "Blank, missing or duplicated header; map explicitly before cleaning",
    )
    rows = []
    for row in reader:
        require(len(row) == len(header), f"Ragged or blank record ending at line {reader.line_num}")
        rows.append((reader.line_num, dict(zip(header, row, strict=True))))
    require(rows or allow_empty, "Header without data")
    return header, rows


def metric_table(path, columns, delimiter=",", encoding="utf-8-sig"):
    """Read one *documented* conversion per metric and input unit; never infer scale."""
    path = Path(path)
    headers, records = read_table(path.read_bytes(), encoding, delimiter)
    core = {"metric", "unit", "canonical", "factor"}
    optional = {"offset", "min", "max", "lt", "gt", "warn_min", "warn_max"}
    require(
        core <= set(columns) <= core | optional,
        "Map metric, unit, canonical, factor; check optional names",
    )
    require(set(columns.values()) <= set(headers), "Missing column in rule table")
    metrics, seen = {}, {}
    for line, row in records:
        v = {name: row[col].strip() for name, col in columns.items()}
        name, unit = v["metric"], v["unit"]
        ref = f"{path.name}:L{line}"
        require(name, f"Missing metric at {ref}")
        key = (name, token(unit))
        require(key not in seen, f"Ambiguous metric/unit at {ref} and {seen.get(key)}")
        seen[key] = ref
        spec = {"canonical": v["canonical"]}
        for field in ("min", "max", "lt", "gt", "warn_min", "warn_max"):
            if v.get(field):
                coefficient(v[field])
                spec[field] = v[field]
        rule = metrics.setdefault(name, dict(spec, units={}, basis=[], unit_basis={}))
        require(
            {k: x for k, x in rule.items() if k not in ("basis", "units", "unit_basis")} == spec,
            f"Conflicting metric definition at {ref}",
        )
        pair = [v["factor"], v.get("offset", "0")]
        require(all(pair) and coefficient(pair[0]) != 0, f"Invalid conversion at {ref}")
        coefficient(pair[1])
        rule["units"][unit] = pair
        rule["basis"].append(ref)
        rule["unit_basis"][token(unit)] = ref
    return metrics


def encode_csv(h, rows):
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, fieldnames=h, lineterminator="\r\n")
    w.writeheader()
    for row in rows:
        w.writerow({k: (dump(v) if isinstance(v, (list, tuple)) else v) for k, v in row.items()})
    return out.getvalue().encode("utf8")


def rate(n, total):
    return n / total if total else None


def profile(h, source, actual, events, lineage, groups):
    # All final counts are calculated from re-read clean.csv.
    n, m = len(source), len(actual)
    counts = Counter(r["decision"] for r in lineage)
    require([r["record"] for r in lineage] == list(range(1, n + 1)), "Input coverage failed")
    links = {r["record"]: r["output_record"] for r in lineage if r["decision"] == "keep"}
    require(list(links.values()) == list(range(1, m + 1)), "Output lineage failed")
    require(sum(counts.values()) == n and counts["keep"] == m, "Row accounting failed")
    per_field, by_metric, edits = defaultdict(list), defaultdict(list), defaultdict(dict)
    for e in events:
        i, k = e["record"], e["field"]
        require(e["raw"] == source[i - 1][1][k], f"Source drift at {i}:{k}")
        per_field[k].append(e)
        edits[i][k] = e["canonical"]
        if e["kind"] == "value":
            by_metric[e["metric"], k, e["role"]].append(e)
    for record, idx in links.items():
        restored = dict(source[record - 1][1], **edits[record])
        require(restored == actual[idx - 1], f"Cannot reconstruct output row {idx} from events")
    fields = {}
    for k in h:
        cells = per_field[k]
        before = sum(not row[k].strip() for _, row in source)
        blank = sum(not row[k].strip() for row in actual)
        changed = {
            i for i, changes in edits.items() if k in changes and source[i - 1][1][k] != changes[k]
        }
        missing = {e["record"] for e in cells if e["state"] == "missing"}
        fields[k] = {
            "source_rows": n,
            "raw_blanks": before,
            "source_missing": len(missing) if by_value(cells) else before,
            "source_missing_rate": rate(len(missing) if by_value(cells) else before, n),
            "missing_types": dict(
                Counter(t[8:] for e in cells for t in e["reasons"] if t.startswith("missing:"))
            ),
            "problem_rows": len({e["record"] for e in cells if e["reasons"]}),
            "state_counts": dict(Counter(e["state"] for e in cells)),
            "unit_remaps": sum(bool(e.get("unit_changed")) for e in cells),
            "changed_candidates": len(changed),
            "changed_retained": len(changed & set(links)),
            "final_rows": m,
            "final_nonblank": m - blank,
            "final_blanks": blank,
            "final_blank_rate": rate(blank, m),
        }
    metrics = []
    for (metric, col, role), items in sorted(by_metric.items()):
        final = [actual[links[e["record"]] - 1][col] for e in items if e["record"] in links]
        metrics.append(
            {
                "metric": metric,
                "field": col,
                "role": role,
                "source_cells": len(items),
                "states": dict(Counter(e["state"] for e in items)),
                "target_units": sorted({e["unit_out"] for e in items if e["unit_out"]}),
                "remapped_numeric_cells": sum(
                    e["unit_changed"] and bool(e["formula"]) for e in items
                ),
                "final_cells": len(final),
                "final_numeric": sum(v != "" for v in final),
                "final_zero": sum(v != "" and D(v) == 0 for v in final),
                "final_blank_rate": rate(final.count(""), len(final)),
            }
        )
    return {
        "input_rows": n,
        "output_rows": m,
        "dispositions": dict(counts),
        "repeated_key_groups": len(groups),
        "group_types": dict(Counter(g["kind"] for g in groups)),
        "duplicate_excess": sum(len(cl) - 1 for g in groups for cl in g["equal_clusters"]),
        "issue_rows": len({e["record"] for e in events if e["reasons"]}),
        "issue_counts": dict(Counter(t for e in events for t in e["reasons"])),
        "fields": fields,
        "measurements": metrics,
    }


def by_value(cells):
    return any(e["kind"] == "value" for e in cells)


def report(q):
    def esc(x):
        return str(x).replace("|", r"\|").replace("\n", " ").replace("\r", " ")

    lines = [
        "# 汇总表质量报告",
        "",
        f"原记录 {q['input_rows']} 行，清洗表 {q['output_rows']} 行。各去向相互排斥。",
        f"有字段问题的源记录共 {q['issue_rows']} 行。同一行可有多个问题。",
        (
            f"重复键 {q['repeated_key_groups']} 组，组内等价冗余 {q['duplicate_excess']} 行。"
            "冗余按组内等价簇计数，实际合并行数以 duplicate 为准。"
        ),
        "",
        "|字段|原始空白|输入缺失|问题行|改变且交付|成品空白 / 成品行|成品空白率|",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k, f in q["fields"].items():
        pct = f"{f['final_blank_rate']:.2%}" if f["final_rows"] else "无分母"
        lines.append(
            f"|{esc(k)}|{f['raw_blanks']}|{f['source_missing']}|{f['problem_rows']}|"
            f"{f['changed_retained']}|{f['final_blanks']} / {f['final_rows']}|{pct}|"
        )
    lines.extend(
        [
            "",
            "输入缺失按数值字段字典统计，其他列统计原始空白。成品空白包括按规则置空的无效值。",
            "逐格原因见 events.jsonl。来源行、处理去向和保留依据见 lineage.csv、groups.json。",
            "指标分层、缺失类型及真零计数见 quality.json，换算和阈值依据见 plan.json。",
            "汇总行不能当作独立个体。未填补缺失，未据此作总体推断。",
            "",
        ]
    )
    return "\n".join(lines)


def build(data, config):
    p = load(config)
    h, records = read_table(data, p.get("encoding", "utf-8-sig"), p.get("delimiter", ","))
    rows, events, lineage, groups = clean(h, records, p)
    cleaned = encode_csv(h, rows)
    columns, actual = read_table(cleaned, allow_empty=True)
    require(columns == h, "Header changed")
    q = profile(h, records, [r for line, r in actual], events, lineage, groups)
    reviews = [records[r["record"] - 1][1] for r in lineage if r["decision"] == "review"]
    issues = []
    for e in events:
        if e["reasons"] or e["raw"] != e["canonical"] or e.get("unit_changed"):
            link = lineage[e["record"] - 1]
            issues.append(
                {
                    **{
                        k: link[k]
                        for k in ("record", "line_end", "source_id", "decision", "output_record")
                    },
                    **{
                        k: e[k]
                        for k in (
                            "field",
                            "kind",
                            "raw",
                            "canonical",
                            "state",
                            "reasons",
                            "formula",
                            "rule",
                        )
                    },
                }
            )
    cols = [
        "record",
        "line_end",
        "source_id",
        "decision",
        "output_record",
        "field",
        "kind",
        "raw",
        "canonical",
        "state",
        "reasons",
        "formula",
        "rule",
    ]
    files = {
        "clean.csv": cleaned,
        "review.csv": encode_csv(h, reviews),
        "lineage.csv": encode_csv(LINEAGE, lineage),
        "changes.csv": encode_csv(cols, issues),
        "events.jsonl": "".join(dump(e) + "\n" for e in events).encode("utf8"),
        "groups.json": (dump(groups, 2) + "\n").encode("utf8"),
        "report.md": report(q).encode("utf8"),
        "source.raw": data,
        "plan.json": config,
    }
    from ledger import augment

    augment(p, records, [r for _, r in actual], events, lineage, groups, q, files)
    files["quality.json"] = (dump(q, 2) + "\n").encode("utf8")
    for name in ("engine.py", "qc.py", "ledger.py"):
        files[name] = Path(__file__).with_name(name).read_bytes()
    return files, q


def verify(out, files):
    manifest = load((out / "run.json").read_bytes())
    require(manifest["version"] == VERSION, "Engine version mismatch")
    require(
        manifest.get("randomness", "missing") is None
        and manifest.get("dependencies") == "stdlib"
        and manifest.get("replay") == "python -B qc.py verify source.raw plan.json .",
        "Bad replay metadata",
    )
    require(set(manifest["sha256"]) == set(files), "Incomplete manifest")
    for name, expected in files.items():
        got = (out / name).read_bytes()
        require(
            got == expected and digest(got) == manifest["sha256"][name], "Replay mismatch: " + name
        )
    # A separate physical recount catches claims disconnected from the deliverable.
    h, rows = read_table((out / "clean.csv").read_bytes(), allow_empty=True)
    q = load((out / "quality.json").read_bytes())
    require(len(rows) == q["output_rows"], "Wrong final row count")
    for k in h:
        require(
            sum(not r[k].strip() for _, r in rows) == q["fields"][k]["final_blanks"],
            "Wrong final blank count: " + k,
        )


def run(op, src, plan, out):
    require(op in ("run", "verify"), "Use run or verify")
    if op == "run":
        require(not out.exists(), "Destination exists. Use a new directory or verify the old one.")
    files, q = build(src.read_bytes(), plan.read_bytes())
    if op == "run":
        meta = {
            "version": VERSION,
            "python": platform.python_version(),
            "dependencies": "stdlib",
            "source": src.name,
            "plan": plan.name,
            "randomness": None,
            "replay": "python -B qc.py verify source.raw plan.json .",
            "sha256": {k: digest(v) for k, v in files.items()},
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            stage = Path(tmp) / "ready"
            stage.mkdir()
            for name, b in files.items():
                (stage / name).write_bytes(b)
            (stage / "run.json").write_bytes((dump(meta, 2) + "\n").encode("utf8"))
            verify(stage, files)
            stage.rename(out)
    verify(out, files)
    print(
        dump(
            {
                "replay": "ok",
                "input_rows": q["input_rows"],
                "output_rows": q["output_rows"],
                "dispositions": q["dispositions"],
                "groups": q["group_types"],
                "issue_rows": q["issue_rows"],
            }
        )
    )
    return q


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("python -B qc.py run|verify SOURCE PLAN DIRECTORY")
    try:
        run(sys.argv[1], *map(Path, sys.argv[2:]))
    except Exception as exc:
        raise SystemExit(f"{type(exc).__name__}: {exc}") from exc
