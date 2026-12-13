"""Check page-specific quotations, slide text, notes, chart categories, units and numeric derivations."""

import hashlib
import re
import sys
from decimal import Decimal
from pathlib import Path

import fitz
from contract import load, save
from deck import inspect
from pptx import Presentation


def norm(s):
    return " ".join(s.replace("\u00ad", "").split())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit(pdf, pptx, bindings, report):
    plan = load(bindings)
    deck = inspect(pptx)
    prs = Presentation(pptx)
    pages = plan["pages"]
    checks = []
    source = sha(pdf)
    if len(pages) != len(deck["slides"]) or not pages:
        raise ValueError("map every slide once")
    if plan["source_sha256"] != source:
        raise ValueError("source changed")
    with fitz.open(pdf) as original:
        for i, (entry, slide) in enumerate(zip(pages, deck["slides"]), 1):
            if entry["slide"] != i or not entry["anchors"]:
                raise ValueError("missing slide or source")
            objects = {o["id"]: o for o in slide["objects"]}
            visible = " ".join(o.get("text", "") for o in objects.values())
            if not entry["title"] or norm(entry["title"]) != norm(prs.slides[i - 1].shapes.title.text):
                raise ValueError(f"{i} title")
            if not slide["notes"].strip() or norm(slide["notes"]) == norm(visible):
                raise ValueError(f"{i} uninformative notes")
            for token in entry.get("note_anchors", []):
                if norm(token) not in norm(slide["notes"]):
                    raise ValueError(f"{i} missing context")
            found = {}
            numbers = {}
            for a in entry["anchors"]:
                p = a["page"]
                quote = norm(a["quote"])
                k = a["id"]
                if not quote or not 1 <= p <= len(original) or k in found:
                    raise ValueError("invalid anchor")
                page = original[p - 1]
                hits = [
                    b
                    for b in page.get_text("blocks")
                    if b[6] == 0 and quote in norm(b[4]) and ("block" not in a or a["block"] == b[5])
                ]
                if len(hits) != 1 or norm(hits[0][4]).count(quote) != 1:
                    raise ValueError(f"{i} absent or ambiguous source {k}")
                block = hits[0]
                found[k] = dict(
                    page=p, block=block[5], bbox=list(block[:4]), quote=quote, role=a["role"]
                )
                for field in a.get("numbers", []):
                    key = field["id"]
                    left = field["prefix"]
                    unit = field["unit"]
                    values = re.findall(
                        re.escape(left)
                        + r"\s*([+−-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*"
                        + re.escape(unit)
                        + r"(?![\w/])",
                        quote,
                    )
                    if len(values) != 1 or key in numbers:
                        raise ValueError("ambiguous quantity " + key)
                    numbers[key] = (Decimal(values[0].replace("−", "-")), unit)
            for fact in entry.get("differences", []):
                x, u = numbers[fact["left"]]
                y, v = numbers[fact["right"]]
                if u != v or fact["id"] in numbers:
                    raise ValueError("bad difference")
                numbers[fact["id"]] = (x - y, u)
            bound = set()
            for link in entry.get("text_links", []):
                x, unit = numbers[link["quantity"]]
                text = objects[link["shape"]]["text"]
                needle = link["template"].format(value=format(x, "f"), unit=unit)
                if norm(needle) not in norm(text):
                    raise ValueError("claim value or unit differs")
                bound.add(link["quantity"])
            charts = {k for k, o in objects.items() if "series" in o}
            if charts != {a["shape"] for a in entry.get("charts", [])}:
                raise ValueError("unmapped chart")
            for a in entry.get("charts", []):
                idx = a["shape"]
                chart = objects[idx]
                obj = next(sh for sh in prs.slides[i - 1].shapes if sh.shape_id == idx).chart
                if (
                    not obj.value_axis.has_title
                    or obj.value_axis.axis_title.text_frame.text != a["axis"]
                ):
                    raise ValueError("axis title")
                if len(chart["series"]) != len(a["series"]):
                    raise ValueError("series count")
                for j, expected in enumerate(a["series"]):
                    series = chart["series"][j]
                    cats = [x[1] for x in chart["cache"][j]["cat"]]
                    if series["name"] != expected["name"] or cats != expected["categories"]:
                        raise ValueError("series/category order")
                    if len(expected["quantities"]) != len(series["values"]):
                        raise ValueError("length mismatch")
                    for key, actual in zip(expected["quantities"], series["values"]):
                        x, u = numbers[key]
                        if Decimal(str(actual)) != x or u != a["unit"] or u not in a["axis"]:
                            raise ValueError("chart datum or unit " + key)
                        bound.add(key)
            if bound != set(numbers):
                raise ValueError("unbound quantities")
            checks.append(
                dict(
                    slide=i,
                    claim=entry["title"],
                    anchors=found,
                    quantities={k: [str(v), u] for k, (v, u) in numbers.items()},
                    notes=slide["notes"],
                )
            )
    save(report, dict(source_sha256=source, pptx_sha256=deck["sha256"], slides=checks))
    print("verified", len(checks), "pages", sum(len(x["quantities"]) for x in checks), "quantities")


if __name__ == "__main__":
    audit(*map(Path, sys.argv[1:]))
