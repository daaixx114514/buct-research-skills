"""Resolve semantic slots against a concrete PowerPoint template and check realized geometry."""

from pathlib import Path
import sys, copy, math
from deck import inspect, build, Presentation, digest
from contract import save, load
from PIL import Image
from proof import visible, check_chart, pack

KINDS = {
    "title": ["TITLE", "CENTER_TITLE"],
    "subtitle": ["SUBTITLE"],
    "body": ["BODY", "OBJECT"],
    "picture": ["PICTURE", "OBJECT"],
    "chart": ["CHART", "OBJECT"],
    "table": ["TABLE", "OBJECT"],
}


def kind(p):
    return p["kind"].split(" ")[0]


def match(templates, page):
    choices = []
    roles = page["slots"]
    if not roles or len(roles) > 8:
        raise ValueError("use explicit mapping for empty or unusually dense pages")
    for layout in templates:
        if "master" in page and page["master"] != layout["master"]:
            continue
        if "allowed_layouts" in page and layout["name"] not in page["allowed_layouts"]:
            continue
        ph = [
            p
            for p in layout["placeholders"]
            if kind(p) not in ("DATE", "FOOTER", "SLIDE_NUMBER", "HEADER")
        ]
        if len(ph) < len(roles):
            continue

        def search(j, selected, cost):
            if j == len(roles):
                choices.append((cost + 2 * (len(ph) - len(roles)), layout, selected))
                return
            slot = roles[j]
            for p in ph:
                if p in selected or ("idx" in slot and p["idx"] != slot["idx"]):
                    continue
                options = KINDS[slot["role"]]
                if kind(p) not in options or None in p["inches"]:
                    continue
                if p["inches"][2] < slot.get("min_width", 0) or p["inches"][
                    3
                ] < slot.get("min_height", 0):
                    continue
                search(j + 1, selected + [p], cost + options.index(kind(p)))

        search(0, [], 0)
    if not choices:
        raise ValueError("no matching template layout for " + page["claim"])
    choices.sort(
        key=lambda x: (x[0], x[1]["master"], x[1]["layout"], [p["idx"] for p in x[2]])
    )
    best = choices[0]
    if (
        len(choices) > 1
        and best[0] == choices[1][0]
        and not page.get("approve_tie_break", False)
    ):
        raise ValueError(
            "equivalent slots or layouts, specify allowed_layouts, master or idx"
        )
    return best


def resolve(path):
    c = load(path)
    base = path.parent / c["base"]
    tpl = inspect(base)
    resolved = copy.deepcopy(c)
    if c["mode"] != "compose":
        raise ValueError("compose using actual target template")
    resolved["template_sha256"] = tpl["sha256"]
    for page in resolved["pages"]:
        cost, layout, slots = match(tpl["layouts"], page)
        page.update(
            master=layout["master"],
            layout=layout["layout"],
            layout_name=layout["name"],
            slot_penalty=cost,
            actions=[],
        )
        for src, p in zip(page["slots"], slots):
            action = copy.deepcopy(src["action"])
            t = src["role"]
            if "box" in action or "idx" in action or "id" in action:
                raise ValueError("slot mapping owns geometry")
            if action["op"] != ("text" if t in ("title", "subtitle", "body") else t):
                raise ValueError("role/action disagreement")
            if action.get("pt", 1000) < c.get("min_pt", 0):
                raise ValueError("below explicit minimum font")
            action["idx"] = p["idx"]
            page["actions"].append(action)
            src.update(
                anchor=p["inches"], resolved_idx=p["idx"], placeholder_kind=kind(p)
            )
    return resolved


def within(a, b, tol=0.002):
    x, y, w, h = a
    X, Y, W, H = b
    return (
        w > 0
        and h > 0
        and x >= X - tol
        and y >= Y - tol
        and x + w <= X + W + tol
        and y + h <= Y + H + tol
    )


def overlap(a, b):
    x, y, w, h = a
    X, Y, W, H = b
    return (
        min(x + w, X + W) > max(x, X) + 0.002 and min(y + h, Y + H) > max(y, Y) + 0.002
    )


def verify(path, pptx, report):
    plan = resolve(path)
    tpl = inspect(path.parent / plan["base"])
    deck = inspect(pptx)
    if tpl["dimensions_emu"] != deck["dimensions_emu"] or len(deck["slides"]) != len(
        plan["pages"]
    ):
        raise ValueError("dimensions or page count")
    prs = Presentation(pptx)
    package = pack(pptx.read_bytes())
    seen = {}
    records = []
    for i, (slide, page) in enumerate(zip(deck["slides"], plan["pages"]), 1):
        visible(prs.slides[i - 1])
        layout = next(
            x
            for x in tpl["layouts"]
            if (x["master"], x["layout"]) == (page["master"], page["layout"])
        )
        for key in ["layout_hash", "master_hash", "theme_hashes"]:
            if slide[key] != layout[key]:
                raise ValueError(f"slide {i} changed {key}")
        if (
            slide["outside"]
            or not slide["notes"].strip()
            or slide["notes"].strip() != page["notes"].strip()
        ):
            raise ValueError(f"slide {i} notes or boundaries")
        boxes = []
        matched = set()
        for s in page["slots"]:
            a = s["action"]
            idx = s["resolved_idx"]
            role = s["role"]
            xs = [
                x
                for x in slide["objects"]
                if (
                    x.get("idx") == idx if a["op"] == "text" else x["name"] == a["name"]
                )
            ]
            if len(xs) != 1 or xs[0]["id"] in matched:
                raise ValueError("ambiguous output object")
            obj = xs[0]
            matched.add(obj["id"])
            b = obj["inches"]
            slot = s["anchor"]
            if None in b or not within(b, slot):
                raise ValueError(f"page {i} object outside slot {idx}")
            if any(overlap(b, x) for x in boxes + page.get("reserved", [])):
                raise ValueError(f"page {i} overlap")
            boxes.append(b)
            if a["op"] == "text":
                if obj["text"] != a["text"]:
                    raise ValueError("text mismatch")
                if not all(abs(x - y) < 0.002 for x, y in zip(b, slot)):
                    raise ValueError("placeholder drift")
                sh = prs.slides[i - 1].placeholders[idx]
                for par in sh.text_frame.paragraphs:
                    for font in [par.font] + [r.font for r in par.runs]:
                        if font.size is not None and font.size.pt < plan.get(
                            "min_pt", 0
                        ):
                            raise ValueError("small type")
                        if font.name or font.color.type is not None:
                            raise ValueError("explicit font or color override")
                key = (slide["layout_hash"], idx)
                if seen.setdefault(key, b) != b:
                    raise ValueError("inconsistent placement")
            elif role == "chart":
                sh = next(
                    x for x in prs.slides[i - 1].shapes if x.shape_id == obj["id"]
                )
                check_chart(sh, a, package)
                if len(obj["series"]) != len(a["series"]):
                    raise ValueError("series count")
                for j, (name, values) in enumerate(a["series"].items()):
                    if (
                        obj["series"][j] != {"name": name, "values": values}
                        or [x[1] for x in obj["cache"][j]["cat"]] != a["categories"]
                    ):
                        raise ValueError("chart data mismatch")
            elif role == "table":
                if obj["cells"] != [[str(t) for t in row] for row in a["cells"]]:
                    raise ValueError("table mismatch")
            elif role == "picture":
                f = path.parent / a["file"]
                with Image.open(f) as im:
                    if (
                        obj["picture_sha256"] != digest(f.read_bytes())
                        or abs(b[2] / b[3] - im.width / im.height) > 0.001
                    ):
                        raise ValueError("changed image or aspect")
            records.append(
                dict(
                    slide=i,
                    layout=layout["name"],
                    role=role,
                    idx=idx,
                    shape_id=obj["id"],
                    anchor=slot,
                    actual=b,
                )
            )
        if any(
            x["id"] not in matched and ("idx" not in x or x.get("text", "").strip())
            for x in slide["objects"]
        ):
            raise ValueError("unmapped visible content")
    save(report, dict(template=tpl["sha256"], output=deck["sha256"], slots=records))
    print(
        "verified",
        len(deck["slides"]),
        "slides",
        len(records),
        "slots",
        [x["layout"] for x in deck["slides"]],
    )


if __name__ == "__main__":
    op, src, dst, report = sys.argv[1:]
    src, dst, report = map(Path, (src, dst, report))
    if op == "run":
        plan = src.with_suffix(".resolved.json")
        save(plan, resolve(src))
        build(plan, dst)
    elif op != "verify":
        raise ValueError("run|verify plan.json slides.pptx report.json")
    verify(src, dst, report)
