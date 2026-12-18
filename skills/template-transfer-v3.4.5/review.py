"""Review a finished deck, optional source obligations and actual PDF. No template-specific answers."""

import re, argparse
from pathlib import Path
from pptx import Presentation
from contract import load, save
from facts import resolve, expand, digest, need
from deck import inspect, pdfcheck
from native import (
    ERROR_FIELDS,
    point_nodes,
    numeric_equal,
    pack,
    readxml,
    series_data,
    book_path,
    cell_info,
    choose,
)


def flat(items):
    for x in items:
        yield x
        yield from flat(x.get("children", []))


def norm(t):
    t = t.replace("\u00ad", "").replace("−", "-")
    # Do not join adjacent table values or lose the sign of a negative reading.
    t = re.sub(r"(?<=\d)\s+(?=[+-]?\d)", "\u241f", t)
    return re.sub(r"\s+", "", t)


def clipped(p, margin=1.5):
    return [
        w[4]
        for w in p.get_text("words")
        if w[0] < -margin
        or w[1] < -margin
        or w[2] > p.rect.width + margin
        or w[3] > p.rect.height + margin
    ]


def layout_warnings(page):
    """Report real line intersections, not overlaps of background shapes."""
    boxes = []
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            t = "".join(x["text"] for x in line["spans"]).strip()
            if t and tuple(line["dir"]) == (1.0, 0.0):
                boxes.append((*line["bbox"], t))
    overlaps = []
    boxes.sort(key=lambda a: a[1])
    for i, (x, y, r, b, t) in enumerate(boxes):
        for x2, y2, r2, b2, u in boxes[i + 1 :]:
            if y2 >= b:
                break
            w = min(r, r2) - max(x, x2)
            h = min(b, b2) - y2
            if w > 3 and h > 0.42 * min(b - y, b2 - y2) and t != u:
                overlaps.append([t[:70], u[:70]])
    return overlaps[:24]


def chart_records(chart, parts, on_error=None):
    part = str(chart.part.partname).lstrip("/")
    root = readxml(parts[part])
    book = pack(parts[book_path(parts, part, root)])
    records = []
    cache = {}
    for i, s in enumerate(series_data(root)):
        for field in ("tx", "cat", "val", "xVal", "yVal", "bubbleSize", *ERROR_FIELDS):
            for point in point_nodes(s, field):
                idx = int(point.get("idx"))
                try:
                    node, _, _, _, sheet, addr = cell_info(book, s, field, idx, cache)
                except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
                    if on_error is None:
                        raise
                    on_error(f"series {i}, {field}[{idx}]: {exc}")
                    continue
                records.append(
                    dict(
                        series=i,
                        field=field,
                        point=idx,
                        source=sheet + "!" + addr,
                        value=node.text,
                    )
                )
    need(records, "no verifiable cached data")
    return records


def examine(path, folder, proof=None, pdf=None):
    directory = Path(folder)
    directory.mkdir(parents=True, exist_ok=True)
    spec = load(proof) if proof else {}
    refs = resolve(spec.get("facts", {}), proof.parent) if proof else {}
    original = spec.get("pages", [])
    pages = expand(original, refs)
    data = inspect(path)
    prs = Presentation(path)
    parts = pack(path.read_bytes())
    errors = []
    flags = []
    audit = []
    if proof:
        need(pages and len(pages) == len(prs.slides), "one proof entry per slide")
        if "budget_s" in spec:
            total = sum(p["seconds"] for p in pages)
            need(
                all(p["seconds"] > 0 for p in pages) and total <= spec["budget_s"],
                "duration exceeds budget or bad timing",
            )
    render = None
    if pdf:
        import fitz

        pdfcheck(path, pdf, directory)
        render = load(directory / "render-review.json")
        with fitz.open(pdf) as doc:
            for j, pg in enumerate(doc):
                r = render["pages"][j]
                r["edge_words"] = clipped(pg)
                r["line_overlap"] = layout_warnings(pg)
                for name in (
                    "missing_or_reflowed",
                    "check_missing_image",
                    "replacement_char",
                    "edge_words",
                    "line_overlap",
                ):
                    if r[name]:
                        flags.append([j + 1, name, r[name]])
                if (
                    abs(
                        pg.rect.width / pg.rect.height
                        - prs.slide_width / prs.slide_height
                    )
                    > 0.01
                ):
                    errors.append([j + 1, "page aspect ratio"])
    for i, (slide, record) in enumerate(
        zip(prs.slides, data["slides"], strict=True), 1
    ):
        req = pages[i - 1] if pages else {}
        values = list(flat(record["objects"]))
        objects = {x["id"]: x for x in values}
        charts = {}

        def scan(shapes):
            for s in shapes:
                if s.has_chart:

                    def flag(msg):
                        hard = (
                            "disagree",
                            "missing cell",
                            "duplicate workbook cell",
                            "not a finite measurement",
                        )
                        (errors if any(t in msg for t in hard) else flags).append(
                            [i, "check chart", s.shape_id, msg]
                        )

                    try:
                        charts[s.shape_id] = chart_records(s.chart, parts, flag)
                    except Exception as exc:
                        flag(str(exc) or type(exc).__name__)
                elif hasattr(s, "shapes"):
                    scan(s.shapes)

        scan(slide.shapes)
        if record["outside"]:
            flags.append([i, "outside", record["outside"]])
        if not record["notes"].strip():
            flags.append([i, "missing notes"])
        titles = slide.shapes.title
        title = titles.text if titles is not None and titles.has_text_frame else ""
        texts = [
            t
            for x in values
            for t in [
                x.get("text", ""),
                *(str(c) for row in x.get("cells", []) for c in row),
            ]
            if t.strip()
        ]
        if not title and texts:
            title = texts[0]
        if any(
            re.search(
                r"\{\{[^}]+\}\}|Click to (?:edit|add)|单击此处|待替换|\bTODO\b", t, re.I
            )
            for t in texts
        ):
            flags.append([i, "review placeholder text"])
        if pages:
            need(
                req.get("refs") and set(req["refs"]) <= set(refs),
                f"page {i} needs source identifiers",
            )
            need(
                req.get("claim") and req.get("checks"),
                f"page {i} requires claim and checks",
            )
            cited = set(
                re.findall(r"\{\{([\w.-]+)(?::(?:unit|raw))?\}\}", str(original[i - 1]))
            )
            need(
                cited <= set(req["refs"]),
                f"page {i} has unlisted fact(s) {cited - set(req['refs'])}",
            )
        for check in req.get("checks", []):
            field = check["in"]
            if field == "axis":
                obj = objects[check["id"]]
                names = obj.get("axis_titles", [])
                if not check.get("equals") or check["equals"] not in names:
                    errors.append([i, "axis title", check, names])
                continue
            if field == "chart":
                selected = [
                    r
                    for r in charts.get(check["id"], [])
                    if all(r[k] == check[k] for k in ("series", "point", "field"))
                ]
                equal = len(selected) == 1 and (
                    str(check["equals"]) == selected[0]["value"]
                    if check["field"] in ("tx", "cat")
                    else numeric_equal(check["equals"], selected[0]["value"])
                )
                if not equal:
                    errors.append([i, "chart point", check])
                continue
            elif field == "notes":
                samples = [record["notes"]]
            elif field == "page":
                samples = texts
            elif field == "pdf":
                need(render, "provide --pdf")
                samples = [render["pages"][i - 1]["text"]]
            elif field == "shape":
                x = objects[check["id"]]
                if "cell" in check:
                    r, c = check["cell"]
                    samples = [choose(choose(x["cells"], r), c)]
                else:
                    samples = [x["text"]]
            else:
                raise ValueError("unknown region " + str(field))
            need(
                sum(k in check for k in ("equals", "has", "absent")) == 1,
                "use one of equals, has or absent",
            )
            if "equals" in check:
                ok = check["equals"] in samples
            else:
                token = check.get("has", check.get("absent"))
                need(isinstance(token, str) and token.strip(), "nonempty text check")
                token = token.strip()
                left = r"(?<![\d.+−-])" if token[0].isdigit() else ""
                right = r"(?!\d|\.\d|[Ee][+-]?\d)" if token[-1].isdigit() else ""
                found = any(
                    re.search(left + re.escape(norm(token)) + right, norm(t))
                    for t in samples
                )
                ok = found if "has" in check else not found
            if not ok:
                errors.append([i, "content", check])
        audit.append(
            dict(
                page=i,
                slide_id=slide.slide_id,
                title=title,
                layout=record["layout"],
                actual_text=texts,
                notes=record["notes"],
                linked_cells=charts,
                review_plan=req,
            )
        )
    result = dict(
        deck=digest(path),
        input_proof=digest(proof) if proof else None,
        rendered_pdf=digest(pdf) if pdf else None,
        facts=refs,
        slides=audit,
        errors=errors,
        review=flags,
        scope="Only listed bindings and readable cells checked. Inspect source meaning, plot interpretation and every rendered page.",
    )
    save(directory / "review.json", result)
    print("slides", len(audit), "errors", len(errors), "manual checks", len(flags))
    print("\n".join(str(r)[:240] for r in (errors + flags)[:12]))
    return result


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("pptx", type=Path)
    a.add_argument("directory", type=Path)
    a.add_argument("--proof", type=Path)
    a.add_argument("--pdf", type=Path)
    opt = a.parse_args()
    if examine(opt.pptx, opt.directory, opt.proof, opt.pdf)["errors"]:
        raise SystemExit(1)
