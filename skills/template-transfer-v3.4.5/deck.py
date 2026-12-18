"""Inspect, populate and audit a real PowerPoint package. Indices are explicit."""

from pathlib import Path
from zipfile import ZipFile
import hashlib, sys, shutil, subprocess, tempfile, os, re
from contract import load, save
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.chart.data import CategoryChartData, XyChartData
from facts import expand, resolve, num, need
from pptx.enum.chart import XL_CHART_TYPE
from lxml import etree as ET


def digest(b):
    return hashlib.sha256(b).hexdigest()


def xmlhash(part):
    return digest(ET.tostring(ET.fromstring(part.blob), method="c14n"))


def themehash(master):
    return sorted(
        digest(r.target_part.blob)
        for r in master.part.rels.values()
        if r.reltype.endswith("/theme") and not r.is_external
    )


def rect(s):
    vals = [s.left, s.top, s.width, s.height]
    return [round(v / 914400, 5) if v is not None else None for v in vals]


def shape(s):
    info = dict(id=s.shape_id, name=s.name, type=str(s.shape_type), inches=rect(s))
    if s.is_placeholder:
        info.update(idx=s.placeholder_format.idx, kind=str(s.placeholder_format.type))
    if s.has_text_frame:
        info["text"] = s.text
    if s.has_table:
        info["cells"] = [[c.text for c in row.cells] for row in s.table.rows]
    if s.has_chart:
        info["chart_hash"] = xmlhash(s.chart.part)
        tree = ET.fromstring(s.chart.part.blob)
        ns = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
        info["axis_titles"] = [
            "".join(
                t.xpath(
                    ".//a:t/text()",
                    namespaces={
                        "a": "http://schemas.openxmlformats.org/drawingml/2006/main"
                    },
                )
            )
            for t in tree.xpath(
                ".//c:valAx/c:title|.//c:catAx/c:title|.//c:dateAx/c:title",
                namespaces=ns,
            )
        ]
        info["cache"] = [
            {
                k: [
                    (p.get("idx"), p.findtext("c:v", namespaces=ns))
                    for p in ser.findall("c:" + k + "//c:pt", ns)
                ]
                for k in ("cat", "val", "xVal", "yVal", "bubbleSize")
            }
            for ser in tree.findall(".//c:ser", ns)
        ]
        try:
            info["series"] = [
                dict(name=str(a.name), values=list(a.values)) for a in s.chart.series
            ]
        except (ValueError, AttributeError, TypeError, IndexError):
            info["inspect_chart_xml"] = True
    if s.shape_type == MSO_SHAPE_TYPE.PICTURE:
        info["picture_sha256"] = digest(s.image.blob)
    if s.shape_type == MSO_SHAPE_TYPE.GROUP:
        info["children"] = [shape(a) for a in s.shapes]
    return info


def inspect(path):
    prs = Presentation(path)
    slides = []
    layouts = []
    for i, master in enumerate(prs.slide_masters):
        for j, layout in enumerate(master.slide_layouts):
            layouts.append(
                dict(
                    master=i,
                    layout=j,
                    name=layout.name,
                    part=str(layout.part.partname),
                    master_hash=xmlhash(master.part),
                    layout_hash=xmlhash(layout.part),
                    theme_hashes=themehash(master),
                    placeholders=[shape(x) for x in layout.placeholders],
                )
            )
    for i, s in enumerate(prs.slides, 1):
        notes = s.notes_slide.notes_text_frame if s.has_notes_slide else None
        items = [shape(x) for x in s.shapes]
        outside = []
        for x in items:
            a, b, w, h = x["inches"]
            if None not in (a, b, w, h) and (
                min(a, b) < -0.002
                or a + w > prs.slide_width / 914400 + 0.002
                or b + h > prs.slide_height / 914400 + 0.002
            ):
                outside.append(x["id"])
        slides.append(
            dict(
                page=i,
                slide_id=s.slide_id,
                layout=s.slide_layout.name,
                part=str(s.slide_layout.part.partname),
                layout_hash=xmlhash(s.slide_layout.part),
                master_hash=xmlhash(s.slide_layout.slide_master.part),
                theme_hashes=themehash(s.slide_layout.slide_master),
                notes=notes.text if notes is not None else "",
                objects=items,
                outside=outside,
            )
        )
    with ZipFile(path) as z:
        bad = z.testzip()
        if bad:
            raise ValueError("corrupt package " + bad)
        themes = {
            k: digest(z.read(k))
            for k in z.namelist()
            if re.fullmatch("ppt/theme/theme[0-9]+.xml", k)
        }
    return dict(
        sha256=digest(Path(path).read_bytes()),
        dimensions_emu=[prs.slide_width, prs.slide_height],
        themes=themes,
        layouts=layouts,
        slides=slides,
    )


def target(s, a):
    if "idx" in a:
        return s.placeholders[int(a["idx"])]
    found = [x for x in s.shapes if x.shape_id == a["id"]]
    if len(found) != 1:
        raise ValueError("shape not unique")
    return found[0]


def box(a, s):
    if "box" in a:
        return [Inches(v) for v in a["box"]]
    x = target(s, a)
    return x.left, x.top, x.width, x.height


def text(frame, body, pt=None):
    frame.clear()
    frame.word_wrap = True
    for i, line in enumerate(body.split("\n")):
        p = frame.add_paragraph() if i else frame.paragraphs[0]
        p.text = line
        if pt:
            p.font.size = Pt(pt)


def chartdata(a):
    if "xy" in a:
        data = XyChartData()
        for name, pairs in a["xy"].items():
            series = data.add_series(name)
            for x, y in pairs:
                series.add_data_point(float(num(x)), float(num(y)))
        return data
    need(not str(a.get("kind", "")).startswith("XY_"), "use xy for an XY chart")
    data = CategoryChartData()
    data.categories = a["categories"]
    for name, v in a["series"].items():
        if len(v) != len(a["categories"]):
            raise ValueError("category mismatch")
        data.add_series(name, [float(num(x)) if isinstance(x, str) else x for x in v])
    return data


def action(s, a, root):
    op = a["op"]
    if op == "text":
        t = target(s, a)
        if "before" in a and t.text != a["before"]:
            raise ValueError("text anchor changed")
        text(t.text_frame, a["text"], a.get("pt"))
        return
    if op == "replace":
        t = target(s, a)
        matches = [
            r for p in t.text_frame.paragraphs for r in p.runs if a["before"] in r.text
        ]
        if sum(r.text.count(a["before"]) for r in matches) != 1:
            raise ValueError("ambiguous or split run")
        r = matches[0]
        r.text = r.text.replace(a["before"], a["after"])
        return
    if op == "chart_update":
        target(s, a).chart.replace_data(chartdata(a))
        return
    if op == "cell":
        c = target(s, a).table.cell(a["row"], a["col"])
        if c.text != a["before"]:
            raise ValueError("cell anchor changed")
        text(c.text_frame, a["text"], a.get("pt"))
        return
    x, y, w, h = box(a, s)
    if op == "textbox":
        t = s.shapes.add_textbox(x, y, w, h)
        text(t.text_frame, a["text"], a.get("pt"))
    elif op == "picture":
        from PIL import Image

        path = root / a["file"]
        with Image.open(path) as im:
            scale = min(w / im.width, h / im.height)
            ww, hh = round(im.width * scale), round(im.height * scale)
        t = s.shapes.add_picture(
            str(path), x + (w - ww) // 2, y + (h - hh) // 2, ww, hh
        )
    elif op == "table":
        rows = a["cells"]
        nr = len(rows)
        nc = len(rows[0])
        if any(len(row) != nc for row in rows):
            raise ValueError("ragged table")
        t = s.shapes.add_table(nr, nc, x, y, w, h)
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                text(t.table.cell(i, j).text_frame, str(val), a.get("pt"))
    elif op == "chart":
        t = s.shapes.add_chart(
            getattr(
                XL_CHART_TYPE,
                a.get("kind", "XY_SCATTER" if "xy" in a else "COLUMN_CLUSTERED"),
            ),
            x,
            y,
            w,
            h,
            chartdata(a),
        )
        t.chart.has_legend = len(a.get("xy") or a["series"]) > 1
        if a.get("x_unit"):
            t.chart.category_axis.has_title = True
            t.chart.category_axis.axis_title.text_frame.text = a["x_unit"]
        if a.get("unit"):
            t.chart.value_axis.has_title = True
            t.chart.value_axis.axis_title.text_frame.text = a["unit"]
    else:
        raise ValueError(op)
    t.name = a["name"]
    if a.get("alt"):
        t._element.xpath(".//p:cNvPr")[0].set("descr", a["alt"])


def build(plan, out):
    cfg = load(plan)
    root = plan.parent
    facts = resolve(cfg.pop("facts", {}), root)
    cfg = expand(cfg, facts)
    source = root / cfg["base"]
    before = inspect(source)
    prs = Presentation(source)
    if out.exists() or out.with_suffix(".audit.json").exists():
        raise ValueError("use a new output path")
    if source.resolve() == out.resolve():
        raise ValueError("preserve original")
    pages = cfg["pages"]
    if (
        not pages
        or len(pages) != cfg["count"]
        or sum(p["seconds"] for p in pages) > cfg["budget_s"]
    ):
        raise ValueError("slide or time budget")
    if any(
        not p.get("sources") or not p.get("claim") or p["seconds"] <= 0 for p in pages
    ):
        raise ValueError("missing evidence or duration")
    mode = cfg["mode"]
    if mode == "compose":
        if len(prs.slides) and not cfg.get("replace_examples"):
            raise ValueError("inspect sample slides before replacement")
        for e in list(prs.slides._sldIdLst):
            prs.part.drop_rel(e.rId)
            prs.slides._sldIdLst.remove(e)
    elif mode == "edit":
        if len(prs.slides) != len(pages):
            raise ValueError("edit maps every existing page")
    else:
        raise ValueError("choose edit or compose")
    for j, p in enumerate(pages):
        if mode == "compose":
            need(
                type(p["master"]) == type(p["layout"]) == int
                and min(p["master"], p["layout"]) >= 0,
                "master/layout must be nonnegative",
            )
            layout = prs.slide_masters[p["master"]].slide_layouts[p["layout"]]
            s = prs.slides.add_slide(layout)
        else:
            s = prs.slides[j]
        for a in p.get("actions", []):
            action(s, a, root)
        if "notes" in p:
            if not p["notes"].strip():
                raise ValueError("blank notes")
            s.notes_slide.notes_text_frame.text = p["notes"]
        if cfg.get("require_notes", True) and (
            not s.has_notes_slide
            or not s.notes_slide.notes_text_frame
            or not s.notes_slide.notes_text_frame.text.strip()
        ):
            raise ValueError("no speaker notes on page " + str(j + 1))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        candidate = Path(tmp) / "candidate.pptx"
        prs.save(candidate)
        verify_candidate(candidate, before, mode, cfg, pages)
        meta = candidate.with_suffix(".audit.json")
        record = load(meta)
        record["facts"] = facts
        save(meta, record)
        os.replace(candidate, out)
        os.replace(candidate.with_suffix(".audit.json"), out.with_suffix(".audit.json"))


def verify_candidate(out, before, mode, cfg, pages):
    after = inspect(out)
    if (
        before["dimensions_emu"] != after["dimensions_emu"]
        or len(after["slides"]) != cfg["count"]
    ):
        raise ValueError("roundtrip mismatch")
    report = []
    for i, (p, result) in enumerate(zip(pages, after["slides"])):
        if mode == "compose":
            expected = next(
                r
                for r in before["layouts"]
                if [r["master"], r["layout"]] == [p["master"], p["layout"]]
            )
        else:
            expected = before["slides"][i]
        if "notes" in p and p["notes"].strip() != result["notes"].strip():
            raise ValueError("notes mismatch")
        for key in ("master_hash", "layout_hash", "theme_hashes"):
            if result[key] != expected[key]:
                raise ValueError(f"page {i + 1} {key} mismatch")
        if mode == "edit":
            untouched = set(p.get("protect_ids", []))
            if not untouched <= {a["id"] for a in before["slides"][i]["objects"]}:
                raise ValueError("unknown protected ID")
            for a in before["slides"][i]["objects"]:
                if a["id"] in untouched and a not in result["objects"]:
                    raise ValueError("protected shape changed")
        report.append(
            dict(
                page=i + 1,
                claim=p["claim"],
                sources=p["sources"],
                seconds=p["seconds"],
                limitations=p.get("limitations"),
                layout=result["layout"],
                outside=result["outside"],
                master_layout_match=True,
            )
        )
    save(
        out.with_suffix(".audit.json"),
        {
            "source_hash": before["sha256"],
            "themes_equal": [x["theme_hashes"] for x in before["layouts"]]
            == [x["theme_hashes"] for x in after["layouts"]],
            "new_theme_parts": sorted(set(after["themes"]) - set(before["themes"])),
            "pages": report,
            "reopened": after,
        },
    )


def render(deck, out):
    exe = shutil.which("libreoffice") or shutil.which("soffice")
    if not exe:
        raise RuntimeError(
            "use an installed Office renderer and run pdfcheck on its PDF"
        )
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(
            [
                exe,
                "-env:UserInstallation=" + Path(d).resolve().as_uri(),
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                d,
                str(deck.resolve()),
            ],
            check=True,
            timeout=120,
        )
        pdf = out / (deck.stem + ".pdf")
        shutil.copyfile(Path(d) / pdf.name, pdf)
    pdfcheck(deck, pdf, out)


def pdfcheck(deck, pdf, out):
    import fitz

    d = inspect(deck)
    out.mkdir(parents=True, exist_ok=True)
    pages = []
    with fitz.open(pdf) as doc:
        if len(doc) != len(d["slides"]):
            raise ValueError("PDF page count differs")
        for i, page in enumerate(doc):
            pic = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
            pic.save(str(out / f"slide-{i + 1:02}.png"))
            real = page.get_text()

            def norm(s):
                return "".join(s.split()).replace("\u00ad", "")

            def walk(objects):
                for q in objects:
                    yield q
                    yield from walk(q.get("children", []))

            items = list(walk(d["slides"][i]["objects"]))
            expected = [q["text"] for q in items if q.get("text", "").strip()]
            expected.extend(
                c for q in items for row in q.get("cells", []) for c in row if c.strip()
            )
            expected.extend(
                a[1]
                for q in items
                for series in q.get("cache", [])
                for a in series["cat"]
                if a[1]
            )
            # Test each original paragraph separately. Template bullets are separate PDF glyphs.
            missing = [
                line
                for s in expected
                for line in s.splitlines()
                if norm(line) and norm(line) not in norm(real)
            ]
            pages.append(
                dict(
                    page=i + 1,
                    fonts=sorted(set(f[3] for f in page.get_fonts())),
                    missing_or_reflowed=missing,
                    check_missing_image=any("picture_sha256" in q for q in items)
                    and not page.get_image_info(),
                    image_count=len(page.get_images()),
                    text=real,
                    replacement_char="\ufffd" in real,
                    dimensions_pt=[page.rect.width, page.rect.height],
                )
            )
    save(
        out / "render-review.json",
        dict(pdf_sha256=digest(pdf.read_bytes()), pages=pages),
    )


if __name__ == "__main__":
    cmd, *args = sys.argv[1:]
    paths = list(map(Path, args))
    if cmd == "inspect":
        save(paths[1], inspect(paths[0]))
    elif cmd == "build":
        build(*paths)
    elif cmd == "render":
        render(*paths)
    elif cmd == "pdfcheck":
        pdfcheck(*paths)
    else:
        raise ValueError(
            "inspect deck inventory | build plan deck | render deck out | pdfcheck deck pdf out"
        )
