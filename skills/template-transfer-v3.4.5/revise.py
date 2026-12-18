"""Reproducible surgical editing; original and all unrelated ZIP entries stay intact."""

import sys, tempfile, os, re
from pathlib import Path
from pptx import Presentation
from facts import resolve, expand, digest, need
from contract import load, save
from native import pack, encode, refs, xml, readxml, substitute, change_point
from deck import inspect


def patch(source, plan):
    spec = load(plan)
    need(spec["sha256"] == digest(source), "wrong revision; inspect the original first")
    facts = resolve(spec.get("facts", {}), plan.parent)
    raw = source.read_bytes()
    data = pack(raw)
    prs = Presentation(source)
    events = []
    count = refs(data)
    for i, original in enumerate(spec["edits"], 1):
        op = expand(original, facts)
        n = op["page"]
        need(type(n) == int and 1 <= n <= len(prs.slides), "invalid page")
        slide = prs.slides[n - 1]
        need(op.get("slide_id", slide.slide_id) == slide.slide_id, "slide ID mismatch")
        path = str(slide.part.partname).lstrip("/")
        allowed = {
            "page",
            "slide_id",
            "id",
            "reason",
            "before",
            "after",
            "source",
            "op",
        }
        if op.get("op", "text") == "point":
            allowed.update(
                {
                    "field",
                    "series",
                    "point",
                    "category",
                    "series_name",
                    "linked_sides",
                    "x",
                }
            )
            action = change_point(data, path, op, count)
        else:
            allowed.update({"notes", "paragraph", "cell", "runs", "rgb"})
            need(op.get("op", "text") == "text", "unknown edit")
            if op.get("notes"):
                need(
                    slide.has_notes_slide and not ("cell" in op or "id" in op),
                    "requires existing notes, no id or cell",
                )
                path = str(slide.notes_slide.part.partname).lstrip("/")
                need(count[path] == 1, "notes part is shared")
            tree = readxml(data[path])
            action = substitute(tree, op)
            data[path] = xml(tree)
        need(
            not set(op) - allowed, f"unexpected fields in edit {i}: {set(op) - allowed}"
        )
        events.append(dict(sequence=i, rule=original, part=path, result=action))
    need(events, "no edits")
    return raw, data, events, facts


def verify(source, new, plan, report):
    raw, expected, events, facts = patch(source, plan)
    actual = pack(new.read_bytes())
    need(expected.keys() == actual.keys(), "unexpected parts added or removed")
    wrong = [k for k in expected if actual[k] != expected[k]]
    need(not wrong, "unplanned change: " + str(wrong[:8]))
    before = pack(raw)
    changed = [n for n in before if before[n] != actual[n]]
    need(changed, "edits cancelled out")
    deck = inspect(new)
    # Surface old numeric claims in other objects without rewriting unrelated mentions.
    stale = []
    values = {str(e["rule"]["before"]) for e in events}

    def walk(items):
        for x in items:
            yield x
            yield from walk(x.get("children", []))

    for p in deck["slides"]:
        items = [("notes", p["notes"])]
        for x in walk(p["objects"]):
            items.append(
                (
                    x["id"],
                    x.get("text", "")
                    + "\n"
                    + "\n".join(str(c) for row in x.get("cells", []) for c in row),
                )
            )
        for k, t in items:
            for old in sorted(values):
                if re.search(r"(?<![\d.])" + re.escape(old) + r"(?!\d|\.\d)", t):
                    stale.append(dict(page=p["page"], id=k, check=old))
    save(
        report,
        dict(
            original=digest(source),
            result=digest(new),
            plan=digest(plan),
            events=events,
            facts=facts,
            changed=changed,
            untouched=len(before) - len(changed),
            review_old_mentions=stale,
        ),
    )
    print(
        f"{len(events)} edits, {len(changed)} parts changed, {len(stale)} old mentions to review"
    )


def run(mode, source, new, plan, report):
    need(
        report.resolve() not in {x.resolve() for x in (source, new, plan)},
        "choose a separate report",
    )
    if mode == "verify":
        return verify(source, new, plan, report)
    need(
        mode == "run" and not new.exists() and new.resolve() != source.resolve(),
        "use run and a fresh file",
    )
    raw, parts, _, _ = patch(source, plan)
    new.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=new.parent) as tmp:
        path = Path(tmp) / "candidate.pptx"
        path.write_bytes(encode(raw, parts))
        verify(source, path, plan, report)
        os.replace(path, new)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(
            "revise.py run|verify source.pptx new.pptx edits.json log.json"
        )
    run(sys.argv[1], *map(Path, sys.argv[2:]))
