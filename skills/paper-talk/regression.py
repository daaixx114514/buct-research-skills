"""Paired, offline validation on the same generated files. Optional previous checker."""

import copy
import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import fitz
from contract import save
from demo import example
from pptx import Presentation
from pptx.util import Pt
from story import verify


def test(root, old=None):
    plan = example(root)
    paper = root / "synthetic.pdf"
    original = root / "output" / "talk.pptx"

    def prior(p):
        return dict(
            source_sha256=p["papers"]["p"]["sha256"],
            pages=[
                dict(
                    slide=i,
                    title=entry["title"],
                    note_anchors=entry["note_checks"],
                    anchors=[
                        dict(
                            id=k,
                            role=p["evidence"][k]["kind"],
                            page=p["evidence"][k]["page"],
                            quote=p["evidence"][k]["quote"],
                        )
                        for k in entry["refs"]
                    ],
                )
                for i, entry in enumerate(p["slides"], 1)
            ],
        )

    tests = [
        ("intact", ""),
        ("resaved", ""),
        ("rewrapped", ""),
        ("new style", ""),
        ("recomputed total", "binding difference"),
        ("bad operand", "source word"),
        ("wrong word", "word index"),
        ("different units", "incompatible input units"),
        ("contradiction", "binding difference"),
        ("wrong comparison", "binding difference"),
        ("stale header", "table changed"),
        ("unit removed in derivation", "binding difference"),
        ("notes reverse", "notes changed"),
        ("unbound quantity", "unbound fields"),
        ("wrong title", "title"),
        ("missing qualifier", "notes omit"),
        ("wrong quote", "quotation"),
        ("wrong unit in cell", "table mismatch"),
        ("swapped values", "table mismatch"),
        ("wrong figure number", "visible source"),
        ("cropped axis", "PowerPoint crop"),
        ("stretched plot", "stretched panel"),
        ("substitute figure", "picture/source mismatch"),
        ("changed theme layout", "template mismatch"),
        ("over time", "Time budget"),
        ("changed source", "Changed paper"),
        ("silent numeric drift", "numeric change"),
    ]
    results = []
    for name, reason in tests:
        current = copy.deepcopy(plan)
        prs = Presentation(original)
        s = prs.slides[1]
        pic = next(o for o in s.shapes if o.name == "measured")
        table = next(o.table for o in s.shapes if o.has_table)
        result = current["slides"][1]
        proof = result["proof"]
        sentence = next(o for o in s.shapes if o.name == "difference")
        if name == "rewrapped":
            sentence.text = "B exceeds A\nby 2 mV"
        if name == "new style":
            sentence.text_frame.paragraphs[0].runs[0].font.italic = True
        if name in {"recomputed total", "contradiction", "wrong comparison", "unit removed in derivation"}:
            # Alter both the draft and its PPTX. The independently declared binding must disagree.
            sentence.text = {
                "recomputed total": "B exceeds A by 6 mV",
                "contradiction": "B exceeds A by 2 mV is false.",
                "wrong comparison": "A exceeds B by 2 mV",
                "unit removed in derivation": "B exceeds A by 2",
            }[name]
            result["objects"][2]["text"] = sentence.text
        if name == "bad operand":
            proof["data"]["b"][2] = "5"
        if name == "wrong word":
            proof["data"]["a"][1] = -1
        if name == "different units":
            proof["data"]["b"][3] = "V"
        if name == "stale header":
            table.cell(0, 1).text = "A"
        if name == "notes reverse":
            s.notes_slide.notes_text_frame.text += " We did repeat both measurements."
        if name == "unbound quantity":
            proof["data"]["stray"] = proof["data"]["b"]
        if name == "wrong title":
            s.shapes.title.text = "Lower reading"
        if name == "missing qualifier":
            s.notes_slide.notes_text_frame.text = "See the bars."
        if name == "wrong quote":
            current["evidence"]["measured"]["quote"] = "Unreported value"
        if name == "wrong unit in cell":
            table.cell(1, 1).text = "4 V"
        if name == "swapped values":
            table.cell(1, 0).text = "4 mV"
            table.cell(1, 1).text = "2 mV"
        if name == "wrong figure number":
            s.shapes[-1].text = "Fig. 2   /   Synthetic signals, p. 1"
        if name == "cropped axis":
            pic.crop_left = 0.12
        if name == "stretched plot":
            pic.width -= Pt(80)
        if name == "substitute figure":
            with fitz.open(paper) as doc:
                other = io.BytesIO(
                    doc[0].get_pixmap(clip=(20, 85, 380, 213), matrix=fitz.Matrix(4, 4)).tobytes("png")
                )
            new = s.shapes.add_picture(other, pic.left, pic.top, pic.width, pic.height)
            new.name = pic.name
            pic._element.getparent().remove(pic._element)
        if name == "changed theme layout":
            prs.slide_layouts[5].name = "Modified layout"
        if name == "over time":
            current["slides"][1]["seconds"] += 1
        if name == "changed source":
            current["papers"]["p"]["sha256"] = "0" * 64
        if name == "silent numeric drift":
            current["slides"][1]["facts"][1][2] = "5 mV"
            table.cell(1, 1).text = "5 mV"
        candidate = root / "trial.pptx"
        if name == "intact":
            candidate = original
        else:
            prs.save(candidate)
        save(root / "candidate.json", current)
        save(root / "prior.json", prior(current))

        def run(fn):
            with redirect_stdout(io.StringIO()):
                try:
                    fn()
                except ValueError as exc:
                    return str(exc)
                return ""

        error = run(lambda: verify(root / "candidate.json", candidate, root / "check"))
        if (reason and reason not in error) or (not reason and error):
            raise AssertionError((name, reason, error))
        v2 = (
            run(lambda: old.audit(paper, candidate, root / "prior.json", root / "old.json"))
            if old
            else None
        )
        results.append(dict(case=name, defect=bool(reason), new=error, previous=v2))
    return results


if __name__ == "__main__":
    old = None
    if len(sys.argv) > 1:
        spec = importlib.util.spec_from_file_location("previous", Path(sys.argv[1]) / "evidence.py")
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
    with TemporaryDirectory() as d:
        results = test(Path(d) / "demo", old)
    for r in results:
        print(r["case"], r["new"] or "OK")
    print("faults", sum(r["defect"] for r in results), "caught", sum(bool(r["new"]) for r in results))
    if old:
        print("previous evidence.py caught", sum(bool(r["previous"]) for r in results))
    if len(sys.argv) > 2:
        save(Path(sys.argv[2]), results)
