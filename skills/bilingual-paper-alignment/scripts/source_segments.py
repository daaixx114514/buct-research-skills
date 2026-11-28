from pathlib import Path
import re


def source_rows(path):
    """Recover addressable source units before the translator fills target text."""
    if path.suffix.lower() == ".pdf":
        return pdf_rows(path)
    text = path.read_text(encoding="utf-8-sig")
    rows = []
    for m in re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\s*\Z)", text):
        start = text.count("\n", 0, m.start()) + 1
        rows.append({"text": m[0], "source_locator": {
            "source": path.name, "line_start": start, "line_end": start + m[0].count("\n")}})
    return rows


def pdf_rows(path):
    """Order digital PDF spans and retain grid row/column associations and physical boxes."""
    import fitz
    units = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc, 1):
            if page.rotation:
                raise ValueError(f"page {index} is rotated: render and prepare a reviewed segment JSON")
            rows, grids = [], []
            if hasattr(page, "find_tables"):
                try:
                    grids = list(page.find_tables().tables)
                except (ValueError, RuntimeError, TypeError):
                    pass
            def add(bounds, text, **location):
                rows.append((fitz.Rect(bounds), text, location))
            for num, grid in enumerate(grids, 1):
                for rid, (data, geometry) in enumerate(zip(grid.extract(), grid.rows), 1):
                    text = " | ".join((val or "").replace("\n", " ").strip() for val in data)
                    add(geometry.bbox, text, table_index=num, row=rid, kind="table_row")
            for block in page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
                for line in block.get("lines", []):
                    rect = fitz.Rect(line["bbox"])
                    center = (rect.tl + rect.br) * .5
                    if any(center in fitz.Rect(g.bbox) for g in grids):
                        continue
                    val = "".join(s["text"] for s in line["spans"]).strip()
                    if val:
                        add(rect, val, kind="text")
            if not rows:
                raise ValueError(f"page {index} lacks a text layer: render it, read it or OCR it, then supply reviewed segment JSON")
            # Detect two true columns using at least two aligned left/right line pairs.
            width = page.rect.width
            mid = width / 2
            left = [r for r,_,k in rows if k["kind"] == "text" and r.x1 < mid - 6]
            right = [r for r,_,k in rows if k["kind"] == "text" and r.x0 > mid + 6]
            paired = {round(a.y0) for a in left for b in right if abs(a.y0-b.y0) <= 3}
            columns = len(paired) >= 2
            ordered, waiting = [], [[], []]
            def flush():
                ordered.extend(waiting[0]); ordered.extend(waiting[1]); waiting[0].clear(); waiting[1].clear()
            for rec in sorted(rows,key=lambda r:(round(r[0].y0,1),r[0].x0)):
                rect, text, location = rec
                caption_break = re.match(r"^(Table|Fig(?:ure)?\.?|表|图)\s*[A-Z]?\d",text,re.I) and waiting[1] and all(r[0].y1 <= rect.y0 + 2 for r in waiting[1])
                if not columns or location["kind"] == "table_row" or rect.x0 < mid < rect.x1 or caption_break:
                    flush(); ordered.append(rec)
                else:
                    waiting[int(rect.x0 > mid)].append(rec)
            flush()
            for rect, text, location in ordered:
                units.append({"text":text, "source_locator":{"source":path.name, "page":index,
                    "bbox_pt":[round(float(n),2) for n in rect], **location}})
    return units
