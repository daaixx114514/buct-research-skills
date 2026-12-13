"""Make a reusable synthetic source, master-based template, plan and editable talk."""

import sys
from pathlib import Path

import fitz
from contract import save
from deck import digest
from pptx import Presentation
from studio import compose


def example(d):
    d.mkdir(parents=True, exist_ok=False)
    paper = d / "synthetic.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=450, height=290)
        page.insert_text((26, 34), "Synthetic exercise. Does the reference signal change?")
        page.insert_text((26, 61), "Figure 1. A: 2 mV. B: 4 mV. One reading each.")
        for y, lab, width in [(110, "A", 120), (167, "B", 240)]:
            page.insert_text((28, y + 15), lab, fontsize=14)
            page.draw_rect((55, y, 55 + width, y + 20), color=None, fill=(0.04, 0.45, 0.44))
            page.insert_text((60 + width, y + 15), str(width // 60) + " mV")
        page.insert_text((26, 246), "No repeated measurements. Precision cannot be estimated.")
        doc.save(paper)
    prs = Presentation()
    prs.save(d / "base.pptx")

    def label(t, box, pt=17):
        return dict(type="text", box=box, text=t, size=pt, color="143348")

    plan = dict(
        template="base.pptx",
        papers={"p": dict(file=paper.name, sha256=digest(paper.read_bytes()))},
        requirements=dict(
            audience="Lab group",
            count=2,
            budget_s=50,
            required_refs=["measured", "limit"],
            sequence=["question", "result"],
        ),
        evidence=dict(
            question=dict(paper="p", page=1, kind="question", quote="Does the reference signal change?"),
            measured=dict(
                paper="p",
                page=1,
                kind="measurement",
                quote="Figure 1. A: 2 mV. B: 4 mV. One reading each.",
                label="Fig. 1",
                crop=[20, 80, 380, 208],
                preserve="bar ends, labels and units",
            ),
            limit=dict(paper="p", page=1, kind="boundary", quote="No repeated measurements."),
        ),
        slides=[
            dict(
                role="question",
                layout=[0, 5],
                title="Does the signal change?",
                title_style={"size": 30},
                claim="Compare two single readings.",
                seconds=15,
                refs=["question"],
                objects=[
                    label("Two samples, one reading each.", [40, 200, 650, 70], 27),
                    label("Synthetic exercise, p. 1", [40, 460, 620, 40], 13),
                ],
                source_label="Synthetic exercise, p. 1",
                notes="We recorded each sample once. Look for direction and units.",
                note_checks=["once"],
            ),
            dict(
                role="result",
                layout=[0, 5],
                title="B has the higher reading",
                title_style={"size": 30},
                claim="B reads 4 mV, A reads 2 mV.",
                seconds=35,
                refs=["measured", "limit"],
                objects=[
                    dict(type="figure", id="measured", box=[55, 104, 610, 206]),
                    dict(
                        type="table",
                        name="readings", box=[90, 322, 535, 64],
                        rows=[["A", "B"], ["2 mV", "4 mV"]],
                        size=16,
                    ),
                    dict(type="text", name="difference", box=[90, 396, 535, 42],
                         text="B exceeds A by 2 mV", size=19, align="CENTER", bold=True),
                    label("Fig. 1   /   Synthetic signals, p. 1", [40, 460, 620, 40], 13),
                ],
                proof={
                    "data": {"a": ["measured", 3, "2", "mV"], "b": ["measured", 6, "4", "mV"]},
                    "derive": {"gain": ["diff", "b", "a", 0]},
                    "readings": {"higher": ["measured", "B", "The lower bar extends farther right."]},
                    "bind": {"difference": "{higher} exceeds A by {gain} mV",
                             "@cell/0/1/0": "{a} mV", "@cell/0/1/1": "{b} mV"},
                },
                facts=[["measured", "2 mV", "2 mV", 0, 1, 0], ["measured", "4 mV", "4 mV", 0, 1, 1]],
                notes="Compare the bar ends. Without repeated measurements we cannot estimate precision.",
                note_checks=["cannot estimate precision"],
                limits="No replication.",
            ),
        ],
    )
    save(d / "plan.json", plan)
    compose(d / "plan.json", d / "output")
    return plan


if __name__ == "__main__":
    example(Path(sys.argv[1]))
