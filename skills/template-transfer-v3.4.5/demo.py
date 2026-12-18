"""Build a disposable bilingual fixture and verify three linked data channels (offline)."""

from pathlib import Path
import sys, json, subprocess
from pptx import Presentation
from contract import save, load
from facts import expand, resolve
from layout import compile_plan
from adapt import audit


def demo(d):
    d.mkdir(parents=True, exist_ok=False)
    src = d / "input"
    src.mkdir()
    deck = Presentation()
    deck.slide_layouts[0].name = "Study title"
    deck.slide_layouts[3].name = "Study results"
    deck.save(src / "template.pptx")
    (src / "signal.csv").write_text("sample,value\nA,2\nB,4\n", encoding="utf8")
    save(
        src / "case.json",
        dict(
            case_id="demo",
            slide_count=2,
            time_limit_s=60,
            output_contract={
                "required_fields": {
                    "case_id": "string",
                    "pages": "array",
                    "status": "string",
                }
            },
        ),
    )
    spec = {
        key: dict(file="signal.csv", where={"sample": key}, column="value", unit="mV")
        for key in "AB"
    }
    cfg = dict(
        template="template.pptx",
        facts=spec,
        mode="compose",
        title_pt=30,
        body_pt=22,
        uncertainty="Two single observations. Population effects are unknown.",
        changes=["Bound both chart points to the original measured values."],
        pages=[
            dict(
                layout="Study title",
                title="Signal readings",
                seconds=15,
                source="signal.csv rows 2–3",
                notes="Compare two isolated observations with the same unit.",
                items=["Two single measurements"],
            ),
            dict(
                layout="Study results",
                title="Observed signal by sample",
                seconds=40,
                source="signal.csv rows 2–3",
                notes="Sample A measured {{A}} mV and sample B measured {{B}} mV. Replicate both measurements before drawing a conclusion.",
                items=[
                    dict(
                        idx=1,
                        categories=["A", "B"],
                        series={"Signal": ["{{A}}", "{{B}}"]},
                        unit="Signal (mV)",
                        labels=True,
                        min=0,
                    ),
                    dict(
                        idx=2,
                        text="A measured {{A}} mV.\nB measured {{B}} mV.\nEach sample was measured once.",
                        pt=21,
                    ),
                ],
            ),
        ],
    )
    save(d / "recipe.json", cfg)
    plan = compile_plan(src, expand(cfg, resolve(spec, src)), d / "example.pptx")
    rows = audit(d / "example.pptx", plan)
    save(d / "example-check.json", rows)
    cells = rows[1]["objects"][1]["data"]["cells"]
    assert [float(c[-1]) for c in cells if c[1] == "val"] == [2, 4]
    print(
        "Example only: checked two slides, native chart, referenced cells and notes. No PDF yet."
    )
    print("Next: python -B adapt.py run", src, d / "recipe.json", d / "output")


if __name__ == "__main__":
    demo(Path(sys.argv[1]))
