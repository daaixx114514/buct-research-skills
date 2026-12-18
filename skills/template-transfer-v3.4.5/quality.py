"""Review the actual exported PDF against each template region and visible anchors."""

import re, math, fitz
from pptx import Presentation
from rendercheck import norm, bounds
from deck import rect
from facts import need
from rehearsal import stats


def actual_font(sh):
    styles = set()
    if not sh.has_text_frame:
        return []
    for p in sh.text_frame.paragraphs:
        for r in p.runs:
            z = r.font.size or p.font.size
            if z:
                styles.add(round(z.pt, 2))
    return sorted(styles)


def hit(rectangle, sp):
    x, y = sp["origin"]
    return (
        rectangle.x0 - 2 <= x < rectangle.x1 + 2
        and rectangle.y0 - 2 <= y <= rectangle.y1 + 3
    )


def evidence_cells(pg, s, spans, obj, flags):
    x = next(x for x in s.shapes if x.shape_id == obj["id"])
    t = x.table
    left = x.left / 12700
    top = x.top / 12700
    y = top
    verified = 0
    uncertain = []
    for r, row in enumerate(t.rows):
        h = row.height / 12700
        u = left
        for c, col in enumerate(t.columns):
            w = col.width / 12700
            cell = t.cell(r, c)
            if not cell.is_spanned and cell.text.strip():
                ww = sum(t.columns[c + j].width for j in range(cell.span_width)) / 12700
                hh = sum(t.rows[r + j].height for j in range(cell.span_height)) / 12700
                rc = fitz.Rect(u, y, u + ww, y + hh)
                text = "".join(q["text"] for q in spans if hit(rc, q))
                if norm(cell.text) != norm(text):
                    uncertain.append(
                        dict(row=r, col=c, expected=cell.text, observed=text[:80])
                    )
                else:
                    verified += 1
            u += w
        y += h
    obj["checked_cells"] = verified
    obj["uncertain_cells"] = uncertain
    if uncertain:
        flags.append(
            f"table {x.shape_id}: inspect cell positions {[(v['row'], v['col']) for v in uncertain][:8]}"
        )


def review_geometry(pg, s, row, cfg, plan, flags):
    lines = [
        l
        for b in pg.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
        for l in b.get("lines", [])
    ]
    spans = [v for l in lines for v in l["spans"] if v["text"].strip()]
    callout = row["review"]
    callout.extend(row.get("reference_warnings", []))
    by_id = {sh.shape_id: sh for sh in s.shapes}
    for obj in row["objects"]:
        kind = obj["role"]
        ident = obj["id"]
        rc = bounds(obj["box"])
        sh = by_id[ident]
        if kind == "table":
            evidence_cells(pg, s, spans, obj, flags)
        if kind == "chart":
            found = [v for v in spans if hit(rc, v)]
            obj["category_labels_checked"] = []
            for serial, channel, idx, sheet, cell, val in obj["data"]["cells"]:
                if channel != "cat" or serial:
                    continue
                if not any(norm(val) == norm(v["text"]) for v in found):
                    if norm(val) not in norm("".join(v["text"] for v in found)):
                        flags.append(f"chart {ident} missing category {val}")
                else:
                    obj["category_labels_checked"].append(val)
            # Compare rendered signed numbers and tick labels in the actual PDF.
            numbers = [
                v
                for v in found
                if re.fullmatch(r"[-+−]?\d+(?:[.,]\d+)?%?", v["text"].strip())
            ]
            collisions = []
            for i, v in enumerate(numbers):
                r = fitz.Rect(v["bbox"])
                for v2 in numbers[i + 1 :]:
                    other = fitz.Rect(v2["bbox"])
                    if (r & other).get_area() > 0.24 * min(
                        r.get_area(), other.get_area()
                    ):
                        collisions.append([v["text"], v2["text"]])
            obj["numeric_collision_candidates"] = collisions
            if collisions:
                flags.append(f"chart {ident} numeric label overlap: {collisions[:5]}")
        if kind not in ("title", "text"):
            continue
        txt = norm(obj["text"])
        ink = [v for v in spans if hit(rc, v) and norm(v["text"]) in txt]
        obj["requested_pt"] = actual_font(sh)
        if not ink:
            continue
        lines_used = set(round(v["origin"][1] / 3) for v in ink)
        obj["line_count_estimate"] = len(lines_used)
        if (
            kind == "title"
            and len(lines_used) > 1
            and "\n" not in obj["text"]
            and row["page"] != 1
        ):
            callout.append(
                f"title {ident}: spans multiple lines, prefer a shorter title"
            )
        if any(v["bbox"][3] > rc.y1 + 6 for v in ink):
            callout.append(f"check final line of {ident}")
        if obj["requested_pt"] and min(q["size"] for q in ink) < 0.89 * min(
            obj["requested_pt"]
        ):
            callout.append(f"inspect reduced font in {ident}")
    # Fixed master text must not silently disappear behind a slide-level overlay.
    constant = []
    if s._element.get("showMasterSp", "1") not in ("0", "false"):
        for owner in (s.slide_layout.slide_master, s.slide_layout):
            for x in owner.shapes:
                val = getattr(x, "text", "").strip()
                if x.is_placeholder or not val or len(norm(val)) < 3 or None in rect(x):
                    continue
                rc = bounds(rect(x))
                text = "".join(v["text"] for v in spans if hit(rc, v))
                ok = norm(val) in norm(text)
                constant.append(
                    {"name": x.name, "text": val[:150], "in_pdf_region": ok}
                )
                if not ok:
                    callout.append("check fixed template text " + x.name)
    row["fixed_text"] = constant
    pgdata = cfg["pages"][row["page"] - 1]
    weight = stats(pgdata["notes"])["weight"]
    sec = pgdata["seconds"]
    row["talk"] = dict(
        seconds=sec, weighted_length=weight, units_per_s=round(weight / sec, 2)
    )
    if sec > 15 and weight / sec > 5.6:
        callout.append("dense speaker notes: rehearse or shorten")
    if sec > 25 and weight / sec < 1.25:
        callout.append("brief speaker notes: check pacing")
    for request in pgdata.get("assertions", []):
        where = request["in"]
        expected = request["has"]
        target = {
            "slide": pg.get_text(),
            "notes": pgdata["notes"],
            "claim": row["claim"],
        }.get(where)
        need(
            isinstance(target, str) and isinstance(expected, str) and expected.strip(),
            "assertions need in (slide, notes or claim) and has",
        )
        if norm(expected) not in norm(target):
            flags.append(f"{where} missing linked observation {expected[:60]}")


def report_book(cfg, rows):
    out = []
    for pg, row in zip(cfg["pages"], rows):
        charts = []
        images = []
        refs = []
        for x in row["objects"]:
            if x["role"] == "chart":
                data = x["data"]
                charts.append(
                    dict(
                        id=x["id"],
                        unit=[z["unit"] for z in data["axes"]],
                        workbook=data["workbook"],
                        links=x.get("row_links", []),
                    )
                )
            elif x["role"] == "picture":
                images.append(x.get("origin"))
        out.append(
            dict(
                page=row["page"],
                layout=row["layout"],
                origin=pg.get("from_slide"),
                claim=row.get("claim"),
                seconds=pg["seconds"],
                source=pg["source"],
                verification=row.get("source_check"),
                locators=row.get("refs", []),
                charts=charts,
                pictures=images,
                figure_checks=row.get("figure_checks", []),
                claim_checks=row.get("claim_checks", []),
                render=row.get("warnings", ["pending"]),
                review=row.get("review", []),
            )
        )
    return out
