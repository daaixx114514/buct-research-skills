"""Synthetic two-page round-trip. Run inside a fresh output directory."""

from pathlib import Path
from pptx import Presentation
from pptx.util import Inches
from contract import save
from deck import build, inspect
from compare_decks import compare
import sys

d = Path(sys.argv[1])
d.mkdir(parents=True, exist_ok=True)
if (d / "template.pptx").exists():
    raise ValueError("Choose a fresh directory")
p = Presentation()
p.slide_width = Inches(12)
p.slide_height = Inches(6.75)
p.slide_layouts[0].name = "Workshop cover"
p.slide_layouts[1].name = "Workshop finding"
p.save(d / "template.pptx")
pages = [
    dict(
        master=0,
        layout=0,
        claim="Compare two reference signals",
        sources=["example table, samples A and B"],
        seconds=20,
        actions=[
            dict(op="text", idx=0, text="Reference signals"),
            dict(op="text", idx=1, text="Synthetic example | A and B"),
        ],
        notes="Both values are synthetic. We compare magnitude only without inferring a population effect.",
    ),
    dict(
        master=0,
        layout=1,
        claim="B exceeds A by 2 mV",
        sources=["example table, A=2 mV, B=4 mV"],
        seconds=40,
        limitations="single readings",
        actions=[
            dict(op="text", idx=0, text="B exceeds A by 2 mV", pt=30),
            dict(
                op="chart",
                name="Signals",
                categories=["A", "B"],
                series={"Reading": [2, 4]},
                box=[1.25, 1.8, 8, 3.6],
                unit="Signal (mV)",
            ),
            dict(
                op="textbox",
                name="Source",
                text="Source: example table 1. One observation per sample.",
                pt=15,
                box=[1.25, 5.7, 9, 0.55],
            ),
        ],
        notes="Read the two observations against the vertical scale. The difference is descriptive only.",
    ),
]
plan = dict(mode="compose", base="template.pptx", count=2, budget_s=60, pages=pages)
save(d / "plan.json", plan)
build(d / "plan.json", d / "talk.pptx")
first = inspect(d / "talk.pptx")
assert first["slides"][1]["layout"] == "Workshop finding"
chart = next(a for a in first["slides"][1]["objects"] if "series" in a)
assert chart["series"][0]["values"] == [2, 4]
plan.update(mode="edit", base="talk.pptx")
pages[0]["actions"] = []
pages[1]["protect_ids"] = [chart["id"]]
pages[1]["actions"] = [
    dict(op="replace", idx=0, before="exceeds", after="is higher than")
]
save(d / "edit.json", plan)
build(d / "edit.json", d / "revised.pptx")
delta = compare(d / "talk.pptx", d / "revised.pptx")
assert [len(x["shape_changes_by_id"]) for x in delta["changes"]] == [0, 1]
save(d / "delta.json", delta)
print("Example: 2 layouts, 60 seconds, 1 native chart, 1 targeted text change")
