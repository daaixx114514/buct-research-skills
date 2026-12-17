"""Synthetic revision example. Only for learning the interface. Use a new directory."""

import sys, subprocess
from pathlib import Path
from contract import save
from facts import digest
from revise import run
from review import examine
from deck import inspect


def demo(d):
    d = d.resolve()
    d.mkdir(parents=True, exist_ok=False)
    subprocess.run(
        [sys.executable, "-B", str(Path(__file__).with_name("example_deck.py")), str(d)], check=True
    )
    source = d / "talk.pptx"
    catalog = inspect(source)
    objs = catalog["slides"][1]["objects"]
    title = next(x["id"] for x in objs if x.get("idx") == 0)
    chart = next(x["id"] for x in objs if "cache" in x)
    (d / "reading.csv").write_text("sample,signal,unit\nA,2,mV\nB,5,mV\n", encoding="utf8")
    facts = {
        k: dict(
            file="reading.csv", where={"sample": k}, column="signal", unit_column="unit", unit="mV"
        )
        for k in "AB"
    }
    facts["gain"] = {"calc": ["diff", "B", "A", 0]}
    patch = {
        "sha256": digest(source),
        "facts": facts,
        "edits": [
            dict(
                page=2,
                id=chart,
                op="point",
                series=0,
                point=1,
                category="B",
                series_name="Reading",
                before=4,
                after="{{B}}",
                reason="Corrected source row B",
            ),
            dict(
                page=2, id=title, before="2 mV", after="{{gain}} mV", reason="Recompute difference"
            ),
            dict(
                page=2,
                notes=True,
                before="The difference is descriptive only.",
                after="B minus A is {{gain}} mV. One observation each, descriptive only.",
                reason="Qualify revised comparison",
            ),
        ],
    }
    save(d / "patch.json", patch)
    out = d / "linked.pptx"
    run("run", source, out, d / "patch.json", d / "trace.json")
    run("verify", source, out, d / "patch.json", d / "checked.json")
    proof = {
        "facts": facts,
        "budget_s": 60,
        "pages": [
            dict(
                refs=["A", "B"],
                claim="Illustrative samples only",
                seconds=20,
                checks=[{"in": "notes", "has": "synthetic"}],
            ),
            dict(
                refs=["A", "B", "gain"],
                claim="Single-observation difference",
                seconds=40,
                checks=[
                    {"in": "shape", "id": title, "equals": "B exceeds A by {{gain}} mV"},
                    {"in": "notes", "has": "B minus A is {{gain}} mV"},
                    {
                        "in": "chart",
                        "id": chart,
                        "field": "val",
                        "series": 0,
                        "point": 1,
                        "equals": "{{B}}",
                    },
                    {
                        "in": "chart",
                        "id": chart,
                        "field": "cat",
                        "series": 0,
                        "point": 1,
                        "equals": "B",
                    },
                ],
            ),
        ],
    }
    save(d / "proof.json", proof)
    verified = examine(out, d / "audit", d / "proof.json")
    if verified["errors"] or verified["review"]:
        raise ValueError("review the demo")
    print(
        "Synthetic: B = 5 mV, A = 2 mV, difference = 3 mV; chart, workbook, title and notes agree."
    )


if __name__ == "__main__":
    demo(Path(sys.argv[1]))
