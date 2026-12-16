"""Check semantic projections against a replayed table, even after a split, rename or sort."""

import json
from collections import Counter
from decimal import Decimal as D
from decimal import InvalidOperation
from pathlib import Path

from contract import artifact, at
from engine import require
from qc import read_table


def scalar(x):
    if x is None:
        return ""
    if type(x) in (str, int, D):
        return str(x)
    if type(x) == float and D(str(x)).is_finite():
        return str(x)
    raise ValueError(f"Expected scalar value, got {x!r}")


def decimal(x):
    s = scalar(x)
    if s == "":
        return None
    try:
        v = D(s)
    except InvalidOperation:
        raise ValueError("Bad decimal " + s) from None
    require(v.is_finite(), "Nonfinite decimal")
    return v


def rows(path, delimiter=","):
    h, rr = read_table(Path(path).read_bytes(), delimiter=delimiter, allow_empty=True)
    return h, [r for _, r in rr]


def same(expected, actual, columns, key=(), numeric=(), context="table", ordered=False):
    """columns is target -> source. Empty key means compare line by line. No lossy tolerance."""
    require(
        columns and set(key) <= set(columns) and set(numeric) <= set(columns), "Bad column mapping"
    )
    require(not set(key) & set(numeric), "Keep identifiers as strings")
    require(
        len(expected) == len(actual), f"{context}: expected {len(expected)} rows, got {len(actual)}"
    )

    def index(rr, src):
        result = {}
        for i, r in enumerate(rr, 1):
            ident = tuple(r[columns[k] if src else k] for k in key) if key else (i,)
            require(
                all(type(x) in (str, int) and str(x).strip() for x in ident),
                f"{context}: empty key {ident}",
            )
            require(ident not in result, f"{context}: repeated key {ident}")
            result[ident] = r
        return result

    a, b = index(expected, True), index(actual, False)
    require(a.keys() == b.keys(), f"{context}: key mismatch {list(a.keys() ^ b.keys())[:4]}")
    if ordered:
        require(list(a) == list(b), f"{context}: wrong output order")
    for ident, ref in a.items():
        for col, orig in columns.items():
            x, y = ref[orig], b[ident][col]
            ok = decimal(x) == decimal(y) if col in numeric else (type(x) == type(y) and x == y)
            require(ok, f"{context}: {ident} {col} expected {x!r}, got {y!r}")
    return len(a)


def check_view(stage, out, view):
    src = view.get("source", "clean.csv")
    require(
        src in {"clean.csv", "review.csv", "ledger.csv", "flags.csv", "lineage.csv", "changes.csv"},
        "Bad evidence table",
    )
    h, expected = rows(artifact(stage, src))
    filters = view.get("where", {})
    require(set(filters) <= set(h), "Bad filter")
    expected = [
        r
        for r in expected
        if all(r[k] in (v if isinstance(v, list) else [v]) for k, v in filters.items())
    ]
    require("file" in view or "array" in view, "Missing destination")
    path = artifact(out, view.get("file", "result.json"))
    if "array" in view:
        from contract import load

        load(path)
        actual = at(json.loads(path.read_bytes(), parse_float=D), view["array"])
        require(
            type(actual) == list and all(type(r) == dict for r in actual),
            "Expected an array of records",
        )
        headers = list(actual[0]) if actual else []
    else:
        headers, actual = rows(path, view.get("delimiter", ","))
    columns = view.get("columns", {k: k for k in h})
    if "headers" in view:
        require(headers == view["headers"], f"{path.name}: wrong headers or order {headers!r}")
    require(
        set(columns.values()) <= set(h)
        and (not actual and "array" in view or set(columns) <= set(headers)),
        f"{path.name}: missing mapped fields",
    )
    return same(
        expected,
        actual,
        columns,
        view.get("key", []),
        view.get("numeric", []),
        path.name,
        view.get("ordered", False),
    )


def recount(out, item, result):
    """Independently recompute reported facts from the final exported table, without an engine."""
    from contract import load

    dest = result if "report" not in item else load(artifact(out, item["report"]))
    header, rr = rows(artifact(out, item["file"]), item.get("delimiter", ","))
    if "headers" in item:
        require(header == item["headers"], "Unexpected headers: " + item["file"])
    key = item.get("unique", [])
    if key:
        require(set(key) <= set(header), "Key field absent")
        ids = [tuple(r[k] for k in key) for r in rr]
        require(
            len(ids) == len(set(ids)) and all(v.strip() for k in ids for v in k),
            "Nonunique or blank key",
        )
    filters = item.get("where", {})
    require(set(filters) <= set(header), "Invalid recount filter")
    rr = [
        r
        for r in rr
        if all(r[k] in (v if isinstance(v, list) else [v]) for k, v in filters.items())
    ]
    for path, op in item.get("facts", {}).items():
        name, *rest = op if isinstance(op, list) else [op]
        require(
            name in ("rows", "blank", "numeric", "zero", "count", "distinct", "counts"),
            "Bad recount operation",
        )
        require(len(rest) == {"rows": 0, "count": 2}.get(name, 1), "Wrong argument count")
        if name == "rows":
            n = len(rr)
        else:
            col = rest[0]
            require(col in header, "Absent column " + col)
            vals = [r[col] for r in rr]
            if name == "blank":
                n = sum(not v.strip() for v in vals)
            elif name == "count":
                n = vals.count(rest[1])
            elif name == "distinct":
                n = len(set(vals))
            elif name == "counts":
                n = dict(Counter(vals))
            else:
                parsed = [decimal(v) for v in vals if v.strip()]
                n = len(parsed) if name == "numeric" else parsed.count(D(0))
        got = at(dest, path)
        require(type(got) == type(n) and got == n, f"{path}: expected {n}, reported {got!r}")
    return len(rr)
