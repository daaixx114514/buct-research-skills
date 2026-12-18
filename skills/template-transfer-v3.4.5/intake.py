"""Inspect editable template integrity and create a concise, case-local intake kit."""

from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from pptx import Presentation
from contract import save, load
from deck import rect
from layout import active, typ, readmap
from captions import figure_map
from facts import need, digest
from PIL import Image
import re, io, json
import fitz


def integrity(src):
    warnings = []
    with ZipFile(src) as pkg:
        need(
            pkg.testzip() is None and len(set(pkg.namelist())) == len(pkg.namelist()),
            "corrupt or ambiguous template package",
        )
        for key in pkg.namelist():
            if not re.fullmatch(
                r"ppt/(?:slideLayouts/slideLayout|slides/slide|slideMasters/slideMaster)\d+\.xml",
                key,
            ):
                continue
            root = E.fromstring(pkg.read(key))
            ids = set()
            idx = set()
            for node in root.findall(".//{*}cNvPr"):
                ident = node.get("id")
                if ident in ids:
                    warnings.append([key, ident, "duplicate shape id"])
                ids.add(ident)
            for node in root.findall(".//{*}nvSpPr"):
                c = node.find("{*}cNvPr")
                ident = c.get("id") if c is not None else None
                if node.find("{*}cNvSpPr") is None:
                    warnings.append([key, ident, "missing p:cNvSpPr"])
                ph = node.find("{*}nvPr/{*}ph")
                if ph is not None:
                    j = ph.get("idx", "0")
                    if j in idx:
                        warnings.append([key, ident, "duplicate placeholder idx " + j])
                    idx.add(j)
    return warnings


def suggest(doc, mapping, case, text):
    layouts = mapping["layouts"]
    pages = []
    fill = len(doc.slides) > 0 and len(doc.slides) == case.get(
        "slide_count", len(doc.slides)
    )
    if fill:
        pages = [s.slide_layout.name for s in doc.slides]
    elif case.get("layout_sequence"):
        pages = case["layout_sequence"]
    elif isinstance(case.get("slide_count"), int) and 0 < case["slide_count"] <= 200:
        pages = [None] * case["slide_count"]
    return dict(
        template=mapping["file"],
        mode="fill" if fill else "compose",
        pages=[
            dict(layout=x, title="", source="", seconds=None, notes="", items=[])
            for x in pages
        ],
    )


def brief(src, work):
    import evidence

    src = src.resolve()
    work = work.resolve()
    need(
        src.is_dir() and not work.is_relative_to(src),
        "work must be separate from input",
    )
    work.mkdir(parents=True, exist_ok=True)
    case = load(src / "case.json") if (src / "case.json").exists() else {}
    text = (
        (src / "task.md").read_text(encoding="utf-8-sig")
        if (src / "task.md").exists()
        else ""
    )
    print(
        "Input files:",
        [f.relative_to(src).as_posix() for f in sorted(src.rglob("*")) if f.is_file()],
    )
    print(
        "Original requested fields:",
        json.dumps(case.get("output_contract", {}), ensure_ascii=False)[:2200],
    )
    for f in sorted(src.rglob("*.pptx")):
        data = readmap(f)
        data["file"] = f.relative_to(src).as_posix()
        pres = Presentation(f)
        issues = integrity(f)
        data["package_warnings"] = issues
        tag = "deck-" + digest(f)[:8]
        save(work / (tag + ".json"), data)
        draft = suggest(pres, data, case, text)
        save(work / (tag + "-skeleton.json"), draft)
        print(
            data["file"],
            data["size"],
            "in.",
            len(data["slides"]),
            "actual pages;",
            tag + ".json",
        )
        if issues:
            print(
                "Input warning! Preserve originals. Check these template components before exporting:",
                issues[:14],
            )
        print(
            "Master typography and colors:",
            json.dumps(data["theme_by_master"], ensure_ascii=False)[:800],
        )
        print(
            "Fixed graphics [master, name, inch box, text]:",
            json.dumps(data["fixed"], ensure_ascii=False)[:1300],
        )
        print(
            "Fixed layout text and artwork:",
            json.dumps(data["fixed_by_layout"], ensure_ascii=False)[:1200],
        )
        for m, j, name, ph in data["layouts"]:
            print(
                "layout",
                m,
                j,
                name,
                ",".join(f"{idx}={kind} {bb}" for idx, kind, bb in ph),
            )
        if data["slides"]:
            print(
                "Actual slide objects [id,name,box,content,placeholder idx]:",
                json.dumps(data["slides"], ensure_ascii=False)[:3000],
            )
        print(
            "Incomplete skeleton:",
            tag
            + "-skeleton.json. Use ONLY the intended template. Check all layout choices.",
        )
    for f in sorted(src.rglob("*")):
        if f.suffix.lower() in (".csv", ".tsv") and f.stat().st_size < 14000:
            try:
                print(f.name, "header is line 1")
                for n, v in enumerate(
                    f.read_text(encoding="utf-8-sig").splitlines(), 1
                ):
                    print(n, v)
            except UnicodeError:
                print("check table encoding")
    evidence.reference_index(src)
    for name, refs in figure_map(src).items():
        with fitz.open(src / name) as doc:
            folder = work / ("paper-" + digest(src / name)[:8])
            folder.mkdir(exist_ok=True)
            for i, pg in enumerate(doc, 1):
                (folder / f"p{i:03d}.txt").write_text(pg.get_text(), encoding="utf8")
            print(name, "Page text files:", folder, "(p001.txt, p002.txt, ...).")
            for item in refs:
                i = item["page"]
                near = item["image_candidates"]
                files = []
                if len(near) == 1:
                    j = near[0]
                    meta = doc[i - 1].get_image_info(xrefs=True)[j]
                    if meta["xref"] and meta["width"] * meta["height"] <= 30000000:
                        dst = folder / f"p{i:03d}-img{j}.png"
                        try:
                            with Image.open(
                                io.BytesIO(doc.extract_image(meta["xref"])["image"])
                            ) as im:
                                im.thumbnail((1400, 1050))
                                im.convert("RGB").save(dst)
                            files.append(dst.name)
                        except (ValueError, OSError):
                            pass
                print(
                    "Caption",
                    item["figure"],
                    "physical page",
                    i,
                    "image indices",
                    near,
                    "inspect",
                    files,
                    item["caption"][:120],
                )
    print(
        "Next: produce plan.json from the raw evidence and run adapt.py run INPUT PLAN OUTPUT. Use refs with page:1 or lines:[2,4]. For a picture, put reading under that item. A real, verifiable first draft is the priority."
    )
