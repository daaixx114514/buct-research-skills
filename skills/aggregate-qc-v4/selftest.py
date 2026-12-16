"""Local, synthetic regression tests. Does not use any external service or hidden case."""

import contextlib
import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D
from decimal import InvalidOperation
from pathlib import Path

from contract import check
from engine import number
from qc import build, dump, encode_csv, load, metric_table, read_table, run

F = Path(__file__).resolve().parent / "fixture"


def trial(name, **overrides):
    p = load((F / (name + ".json")).read_bytes())
    p.update(overrides)
    files, q = build((F / (name + ".csv")).read_bytes(), dump(p).encode())
    return files, q, [r for _, r in read_table(files["clean.csv"], allow_empty=True)[1]]


def synthetic(rows, **overrides):
    p = {
        "key": ["id"],
        "groups": [{"fixed_metric": "x", "unit": "u", "values": {"v": "point"}}],
        "metrics": {"x": {"canonical": "g", "units": {"mg": ["0.001", "0"]}, "min": "0"}},
    }
    p.update(overrides)
    files, q = build(encode_csv(list(rows[0]), rows), dump(p).encode())
    return q, [r for _, r in read_table(files["clean.csv"], allow_empty=True)[1]]


PAIRED = [
    ("01", "mean", "298.15", "K"),
    ("01", "sd", "2", "K"),
    ("02", "mean", "3", "mg/L"),
    ("03", "mean", "0.0012", "mg/L"),
    ("04", "mean", "0", "mg/L"),
    ("05", "mean", "", "mg/L"),
    ("06", "mean", "2", "mg/L"),
]


def compare_v2(folder):
    """Optional comparison with the previous public release on the same synthetic table."""
    cfg = load((F / "paired.json").read_bytes())
    old = {
        "key": cfg["key"],
        "metric": "metric",
        "unit": "unit",
        "value": "value",
        "metrics": cfg["metrics"],
        "missing": list(cfg["missing"]),
        "missing_action": "retain",
        "collapse_identical": True,
    }
    with tempfile.TemporaryDirectory() as folder_out:
        work = Path(folder_out)
        (work / "plan.json").write_text(dump(old), encoding="utf8")
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(folder) / "pipeline.py"),
                "run",
                str(F / "paired.csv"),
                str(work / "plan.json"),
                str(work / "out"),
            ],
            check=True,
        )
        rows2 = [r for _, r in read_table((work / "out" / "clean.csv").read_bytes())[1]]

    def compare(rows):
        observed = [(r["id"], r["stat"], r["value"], r["unit"]) for r in rows]
        return {
            "returned": len(rows),
            "matched": sum(observed.count(x) == 1 for x in PAIRED),
            "expected": len(PAIRED),
            "missing_or_wrong": [x[:2] for x in PAIRED if observed.count(x) != 1],
        }

    print("v2", compare(rows2))
    print("current", compare(trial("paired")[2]))


class Aggregate(unittest.TestCase):
    def test_paired_oracle(self):
        _, q, rows = trial("paired")
        target = PAIRED
        self.assertEqual([(r["id"], r["stat"], r["value"], r["unit"]) for r in rows], target)
        self.assertEqual(q["dispositions"], {"keep": 7, "duplicate": 1})

    def test_groups_and_empty_counts(self):
        f, q, rows = trial("table")
        self.assertEqual(q["dispositions"], {"keep": 10, "duplicate": 1, "review": 4})
        self.assertEqual(q["group_types"], {"equivalent": 1, "conflict": 1})
        self.assertEqual(
            [r["src"] for _, r in read_table(f["review.csv"])[1]], ["A06", "A07", "A08", "A14"]
        )
        self.assertEqual(
            (q["fields"]["mean"]["source_missing"], q["fields"]["mean"]["final_blanks"]), (2, 5)
        )
        self.assertEqual(q["fields"]["mean"]["final_blank_rate"], 0.5)
        d = {r["src"]: r for r in rows}
        self.assertEqual(
            [d["A10"][k] for k in ("mean", "sd", "low", "high", "n")],
            ["298.15", "2", "296.15", "300.15", "11"],
        )
        self.assertEqual(d["A11"]["mean"], "0.0012")
        self.assertEqual(d["A13"]["mean"], "1250.0")
        self.assertEqual(d["A15"]["n"], "")
        events = [json.loads(line) for line in f["events.jsonl"].splitlines()]
        issues = next(e["reasons"] for e in events if e["record"] == 9 and e["field"] == "mean")
        self.assertEqual(set(issues), {"missing:not_detected", "unknown_unit"})

    def test_strict_decimals(self):
        self.assertEqual(number("−１，２３４．００", {"thousands": ","}), D("-1234.00"))
        self.assertEqual(number("1.234,8", {"decimal": ",", "thousands": "."}), D("1234.8"))
        self.assertEqual(number("0.5 × 10⁺²", {}), D(50))
        self.assertEqual(number("1.23×10^−2", {}), D("0.0123"))
        for s in ("12,34", "0.1*", "12²", "--3", "NaN", "1±2", "3.4.5", "Inf", "2−3", "1e99999"):
            with self.subTest(token=s), self.assertRaises(InvalidOperation):
                number(s, {"thousands": ","})

    def test_unavailable_denominator(self):
        q, rows = synthetic([{"id": "0", "v": "5", "u": "?"}])
        self.assertEqual(rows, [])
        self.assertIsNone(q["fields"]["v"]["final_blank_rate"])
        q, rows = synthetic([{"id": "0", "v": "NR", "u": "g"}], missing={"NR": "not_reported"})
        self.assertEqual(q["fields"]["v"]["final_blank_rate"], 1)

    def test_wide(self):
        groups = [
            {"fixed_metric": "x", "fixed_unit": "mg", "values": {"mass": "point"}},
            {"fixed_metric": "pct", "fixed_unit": "%", "values": {"yield_pct": "point"}},
        ]
        metrics = {
            "x": {"canonical": "g", "units": {"mg": ["0.001", "0"]}},
            "pct": {
                "canonical": "1",
                "units": {"%": ["0.01", "0"]},
                "suffix": "%",
                "min": 0,
                "max": 1,
            },
        }
        q, rows = synthetic(
            [{"id": "007", "mass": "0007.010", "yield_pct": "51.20%"}],
            groups=groups,
            metrics=metrics,
        )
        self.assertEqual(rows, [{"id": "007", "mass": "0.007010", "yield_pct": "0.5120"}])
        self.assertEqual(len(q["measurements"]), 2)

    def test_identity_and_priority(self):
        a, b = (
            {"id": "A", "v": "0", "u": "g", "grade": "draft"},
            {"id": "A", "v": "7", "u": "g", "grade": "checked"},
        )
        args = {
            "ignore": ["grade"],
            "conflicts": "priority",
            "priority": ["grade", ["checked", "draft"]],
        }
        q, rows = synthetic([a, b], **args)
        self.assertEqual((rows, q["dispositions"]), ([b], {"keep": 1, "superseded": 1}))
        for group in [[a, dict(b, grade="draft")], [a, dict(b, grade="unrated")]]:
            self.assertEqual(synthetic(group, **args)[1], [])
        q, rows = synthetic([a, a, b], duplicates="collapse")
        self.assertEqual((q["duplicate_excess"], q["dispositions"]), (1, {"review": 3}))
        q, rows = synthetic([a, a], duplicates="collapse")
        self.assertEqual(q["group_types"], {"exact": 1})

    def test_do_not_equate_failures(self):
        for a, b in [("ND", "NR"), ("0", "ND"), ("ND", "-999"), ("bad", "bad2")]:
            q, _ = synthetic(
                [{"id": "A", "v": x, "u": "g"} for x in [a, b]],
                missing={"ND": "nd", "NR": "nr"},
                invalid_action="null",
                duplicates="collapse",
            )
            self.assertEqual(q["group_types"], {"conflict": 1})

    def test_bad_table_or_rules(self):
        for s in [
            b"",
            b"x,x\n1,2",
            b"x,y\n1",
            b"x\n",
            b'x,y\n"1,2',
            b"x\n\xff",
            b"x\n\x00",
            b"x\n\n",
        ]:
            with self.subTest(s=s), self.assertRaises((ValueError, csv.Error)):
                read_table(s)
        for patch in [
            {"key": ["missing"]},
            {"duplicate": "collapse"},
            {"ignore": ["v"]},
            {"missing": {"0": "NR"}, "invalid": {"0": "bad"}},
            {"range_action": "delete"},
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                synthetic([{"id": "A", "v": "0", "u": "g"}], **patch)

    def test_dialects_and_record_coordinates(self):
        p = load((F / "paired.json").read_bytes())
        for enc, sep in [("utf-8-sig", ","), ("utf-16", "\t"), ("gb18030", ";")]:
            src = io.StringIO(newline="")
            csv.writer(src, delimiter=sep).writerows(
                [
                    ["id", "metric", "stat", "value", "unit", "footnote"],
                    ["001", "M", "mean", "3", "µg/mL", "Table 1\nquoted, cell"],
                ]
            )
            files, _q = build(
                src.getvalue().encode(enc), dump(dict(p, encoding=enc, delimiter=sep)).encode()
            )
            link = read_table(files["lineage.csv"])[1][0][1]
            row = read_table(files["clean.csv"])[1][0][1]
            self.assertEqual((link["line_end"], row["id"], row["unit"]), ("3", "001", "mg/L"))
            self.assertEqual(row["footnote"], "Table 1\nquoted, cell")

    def test_external_dictionary(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "units.csv"
            head = "what,raw,standard,a,b,upper\n"
            base = head + "T,C,K,1,273.15,350\nT,K,K,1,0,350\n"
            p.write_text(base, encoding="utf8")
            cols = {
                "metric": "what",
                "unit": "raw",
                "canonical": "standard",
                "factor": "a",
                "offset": "b",
                "max": "upper",
            }
            rules = metric_table(p, cols)
            self.assertEqual(rules["T"]["units"]["C"], ["1", "273.15"])
            self.assertEqual(rules["T"]["basis"], ["units.csv:L2", "units.csv:L3"])
            for bad in ["T,C,K,1,0,350", "T,F,K,1,0,280", "T,other,K,0,0,350"]:
                p.write_text(base + bad + "\n", encoding="utf8")
                with self.assertRaises(ValueError):
                    metric_table(p, cols)

    def test_contract_types(self):
        contract = {"case_id": "string", "stats": {"rows": "integer", "rates": ["number"]}}
        case, spec = (
            {"case_id": "demo", "output_contract": contract},
            {"keys": ["case_id"], "files": []},
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n in ("2", True, 2.5, None, 2):
                (root / "result.json").write_text(
                    dump({"case_id": "demo", "stats": {"rows": n, "rates": [0, 0.5]}}),
                    encoding="utf8",
                )
                if type(n) == int:
                    self.assertEqual(check(case, root, spec)["review"], "Typed field tree")
                else:
                    with self.subTest(n=n), self.assertRaises(ValueError):
                        check(case, root, spec)

    def test_drift_and_result(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temp)
            stage, source, plan = root / "stage", F / "table.csv", F / "table.json"
            run("run", source, plan, stage)
            run("verify", stage / "source.raw", stage / "plan.json", stage)
            with self.assertRaises(ValueError):
                run("run", source, plan, stage)
            for file in (
                "clean.csv",
                "quality.json",
                "lineage.csv",
                "events.jsonl",
                "source.raw",
                "plan.json",
                "groups.json",
            ):
                path = stage / file
                old = path.read_bytes()
                path.write_bytes(old + b" ")
                with self.subTest(file=file), self.assertRaises(ValueError):
                    run("verify", source, plan, stage)
                path.write_bytes(old)
            case = {"case_id": "example"}
            spec = {
                "keys": ["case_id", "n"],
                "files": ["final.csv"],
                "compare": [
                    {"stage": str(stage), "file": "final.csv", "facts": {"n": "output_rows"}}
                ],
            }
            final = root / "final.csv"
            final.write_bytes((stage / "clean.csv").read_bytes())
            result = root / "result.json"
            result.write_text(dump(dict(case, n=10)), encoding="utf8")
            check(case, root, spec)
            result.write_text(dump(dict(case, n=11)), encoding="utf8")
            with self.assertRaises(ValueError):
                check(case, root, spec)
            result.write_text(dump(dict(case, n=10)), encoding="utf8")
            final.write_bytes(final.read_bytes().replace(b"298.15", b"298.16"))
            with self.assertRaises(ValueError):
                check(case, root, spec)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--compare-v2":
        compare_v2(sys.argv[2])
    else:
        unittest.main(verbosity=2)
