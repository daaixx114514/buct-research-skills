"""Synthetic decision and artifact checks. No platform data or benchmark answers."""

import contextlib
import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

from contract import check
from qc import build, load, metric_table, read_table, run
from selftest import F, synthetic

# Hand-calculated synthetic order: signed decimal separators are mixed, no grouping.
# Readings are grams, invalid numeric -999 is recognized before scaling, >8 warns.
# Keep the proof copy of equivalent data. Always print the target unit for nulls.
DATA = """src,id,grade,v,u
a,01,draft,1000,mg
b,01,proof,1.00,g
c,02,proof,"2,35",g
d,03,proof,−999.0,mg
e,04,proof,9,g
f,05,proof,0,g
g,06,proof,NR,g
h,07,proof,1,?
i,08,proof,11000,mg
j,09,proof,1.2×10³,mg
k,10,proof,8,g
"""
EXPECTED = [
    ("b", "01", "1", "g", "ok"),
    ("c", "02", "2.35", "g", "ok"),
    ("d", "03", "", "g", "invalid"),
    ("e", "04", "9", "g", "flag"),
    ("f", "05", "0", "g", "ok"),
    ("g", "06", "", "g", "missing"),
    ("h", "07", "", "g", "invalid"),
    ("i", "08", "", "g", "out_of_range"),
    ("j", "09", "1.2", "g", "ok"),
    ("k", "10", "8", "g", "ok"),
]


def plan(modern=True):
    p = {
        "key": ["id"],
        "source_id": "src",
        "ignore": ["src", "grade"],
        "basis": "Synthetic work order in rehearse.py, DATA and EXPECTED",
        "groups": [{"fixed_metric": "mass", "unit": "u", "values": {"v": "point"}}],
        "metrics": {
            "mass": {
                "canonical": "g",
                "units": {"mg": ["0.001", 0], "g": [1, 0]},
                "min": 0,
                "max": 10,
            }
        },
        "missing": {"NR": "not_reported"},
        "invalid": {"-999": "sentinel"},
        "duplicates": "collapse",
        "conflicts": "priority",
        "priority": ["grade", ["proof", "draft"]],
        "invalid_action": "null",
        "range_action": "null",
    }
    if modern:
        p.update(
            duplicate_priority=p["priority"],
            decimal="either",
            numeric_markers=True,
            unknown_unit_label="target",
            warn_max=8,
        )
    return p


def evaluate(folder, modern=True):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        source = d / "input.csv"
        source.write_bytes(DATA.encode())
        cfg = d / "plan.json"
        cfg.write_text(json.dumps(plan(modern)), encoding="utf8")
        dest = d / "result"
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(folder) / "qc.py"),
                "run",
                str(source),
                str(cfg),
                str(dest),
            ],
            check=True,
            capture_output=True,
        )
        rr = read_table((dest / "clean.csv").read_bytes())[1]
        states = {
            e["record"]: e["state"]
            for e in map(json.loads, (dest / "events.jsonl").read_bytes().splitlines())
            if e["kind"] == "value"
        }
        links = read_table((dest / "lineage.csv").read_bytes())[1]
        lookup = {r["source_id"]: states[int(r["record"])] for _, r in links}

        def shape(src, i, v, u, state):
            return src, i, D(v) if v else None, u, state

        found = [shape(r["src"], r["id"], r["v"], r["u"], lookup[r["src"]]) for _, r in rr]
        expected = [shape(*x) for x in EXPECTED]
        wrong = [x[1] for x in expected if found.count(x) != 1]
        return dict(
            matched=len(expected) - len(wrong),
            expected=len(expected),
            returned=len(found),
            wrong_ids=wrong,
        )


def write_table(path, rows, header):
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def faults():
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        root = Path(tmp)
        stage = root / "stage"
        run("run", F / "table.csv", F / "table.json", stage)
        rr = read_table((stage / "clean.csv").read_bytes())[1]
        kept = [dict(ID=r["src"], v=r["mean"], u=r["unit"]) for _, r in reversed(rr)]
        review = [dict(ID=r["src"]) for _, r in read_table((stage / "review.csv").read_bytes())[1]]
        case = {
            "case_id": "synthetic-check",
            "output_contract": {
                "case_id": "string",
                "count": "integer",
                "empty": "integer",
                "zeros": "integer",
                "rows": [{"ID": "string", "v": "string", "u": "string"}],
            },
        }
        spec = {
            "keys": ["case_id", "count", "empty", "zeros", "rows"],
            "files": ["final.tsv", "held.tsv"],
            "compare": [
                {
                    "stage": str(stage),
                    "facts": {"count": "output_rows"},
                    "views": [
                        {
                            "file": "final.tsv",
                            "key": ["ID"],
                            "columns": {"ID": "src", "v": "mean", "u": "unit"},
                            "delimiter": "\t",
                            "headers": ["ID", "v", "u"],
                            "numeric": ["v"],
                        },
                        {
                            "file": "held.tsv",
                            "source": "lineage.csv",
                            "where": {"decision": "review"},
                            "key": ["ID"],
                            "columns": {"ID": "source_id"},
                            "delimiter": "\t",
                        },
                        {
                            "array": "rows",
                            "key": ["ID"],
                            "columns": {"ID": "src", "v": "mean", "u": "unit"},
                            "numeric": ["v"],
                        },
                    ],
                }
            ],
            "recount": [
                {
                    "file": "final.tsv",
                    "delimiter": "\t",
                    "unique": ["ID"],
                    "facts": {"empty": ["blank", "v"], "zeros": ["zero", "v"], "count": "rows"},
                }
            ],
        }

        def attempt(change):
            tab = [x.copy() for x in kept]
            held = [x.copy() for x in review]
            doc = {
                "case_id": case["case_id"],
                "count": 10,
                "empty": 5,
                "zeros": 1,
                "rows": [x.copy() for x in kept],
            }
            header = ["ID", "v", "u"]
            if change == "value":
                tab[0]["v"] = "998.21"
            elif change == "unit":
                tab[-1]["u"] = "mg"
            elif change == "merge":
                tab[1]["ID"] = tab[0]["ID"]
            elif change == "loss":
                tab.pop()
            elif change == "header":
                header.reverse()
            elif change == "review":
                held[-1]["ID"] = "bogus"
            elif change == "count":
                doc["count"] = 9
            elif change == "blank":
                doc["empty"] = 4
            elif change == "zeros":
                doc["zeros"] = 2
            elif change == "id":
                doc["case_id"] = "elsewhere"
            elif change == "array":
                doc["rows"][1]["u"] = "??"
            elif change == "type":
                doc["count"] = "10"
            elif change == "nested":
                del doc["rows"][0]["v"]
            elif change == "fill":
                next(x for x in tab if x["v"] == "")["v"] = "0"
            elif change == "representation":
                tab[-1]["v"] = "1e0"
            write_table(root / "final.tsv", tab, header)
            write_table(root / "held.tsv", held, ["ID"])
            (root / "result.json").write_text(json.dumps(doc), encoding="utf8")
            check(case, root, spec)

        attempt("unaltered")
        attempt("representation")
        caught = []
        for fault in "value unit merge loss header review count blank zeros id array type nested fill".split():
            try:
                attempt(fault)
            except ValueError:
                caught.append(fault)
            else:
                raise AssertionError("Accepted " + fault)
        return caught


class WorkOrder(unittest.TestCase):
    def test_dictionary_template(self):
        keys = "metric unit canonical factor offset min max warn_min warn_max".split()
        m = metric_table(F / "units.csv", {k: k for k in keys})
        m["conc"]["thousands"] = ","
        p = load((F / "table.json").read_bytes())
        a = build((F / "table.csv").read_bytes(), json.dumps(p).encode())
        p["metrics"] = m
        b = build((F / "table.csv").read_bytes(), json.dumps(p).encode())
        self.assertEqual(a[0]["clean.csv"], b[0]["clean.csv"])
        self.assertEqual(a[1], b[1])
        self.assertTrue(all(row["basis"] for _, row in read_table(b[0]["ledger.csv"])[1]))
        self.assertEqual(sum(x["final_blank"] for x in b[1]["measurements"]), 19)
        self.assertEqual(sum(x["arithmetic_conversions"] for x in b[1]["measurements"]), 7)

    def test_decisions(self):
        self.assertEqual(
            evaluate(Path(__file__).parent),
            dict(matched=10, expected=10, returned=10, wrong_ids=[]),
        )

    def test_all_faults(self):
        self.assertEqual(len(faults()), 14)

    def test_numeric_markers(self):
        for s in ["-999.00", "−９９９", "-9.99e2", "-999,0"]:
            q, r = synthetic(
                [dict(id="1", u="mg", v=s)],
                decimal="either",
                numeric_markers=True,
                invalid={"-999": "source"},
                invalid_action="null",
            )
            self.assertEqual((r[0]["v"], q["cells"]["invalid"]), ("", 1))
        q, r = synthetic(
            [dict(id="1", u="mg", v="0")], numeric_markers=True, invalid={"-999": "source"}
        )
        self.assertEqual(D(r[0]["v"]), 0)
        with self.assertRaises(ValueError):
            synthetic(
                [dict(id="1", u="mg", v="-999.0")],
                numeric_markers=True,
                aliases={"v": {"-999.0": "0"}},
                invalid={"-999": "source"},
            )

    def test_priority_and_differences(self):
        p = plan()
        src = "src,id,grade,v,u\na,1,draft,7,g\nb,1,proof,2.00,g\nc,1,proof,2000,mg\n"
        f, q = build(src.encode(), json.dumps(p).encode())
        self.assertEqual(q["dispositions"], dict(keep=1, duplicate=1, superseded=1))
        self.assertEqual(load(f["groups.json"])[0]["varying_fields"], ["v"])
        f, q = build(src.replace("7,g", "2,g").encode(), json.dumps(p).encode())
        g = load(f["groups.json"])[0]
        self.assertEqual(
            (g["varying_fields"], g["equivalent_representations"], g["survivor"]),
            ([], ["v", "u"], 2),
        )
        f, q = build(src.replace("2000", "3000").encode(), json.dumps(p).encode())
        self.assertEqual(q["dispositions"], dict(review=3))

    def test_custom_limits_and_unit_whitelist(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "d.tsv"
            p.write_bytes(b"m\tu\tt\ta\tw\nx\tmg\tg\t0.001\t10\n")
            rules = metric_table(
                p,
                dict(metric="m", unit="u", canonical="t", factor="a", warn_max="w"),
                delimiter="\t",
            )
            q, r = synthetic(
                [dict(id="1", u="g", v="2"), dict(id="2", u="mg", v="11000")],
                metrics=rules,
                unit_whitelist=True,
                invalid_action="null",
                unknown_unit_label="target",
            )
            self.assertEqual(
                (r[0]["v"], r[0]["u"], D(r[1]["v"]), q["cells"]["flag"]), ("", "g", 11, 1)
            )

    def test_ledger(self):
        f, q = build(DATA.encode(), json.dumps(plan()).encode())
        ledger = [r for _, r in read_table(f["ledger.csv"])[1]]
        self.assertEqual(len(ledger), 11)
        self.assertEqual(ledger[0]["survivor_id"], "b")
        self.assertEqual(ledger[0]["final_value"], "")
        self.assertEqual(D(ledger[8]["converted_value"]), 11)
        self.assertEqual(ledger[8]["final_value"], "")
        self.assertEqual(q["final_numeric"] + q["final_empty"], 10)
        self.assertEqual(q["by_state_and_decision"]["invalid"]["keep"], 2)
        self.assertEqual(q["records_by_flag"]["warn_max=8"]["records"], [5])

    def test_ambiguous_rules(self):
        for extra in [
            dict(min=8, max=7),
            dict(gt=5, max=5),
            dict(decimal="either", thousands=","),
            dict(unit_whitelist="yes"),
            dict(unknown_unit_label="guess"),
        ]:
            with self.subTest(rule=extra), self.assertRaises(ValueError):
                synthetic(
                    [dict(id="1", u="g", v="1")],
                    metrics={"x": {"canonical": "g", "units": {}}},
                    **extra,
                )

    def test_key_and_no_rounding(self):
        from reconcile import same

        rows = [dict(k="003", v="0.1234567891234567891")]
        for changed in [
            dict(k="3", v=rows[0]["v"]),
            dict(k="003", v="0.1234567891234567892"),
            dict(k="003", v="NaN"),
            dict(k="", v="0"),
        ]:
            with self.subTest(row=changed), self.assertRaises(ValueError):
                same(rows, [changed], dict(k="k", v="v"), ["k"], ["v"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--compare-v3":
        print("v3", evaluate(sys.argv[2], False))
        print("v4", evaluate(Path(__file__).parent))
        print("rejected injected errors", faults())
    else:
        unittest.main(verbosity=2)
