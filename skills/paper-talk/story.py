"""Independent paper → slide → export checks. No model or network access."""

import math
import platform
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import fitz
import pptx
from contract import load, save
from bindings import contains, canonical, words, check_slide, boxes, compare_render
from deck import digest, inspect, pdfcheck
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as ST


def need(test, message):
    if not test:
        raise ValueError(message)


def compact(s):
    return "".join(unicodedata.normalize("NFC", s).replace("\u00ad", "").split())


def evidence(plan, dest, prepare):
    cfg = load(plan)
    root = plan.parent
    assets = dest / "assets" / "figures"
    if prepare:
        assets.mkdir(parents=True, exist_ok=True)
    bound = {spec[0] for p in cfg["slides"] for spec in p.get("proof", {}).get("data", {}).values()}
    records = {}
    docs = {}
    blocks = {}
    try:
        for tag, info in cfg["papers"].items():
            path = root / info["file"]
            need(digest(path.read_bytes()) == info["sha256"], "Changed paper " + tag)
            docs[tag] = fitz.open(path)
        for key, ref in cfg["evidence"].items():
            need(re.fullmatch("[A-Za-z0-9_-]+", key), "Use a short asset ID")
            d = docs[ref["paper"]]
            n = ref["page"]
            need(1 <= n <= len(d), f"{key}: page")
            page = d[n - 1]
            quote = canonical(ref["quote"])
            loc = (ref["paper"], n)
            if loc not in blocks:
                blocks[loc] = page.get_text("blocks")
            hits = [
                b
                for b in blocks[loc]
                if b[6] == 0 and contains(b[4], quote) and ("block" not in ref or b[5] == ref["block"])
            ]
            need(
                quote and len(hits) == 1 and canonical(hits[0][4]).count(quote) == 1,
                f"{key}: missing or ambiguous quotation, inspect PDF p.{n}",
            )
            need(ref["kind"].strip(), f"{key}: mark source type")
            hit = hits[0]
            item = {
                **ref,
                "block": hit[5],
                "locator": list(hit[:4]),
                "source_sha256": cfg["papers"][ref["paper"]]["sha256"],
            }
            if key in bound:
                item["words"] = words(page, hit[5])
            if "crop" in ref:
                r = fitz.Rect(ref["crop"])
                need(not r.is_empty and page.rect.contains(r), key + " invalid crop")
                need(
                    ref.get("label") and ref.get("preserve"),
                    key + " missing figure ID or inspection targets",
                )
                pix = page.get_pixmap(clip=r, matrix=fitz.Matrix(4, 4), alpha=False)
                data = pix.tobytes("png")
                if prepare:
                    (assets / (key + ".png")).write_bytes(data)
                item.update(sha256=digest(data), pixels=[pix.width, pix.height])
            records[key] = item
    finally:
        for d in docs.values():
            d.close()
    if prepare:
        save(dest / "sources.json", records)
    return cfg, records


def walk(shapes):
    for shape in shapes:
        if shape.shape_type == ST.GROUP:
            yield from walk(shape.shapes)
        else:
            yield shape


def positions(pdf, slides, size, warnings):
    """Compare a rendered page to original top-level panel placement in normalized page coordinates."""
    checks = []
    with fitz.open(pdf) as d:
        for page, item in zip(d, slides, strict=True):
            width, height = page.rect.width, page.rect.height
            compare_render(page, item, size, warnings)
            n = page.number + 1
            if abs((width / height) / (size[0] / size[1]) - 1) > 0.005:
                warnings.append(f"PDF p.{n}: aspect ratio differs from template")
            images = [fitz.Rect(im["bbox"]) for im in page.get_image_info()]
            words = page.get_text("words")
            for panel in item["panels"]:
                x, y, w, h = panel["inches"]
                sx, sy = width * 914400 / size[0], height * 914400 / size[1]
                rect = fitz.Rect(x * sx, y * sy, (x + w) * sx, (y + h) * sy)
                px = panel["id"]
                err = min((max(abs(a - b) for a, b in zip(rect, im)) for im in images), default=None)
                crossing = [
                    a[4]
                    for a in words
                    if (fitz.Rect(a[:4]) & rect).get_area() > 0.35 * fitz.Rect(a[:4]).get_area()
                ]
                if err is None or err > 3:
                    warnings.append(f"PDF p.{n}: check position or rasterization of {px}")
                if crossing:
                    warnings.append(f"PDF p.{n}: check text overlapping {px}")
                checks.append(
                    {"slide": n, "id": px, "max_edge_delta_pt": err, "overlap_sample": crossing[:12]}
                )
    return checks


def verify(plan, path, dest, pdf=None):
    cfg, refs = evidence(plan, dest, False)
    source = inspect(plan.parent / cfg["template"])
    deck = inspect(path)
    prs = Presentation(path)
    needed = cfg["requirements"]
    n = needed["count"]
    need(len(prs.slides) == len(cfg["slides"]) == n and n > 0, "Slide count differs")
    need(source["dimensions_emu"] == deck["dimensions_emu"], "Slide size changed")
    used = set()
    seen = set()
    required = needed.get("sequence")
    if required is not None:
        need([p["role"] for p in cfg["slides"]] == required, "Unexpected narrative order")
    timings = 0
    results = []
    warnings = []
    for i, (s, p, meta) in enumerate(zip(prs.slides, cfg["slides"], deck["slides"]), 1):

        def check(ok, msg):
            need(ok, f"slide {i}: {msg}")

        check(
            type(p["seconds"]) in (int, float)
            and math.isfinite(p["seconds"])
            and p["seconds"] > 0
            and p["claim"].strip()
            and p["refs"],
            "missing claim, time or evidence",
        )
        timings += p["seconds"]
        check(set(p["refs"]) <= refs.keys(), "undefined source")
        used.update(p["refs"])
        check(not meta["outside"], "out of bounds " + str(meta["outside"]))
        master, layout = p["layout"]
        origin = next(x for x in source["layouts"] if x["master"] == master and x["layout"] == layout)
        for k in ["master_hash", "layout_hash", "theme_hashes"]:
            check(meta[k] == origin[k], "template mismatch " + k)
        objects = list(walk(s.shapes))
        texts = [o.text for o in objects if o.has_text_frame]
        tables = [o.table for o in objects if o.has_table]
        texts.extend(c.text for table in tables for c in table.iter_cells())
        title = s.shapes.title
        if "title_name" in p:
            title = next((o for o in objects if o.name == p["title_name"]), None)
        check(title is not None and compact(title.text) == compact(p["title"]), "wrong or missing title")
        check(compact(p["title"]) not in seen or p.get("repeat_title"), "duplicate title")
        seen.add(compact(p["title"]))
        notes = meta["notes"].strip()
        check(
            notes and compact(notes) not in {compact(x) for x in texts + ["".join(texts)]},
            "missing or copied notes",
        )
        for key in p.get("note_checks", []):
            check(contains(notes, key), "notes omit " + key)
        if "source_label" in p:
            check(any(contains(t, p["source_label"]) for t in texts), "missing visible citation")
        for key in p.get("screen", []):
            check(any(contains(t, key) for t in texts), "missing visible " + key)
        for key in cfg.get("avoid_variants", []):
            check(key not in "\n".join(texts + [notes]), "term drift " + key)
        for item in p.get("facts", []):
            ref, raw, shown = item[:3]
            check(ref in p["refs"] and contains(refs[ref]["quote"], raw), "unlocated evidence " + raw)
            check(len(item) in (3, 6), "fact needs 3 or 6 fields")

            # Compare literal numbers, preserve minus signs, avoid 3% matching 13%.
            def numerals(t):
                t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t.replace("−", "-"))
                return re.findall(r"[+-]?[0-9]+(?:\.[0-9]+)?", t)

            check(
                not (Counter(numerals(shown)) - Counter(numerals(raw))),
                "unexplained numeric change " + shown,
            )
            if len(item) == 6:
                k, row, col = item[3:]
                check(
                    compact(tables[k].cell(row, col).text) == compact(shown), "table mismatch " + shown
                )
            else:
                check(any(contains(x, shown) for x in texts), "value or unit mismatch " + shown)
        pictures = [o for o in objects if o.shape_type == ST.PICTURE]
        linked = []
        for key in p["refs"]:
            r = refs[key]
            if "crop" not in r:
                continue
            check(any(contains(t, r["label"]) for t in texts), "missing visible source " + r["label"])
            matches = [o for o in pictures if o.name == key]
            check(len(matches) == 1, "missing or duplicated panel " + key)
            o = matches[0]
            check(digest(o.image.blob) == r["sha256"], "picture/source mismatch " + key)
            check(
                not any([o.crop_left, o.crop_top, o.crop_right, o.crop_bottom, o.rotation]),
                "PowerPoint crop or rotation " + key,
            )
            check(
                abs((o.width / o.height) / (r["pixels"][0] / r["pixels"][1]) - 1) < 0.005,
                "stretched panel " + key,
            )
            linked.append(
                {
                    "id": key,
                    "shape_id": o.shape_id,
                    "inches": [round(z / 914400, 3) for z in (o.left, o.top, o.width, o.height)],
                }
            )
        check(
            Counter(x.name for x in pictures)
            == Counter([r["id"] for r in linked] + p.get("other_images", [])),
            "unmapped picture; name any non-evidence artwork",
        )
        try:
            proof = check_slide(p, refs, objects, tables, title, notes)
            boxes(s, proof)
        except (KeyError, IndexError, TypeError, ValueError, ArithmeticError) as exc:
            raise ValueError(f"slide {i}: {exc}") from exc
        chars = len(compact(notes))
        if chars > p["seconds"] * needed.get("chars_per_second", 5):
            warnings.append(f"slide {i}: rehearse {chars} characters in {p['seconds']} s")
        results.append(
            {
                "slide": i,
                "title": p["title"],
                "claim": p["claim"],
                "role": p["role"],
                "seconds": p["seconds"],
                "sources": {k: {a: b for a, b in refs[k].items() if a != "words"} for k in p["refs"]},
                "proof": proof,
                "panels": linked,
                "facts": p.get("facts", []),
                "limits": p.get("limits", ""),
                "notes": notes,
                "layout": meta["layout"],
            }
        )
    need(timings <= needed["budget_s"], "Time budget exceeded")
    need(set(needed.get("required_refs", [])) <= used, "Required evidence omitted")
    need(set(needed.get("roles", [])) <= {p["role"] for p in results}, "Missing slide role")
    need(len({compact(p["notes"]) for p in results}) == n, "Identical speaker notes across slides")
    report = {
        "pptx_sha256": deck["sha256"],
        "template_sha256": source["sha256"],
        "plan_sha256": digest(plan.read_bytes()),
        "requirements": needed,
        "seconds": timings,
        "slides": results,
        "warnings": warnings,
        "versions": {
            "python": platform.python_version(),
            "python-pptx": pptx.__version__,
            "PyMuPDF": fitz.VersionBind,
        },
    }
    if pdf:
        pdfcheck(path, pdf, dest / "rendered")
        review = load(dest / "rendered" / "render-review.json")
        report["pdf_sha256"] = review["pdf_sha256"]
        report["render_positions"] = positions(pdf, results, deck["dimensions_emu"], warnings)
        for page in review["pages"]:
            num = page["page"]
            need(
                page["image_count"] >= len(results[num - 1]["panels"]),
                f"PDF page {num}: inspect missing or flattened figures",
            )
            need(
                not page["replacement_char"] and not page["check_missing_image"],
                f"PDF page {num}: missing content",
            )
            need(
                compact(results[num - 1]["title"]) in compact(page["text"]),
                f"PDF page {num}: title missing",
            )
            for hint in page.get("layout_review", []):
                warnings.append(f"PDF p.{num}: {hint}")
            if page["missing_or_reflowed"]:
                warnings.append(
                    f"PDF p.{num}: check extraction order / visible text in render-review.json"
                )
    else:
        warnings.append("No rendered PDF checked")
    save(dest / "evidence-map.json", report)
    print(
        f"{n} slides, {timings} seconds, {len(used)} references, {sum(len(p['panels']) for p in results)} panels",
        warnings,
    )
    return report


def summary(report_path, dest):
    report = load(report_path)
    need(dest.resolve() != report_path.resolve() and dest.suffix == ".md", "Use a new Markdown file")
    lines = ["# 逐页证据与讲稿", "",
             f"共 {len(report['slides'])} 页，计划 {report['seconds']} 秒。",
             "", "演示文件 SHA-256 " + report["pptx_sha256"]]
    if "pdf_sha256" in report:
        lines.extend(["", "导出文件 SHA-256 " + report["pdf_sha256"]])
    if report["warnings"]:
        lines.extend(["", "## 待核对事项", ""])
        lines.extend("- " + item for item in report["warnings"])
    for p in report["slides"]:
        lines.extend(["", f"## {p['slide']}　{p['title']}（{p['seconds']} 秒）", "", p["claim"], ""])
        for key, r in p["sources"].items():
            lines.append(f"- {key} · {r['paper']} PDF 第 {r['page']} 页，块 {r['block']} · " +
                         " ".join(x for x in [r.get("label"), r["kind"], r.get("preserve")] if x))
        proof = p.get("proof", {})
        data = proof.get("quantities", {})
        for key, d in data.items():
            if "source" in d:
                origin = f"{d['source']} 第 {d['index']} 号词（从零计）"
            else:
                origin = f"{d['operation']}({d['left']}, {d['right']})"
            lines.append(f"- {key} = {d['value']} {d['unit']} · {origin}")
        for r in proof.get("readings", {}).values():
            lines.append(f"- {r['source']} 读图或释义 · {r['value']} · {r['basis']}")
        if p.get("limits"):
            lines.extend(["", p["limits"]])
        lines.extend(["", "**讲稿**", "", p["notes"]])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines) + "\n", encoding="utf8")



if __name__ == "__main__":
    op, *args = sys.argv[1:]
    if op == "summary":
        summary(*map(Path, args))
    elif op == "words":
        file, num, block = args
        with fitz.open(file) as doc:
            for i, word in enumerate(words(doc[int(num) - 1], int(block))):
                print(i, repr(word["word"]), [round(x, 1) for x in word["bbox"]])
    elif op == "prepare":
        evidence(*map(Path, args), True)
    elif op == "verify":
        verify(*map(Path, args))
    else:
        raise SystemExit("summary MAP NOTES.md | words PDF PAGE BLOCK | prepare PLAN OUT | verify PLAN DECK OUT [PDF]")
