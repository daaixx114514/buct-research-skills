"""Build a page map against real masters and real slide placeholders."""

import copy, io, math
from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Pt, Inches
from pptx.enum.text import MSO_AUTO_SIZE, MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from lxml import etree as E
from deck import rect, text, action, digest
from facts import need, num
from proof import identity
from slots import within, overlap

SKIP = {"FOOTER", "HEADER", "DATE", "SLIDE_NUMBER"}
TITLES = {"TITLE", "CENTER_TITLE"}


def typ(sh):
    return sh.placeholder_format.type.name


def box(sh):
    return rect(sh)


def active(s):
    return [p for p in s.placeholders if typ(p) not in SKIP]


def title(s):
    res = [p for p in active(s) if typ(p) in TITLES]
    need(len(res) <= 1, "ambiguous title placeholders")
    return res[0] if res else None


def summary(x):
    if x.has_table:
        return [[c.text for c in r.cells] for r in x.table.rows]
    if x.has_chart:
        return [[s.name, list(s.values)] for s in x.chart.series]
    return getattr(x, "text", "")[:360]


def master_theme(m):
    for rel in m.part.rels.values():
        if rel.reltype.endswith("/theme") and not rel.is_external:
            root = E.fromstring(rel.target_part.blob)
            colors = root.find(".//{*}clrScheme")
            out = {
                "colors": {
                    E.QName(e).localname: e[0].get("lastClr") or e[0].get("val")
                    for e in colors
                    if len(e)
                }
                if colors is not None
                else {}
            }
            for name in ("majorFont", "minorFont"):
                node = root.find(".//{*}" + name)
                if node is not None:
                    out[name] = [
                        (z.get("script") or E.QName(z).localname, z.get("typeface"))
                        for z in node
                        if z.get("typeface")
                        and (z.tag.endswith("latin") or z.get("script") == "Hans")
                    ]
            return out
    return {}


def readmap(f):
    p = Presentation(f)

    def info(l):
        return [[x.placeholder_format.idx, typ(x), box(x)] for x in active(l)]

    return dict(
        file=f.name,
        theme_by_master=[master_theme(m) for m in p.slide_masters],
        latent_fields=[
            [i, x.placeholder_format.idx, typ(x)]
            for i, m in enumerate(p.slide_masters)
            for x in m.placeholders
            if typ(x) in SKIP
        ],
        fixed=[
            [i, x.name, box(x), getattr(x, "text", "")[:60]]
            for i, m in enumerate(p.slide_masters)
            for x in m.shapes
            if not x.is_placeholder
        ],
        fixed_by_layout=[
            [i, j, x.name, box(x), getattr(x, "text", "")[:60]]
            for i, m in enumerate(p.slide_masters)
            for j, l in enumerate(m.slide_layouts)
            for x in l.shapes
            if not x.is_placeholder
        ],
        size=[round(n / 914400, 3) for n in (p.slide_width, p.slide_height)],
        layouts=[
            [i, j, l.name, info(l)]
            for i, m in enumerate(p.slide_masters)
            for j, l in enumerate(m.slide_layouts)
        ],
        slides=[
            dict(
                page=i,
                layout=s.slide_layout.name,
                objects=[
                    [
                        x.shape_id,
                        x.name,
                        box(x),
                        summary(x),
                        x.placeholder_format.idx if x.is_placeholder else None,
                    ]
                    for x in s.shapes
                ],
                notes=s.notes_slide.notes_text_frame.text[:230]
                if s.has_notes_slide and s.notes_slide.notes_text_frame is not None
                else "",
            )
            for i, s in enumerate(p.slides, 1)
        ],
    )


def choose(prs, pg):
    key = pg["layout"]
    ls = [
        l
        for i, m in enumerate(prs.slide_masters)
        for j, l in enumerate(m.slide_layouts)
        if i == pg.get("master", i)
        and (l.name == key or (type(key) == int and key == j))
    ]
    need(
        len(ls) == 1,
        "missing/ambiguous layout "
        + str(key)
        + "; use master and layout indices from scan",
    )
    return ls[0]


def fit_image(src, it):
    path = src / it["file"]
    if "page" in it:
        import fitz

        with fitz.open(path) as d:
            need(1 <= it["page"] <= len(d), "source page out of range")
            p = d[it["page"] - 1]
            if "image" in it:
                i = it["image"]
                entries = p.get_image_info(xrefs=True)
                need(
                    0 <= i < len(entries) and entries[i]["xref"] > 0,
                    "unavailable image; use clip",
                )
                xref = entries[i]["xref"]
                bs = d.extract_image(xref)["image"]
            else:
                clip = fitz.Rect(it["clip"])
                need(
                    not clip.is_empty and p.rect.contains(clip),
                    "invalid PDF clip in pt",
                )
                bs = p.get_pixmap(
                    clip=clip, matrix=fitz.Matrix(3, 3), alpha=False
                ).tobytes("png")
    else:
        bs = path.read_bytes()
    with Image.open(io.BytesIO(bs)) as im:
        return bs, im.width / im.height


def replace_ph(s, old, new):
    # Link a populated graphic or picture to the original layout idx; keep shape ID.
    nv = new._element.xpath("./*/p:nvPr")[0]
    nv.append(copy.deepcopy(old._element.xpath("./*/p:nvPr/p:ph")[0]))
    node = new._element
    node.xpath(".//p:cNvPr")[0].set("id", str(old.shape_id))
    old._element.getparent().replace(old._element, node)


def settext(sh, body, pt, options=None):
    frame = sh.text_frame
    options = options or {}
    if isinstance(body, list):
        body = "\n".join(body)
    need(isinstance(body, str) and body.strip(), "text item must be a nonempty string")
    text(frame, body, pt)
    if options.get("valign") in ("top", "middle", "bottom"):
        frame.vertical_anchor = {
            "top": MSO_ANCHOR.TOP,
            "middle": MSO_ANCHOR.MIDDLE,
            "bottom": MSO_ANCHOR.BOTTOM,
        }[options["valign"]]
    for par in frame.paragraphs:
        if "after_pt" in options:
            par.space_after = Pt(options["after_pt"])
        if "spacing" in options:
            par.line_spacing = float(options["spacing"])
        if options.get("bullets") is False:
            pp = par._p.get_or_add_pPr()
            for q in list(pp):
                if E.QName(q).localname.startswith("bu"):
                    pp.remove(q)
            pp.set("marL", "0")
            pp.set("indent", "0")
            pp.insert_element_before(
                E.Element(qn("a:buNone")), "a:tabLst", "a:defRPr", "a:extLst"
            )
    frame.auto_size = MSO_AUTO_SIZE.NONE
    if pt:
        for p in frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(pt)


def items_for(pg):
    rows = pg.get("items", [])
    if isinstance(rows, str):
        rows = [rows]
    return [dict(text=x) if isinstance(x, str) else copy.deepcopy(x) for x in rows]


def notes(pg):
    src = pg["source"]
    return (
        (pg.get("timing") or "用时 " + str(pg["seconds"]) + " 秒")
        + "\n"
        + pg["notes"].strip()
        + "\n来源："
        + ("；".join(map(str, src)) if isinstance(src, list) else src)
    )


def compile_plan(src, cfg, out):
    f = src / cfg["template"]
    prs = Presentation(f)
    whole = [0, 0, prs.slide_width / 914400, prs.slide_height / 914400]
    pages = cfg["pages"]
    need(pages and len(pages) == cfg.get("count", len(pages)), "page count")
    need(
        all(
            type(p.get("seconds")) == int
            and p["seconds"] > 0
            and all(p.get(k) for k in ["notes", "title", "source"])
            for p in pages
        ),
        "provide title, notes, source and positive integer seconds for every page",
    )
    need(
        sum(p["seconds"] for p in pages) <= cfg.get("budget_s", math.inf), "time budget"
    )
    mode = cfg.get("mode", "fill" if len(prs.slides) else "compose")
    if mode == "compose":
        need(
            not len(prs.slides) or cfg.get("replace_examples") is True,
            "inspect example slides before setting replace_examples",
        )
        for e in list(prs.slides._sldIdLst):
            prs.part.drop_rel(e.rId)
            prs.slides._sldIdLst.remove(e)
    else:
        need(
            mode == "fill" and len(prs.slides) == len(pages),
            "fill maps every template slide in sequence",
        )
    plan = []
    for n, pg in enumerate(pages, 1):
        s = (
            prs.slides.add_slide(choose(prs, pg))
            if mode == "compose"
            else prs.slides[n - 1]
        )
        l = s.slide_layout
        if "layout" in pg:
            need(choose(prs, pg).part is l.part, "template order mismatch")
        head = title(s)
        need(
            head is not None or "title_box" in pg,
            "no title placeholder; specify title_box explicitly",
        )
        if head is None:
            head = s.shapes.add_textbox(*(Inches(x) for x in pg["title_box"]))
        settext(head, pg["title"], pg.get("title_pt", cfg.get("title_pt")))
        s.notes_slide.notes_text_frame.text = notes(pg)
        safe = pg.get("frame", cfg.get("frame"))
        if safe:
            need(
                len(safe) == 4 and within(safe, whole),
                f"page {n} invalid content frame",
            )
        extras = [x for x in active(s) if typ(x) not in TITLES]
        keep = pg.get("keep_ids", cfg.get("keep_ids", []))
        original = {x.shape_id: x for x in s.shapes if x.shape_id != head.shape_id}
        for replacement in pg.get("replace", []):
            sh = original[replacement["id"]]
            need(
                sh.has_text_frame
                and sh.text == replacement["before"]
                and replacement["before"],
                "check template anchor text",
            )
            runs = [r for par in sh.text_frame.paragraphs for r in par.runs if r.text]
            need(
                len(runs) == 1 and runs[0].text == replacement["before"],
                "multi-run anchor: use revise.py",
            )
            runs[0].text = replacement["text"]
            if "pt" in replacement:
                runs[0].font.size = Pt(replacement["pt"])
        changed = {x["id"] for x in pg.get("replace", [])}
        need(not changed.intersection(keep), "protected object listed for replacement")
        items = items_for(pg)
        # A single-content master can hold two exhibits without changing the template.
        free = [
            o for o in extras if o.shape_id not in keep and o.shape_id not in changed
        ]
        loose = [z for z in items if "box" not in z]
        if (
            len(free) == 1
            and typ(free[0]) == "OBJECT"
            and len(loose) == 2
            and not pg.get("no_split")
        ):
            old = free[0]
            idx = old.placeholder_format.idx
            need(
                all(t.get("idx", idx) == idx for t in loose),
                "split requires one actual OBJECT index",
            )
            b = box(old)
            need(None not in b, "missing slot geometry")
            left, top, wide, high = b
            share = pg.get("split", 0.60 if "cells" in loose[0] else 0.54)
            need(0.15 < share < 0.85, "split ratio outside (0.15,0.85)")
            gap = pg.get("gap", 0.22)
            if pg.get("stack"):
                h1 = (high - gap) * share
                b1 = [left, top, wide, h1]
                b2 = [left, top + h1 + gap, wide, high - h1 - gap]
            else:
                w1 = (wide - gap) * share
                b1 = [left, top, w1, high]
                b2 = [left + w1 + gap, top, wide - w1 - gap, high]
            need(
                within(b1, b) and within(b2, b) and not overlap(b1, b2),
                "invalid subdivision",
            )
            # First item inherits the real slot id. Second is an explicit companion.
            loose[0]["idx"] = idx
            loose[0]["_sub"] = b1
            loose[1].pop("idx", None)
            loose[1].update(box=b2, _companion=idx)
        if pg.get("footer", cfg.get("footer")):
            ft = copy.deepcopy(pg.get("footer") or cfg.get("footer"))
            ft.setdefault("pt", 11)
            ft.setdefault("bullets", False)
            ft.setdefault("text", "来源：" + str(pg["source"]))
            ft["_footer"] = True
            items.append(ft)
        n_auto = sum(1 for z in items if "box" not in z)
        if safe and n_auto and not free and pg.get("stack") and n_auto == 2:
            x0, y0, ww, hh = safe
            gap = pg.get("gap", 0.22)
            h1 = (hh - gap) * pg.get("split", 0.54)
            loose[0]["box"] = [x0, y0, ww, h1]
            loose[1]["box"] = [x0, y0 + h1 + gap, ww, hh - h1 - gap]
            n_auto = 0
        next_auto = 0
        slots = []
        occupied = []
        used = set(changed) | set(keep)

        def register(sh, it, b, anchor, kind):
            need(
                None not in b and within(b, whole),
                f"page {n} {kind} outside canvas {b}",
            )
            for other in occupied + pg.get("reserved", cfg.get("reserved", [])):
                need(
                    not overlap(b, other),
                    f"page {n} {kind} box collision {b} with {other}. Reflow in plan; preserve minimum pt.",
                )
            occupied.append(b)
            slots.append(
                dict(
                    id=sh.shape_id,
                    idx=sh.placeholder_format.idx if sh.is_placeholder else None,
                    kind=kind,
                    box=b,
                    anchor=anchor,
                    spec=it,
                )
            )

        register(head, {"text": pg["title"]}, box(head), box(head), "title")
        for j, it in enumerate(items):
            keys = [k for k in ["text", "series", "xy", "cells", "file"] if k in it]
            need(len(keys) == 1, "each item needs one of text/series/xy/cells/file")
            k = keys[0]
            kind = {
                "series": "chart",
                "xy": "chart",
                "cells": "table",
                "text": "text",
                "file": "picture",
            }[k]
            old = None
            if "box" in it:
                need("idx" not in it, "use either box or idx")
                b = it["box"]
                if safe and not it.get("_footer"):
                    need(within(b, safe), "outside specified frame")
            elif any(x.shape_id not in used for x in extras) or "idx" in it:
                candidates = [
                    x
                    for x in extras
                    if x.shape_id not in used
                    and ("idx" not in it or it["idx"] == x.placeholder_format.idx)
                ]
                allowed = {
                    "chart": ["CHART", "OBJECT"],
                    "picture": ["PICTURE", "OBJECT"],
                    "table": ["TABLE", "OBJECT"],
                    "text": ["BODY", "OBJECT", "SUBTITLE"],
                }[kind]
                candidates = [x for x in candidates if typ(x) in allowed]
                need(
                    bool(candidates),
                    f"page {n} lacks {kind} slot; specify box or another layout",
                )
                old = min(
                    candidates,
                    key=lambda x: (
                        box(x)[0] or 0,
                        box(x)[1] or 0,
                        x.placeholder_format.idx,
                    ),
                )
                used.add(old.shape_id)
                b = box(old)
                if "_sub" in it:
                    need(within(it["_sub"], b), "split box outside slot")
                    b = it["_sub"]
                    old.left, old.top, old.width, old.height = [Inches(q) for q in b]
            else:
                need(
                    safe and n_auto <= 2,
                    f"page {n} specify frame or explicit boxes for title-only layout",
                )
                b = list(safe)
                if n_auto == 2:
                    width = (safe[2] - 0.3) * pg.get("split", 0.59)
                    if next_auto == 0:
                        b[2] = width
                    else:
                        b[0] += width + 0.3
                        b[2] -= width + 0.3
                next_auto += 1
            need(
                len(b) == 4 and None not in b and within(b, whole),
                f"page {n} invalid box {b}",
            )
            x, y, w, h = b
            vals = [Inches(v) for v in b]
            nm = it.get("name", f"{kind}-{n}-{j + 1}")
            if kind == "text":
                if isinstance(it["text"], str) and any(
                    line.lstrip().startswith(("•", "●"))
                    for line in it["text"].splitlines()
                ):
                    it.setdefault("bullets", False)
                sh = old if old is not None else s.shapes.add_textbox(*vals)
                if isinstance(it["text"], list):
                    it["text"] = "\n".join(it["text"])
                settext(sh, it["text"], it.get("pt", cfg.get("body_pt", 22)), it)
                if old is None:
                    sh.name = nm
            else:
                if kind == "picture":
                    bs, ratio = fit_image(src, it)
                    ww = min(w, h * ratio)
                    hh = ww / ratio
                    sh = s.shapes.add_picture(
                        io.BytesIO(bs),
                        *(
                            Inches(v)
                            for v in (x + (w - ww) / 2, y + (h - hh) / 2, ww, hh)
                        ),
                    )
                    sh.name = nm
                    it["image_hash"] = digest(bs)
                    if it.get("alt"):
                        sh._element.xpath(".//p:cNvPr")[0].set("descr", it["alt"])
                else:
                    it.setdefault("pt", 16 if kind == "table" else 14)
                    action(s, dict(it, op=kind, name=nm, box=b), src)
                    sh = s.shapes[-1]
                    if kind == "chart":
                        ch = sh.chart
                        if (
                            it.get("kind", "COLUMN_CLUSTERED")
                            in ("COLUMN_CLUSTERED", "BAR_CLUSTERED")
                            and "xy" not in it
                        ):
                            vals = [
                                float(num(q))
                                for series in it["series"].values()
                                for q in series
                            ]
                            if min(vals) < 0:
                                from pptx.enum.chart import XL_TICK_LABEL_POSITION

                                ch.category_axis.tick_label_position = (
                                    XL_TICK_LABEL_POSITION.LOW
                                )
                                for series in ch.series:
                                    series.invert_if_negative = False
                                if max(vals) <= 0 and "max" not in it:
                                    it["max"] = 0
                                it["signed_label_guard"] = True
                                if (
                                    it.get("kind", "COLUMN_CLUSTERED")
                                    == "COLUMN_CLUSTERED"
                                ):
                                    ch.category_axis.tick_labels.offset = 260
                                    ch.plots[0].gap_width = 85
                        if "title" not in it:
                            ch.has_title = False
                        if (
                            len(it.get("series", {})) == 1
                            and it.get("vary_colors") is not True
                            and it.get("kind", "COLUMN_CLUSTERED")
                            in ("COLUMN_CLUSTERED", "BAR_CLUSTERED")
                        ):
                            ch.plots[0].vary_by_categories = False
                        if (
                            len(it.get("series", {})) == 1
                            and it.get("kind", "COLUMN_CLUSTERED")
                            in ("COLUMN_CLUSTERED", "BAR_CLUSTERED")
                            and len(it["categories"]) <= 8
                        ):
                            it.setdefault("labels", True)
                            it.setdefault("format", "General")
                        if (
                            "xy" not in it
                            and it.get("kind", "COLUMN_CLUSTERED")
                            in ("COLUMN_CLUSTERED", "BAR_CLUSTERED")
                            and "min" not in it
                        ):
                            if (
                                min(
                                    float(v)
                                    for series in it["series"].values()
                                    for v in series
                                )
                                >= 0
                            ):
                                it["min"] = 0
                        if "title" in it:
                            ch.has_title = bool(it["title"])
                            if ch.has_title:
                                ch.chart_title.text_frame.text = it["title"]
                        for ax in (ch.category_axis, ch.value_axis):
                            ax.tick_labels.font.size = Pt(it["pt"])
                            if ax.has_title:
                                for p in ax.axis_title.text_frame.paragraphs:
                                    p.font.size = Pt(it["pt"])
                        if ch.has_legend:
                            ch.legend.font.size = Pt(it["pt"])
                        if "min" in it:
                            ch.value_axis.minimum_scale = it["min"]
                        if "max" in it:
                            ch.value_axis.maximum_scale = it["max"]
                        if it.get("labels"):
                            ch.plots[0].has_data_labels = True
                            dl = ch.plots[0].data_labels
                            dl.show_value = True
                            dl.font.size = Pt(it["pt"])
                            dl.number_format = it.get("format", "0.##")
                    else:
                        t = sh.table
                        if "widths" not in it and len(it["cells"][0]) > 1:
                            import unicodedata

                            def em(v):
                                return max(
                                    [
                                        sum(
                                            1
                                            if unicodedata.east_asian_width(t)
                                            in ("W", "F")
                                            else 0.58
                                            for t in line
                                        )
                                        for line in str(v).splitlines()
                                    ]
                                    + [1]
                                )

                            loads = [
                                max(em(v) for v in col) for col in zip(*it["cells"])
                            ]
                            it["widths"] = [
                                max(3.3, min(14, (v + 1.4) ** 0.92)) for v in loads
                            ]
                        if "widths" in it:
                            ws = it["widths"]
                            need(
                                len(ws) == len(t.columns) and min(ws) > 0,
                                "column widths",
                            )
                            for c, v in zip(t.columns, ws):
                                c.width = round(vals[2] * v / sum(ws))
                        for i, row in enumerate(t.rows):
                            for a, cell in enumerate(row.cells):
                                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                                cell.margin_left = cell.margin_right = Inches(0.065)
                                for par in cell.text_frame.paragraphs:
                                    par.alignment = (
                                        PP_ALIGN.CENTER
                                        if not i or not a
                                        else PP_ALIGN.RIGHT
                                    )
                if old is not None:
                    replace_ph(s, old, sh)
                    sh = s.placeholders[old.placeholder_format.idx]
            if it.get("_footer"):
                it["is_footer"] = True
            register(sh, it, box(sh), b, kind)
        remaining = [
            (k, o)
            for k, o in original.items()
            if k not in used
            and k not in changed
            and k not in keep
            and (
                getattr(o, "text", "").strip()
                or o.has_chart
                or o.has_table
                or o._element.tag == qn("p:pic")
            )
        ]
        need(
            not remaining,
            f"page {n} unmapped template content: {[(k, o.name) for k, o in remaining]}; inspect, use replace or keep_ids",
        )
        for k in sorted(changed):
            sh = original[k]
            register(sh, {"text": sh.text}, box(sh), box(sh), "text")
        for k in keep:
            need(k in original, "unknown protected id")
        plan.append(
            dict(
                page=n,
                layout=l.name,
                identity=identity(l),
                slots=slots,
                notes=notes(pg),
                source=pg["source"],
                seconds=pg["seconds"],
                claim=pg.get("claim", pg["title"]),
                slide_id=s.slide_id,
                protected={
                    k: digest(E.tostring(original[k]._element, method="c14n"))
                    for k in keep
                },
            )
        )
    prs.save(out)
    return plan
