#!/usr/bin/env python3
"""Extract a PDF into a page- and coordinate-addressable block ledger."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

CAPTION = re.compile(r"^(?:fig(?:ure)?\.?|table|scheme|图|表)\s*[A-Z]?\d", re.I)
HEADING = re.compile(r"^(?:abstract|introduction|methods?|results?|discussion|conclusions?|"
                     r"results and discussion|references|data availability|author contributions?|"
                     r"acknowledg(?:e)?ments?|competing interests?|conflicts? of interest|funding|"
                     r"supplementary (?:information|materials?)|摘要|引言|方法|结果|讨论|结论|参考文献)$|"
                     r"^\d+(?:\.\d+){0,3}\.?(?:\s+)[A-Z]", re.I)
FORMULA = re.compile(r"(?:[=∑∫≈≠≤≥√]|[A-Za-z]\s*[+−×]\s*[A-Za-z])")
def box(values):
    return [round(float(value), 2) for value in values]


def bbox_key(block):
    x0, y0, x1, y1 = block["bbox_pt"]
    return y0, x0, y1, x1


def as_block(bounds, text, kind="text", **extra):
    return {"bbox_pt": box(bounds), "text": text, "kind": kind, **extra}


def normalized_margin(text):
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", text).strip().casefold())


def fitz_pages(path, with_tables):
    import fitz
    with fitz.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("encrypted PDF needs a password")
        for idx, page in enumerate(doc, 1):
            data = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
            warnings = []
            raster = page.get_image_info()
            chars = sum(len(span.get("text", "").strip()) for block in data["blocks"]
                        for line in block.get("lines", []) for span in line["spans"])
            image_area = sum(abs(fitz.Rect(img["bbox"])) for img in raster)
            ocr_applied = False
            # Leave truly blank pages alone. A large raster with little digital text
            # is a scan candidate; keep digital labels if local OCR cannot run.
            if chars < 40 and image_area >= .35 * abs(page.rect):
                try:
                    lang = os.environ.get("PDF_OCR_LANG", "eng")
                    textpage = page.get_textpage_ocr(language=lang, dpi=270, full=not chars)
                    recognized = page.get_text("dict", textpage=textpage, flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
                    if any(span.get("text", "").strip() for block in recognized["blocks"]
                           for line in block.get("lines", []) for span in line["spans"]):
                        data = recognized
                        ocr_applied = True
                        warnings.append("OCR text: verify scientific symbols against the physical page")
                except (RuntimeError, ValueError, OSError) as error:
                    warnings.append(f"OCR unavailable: {error}")
            blocks = []
            for item in data["blocks"]:
                if item.get("type") != 0:
                    continue
                lines = [as_block(line["bbox"], "".join(s.get("text", "") for s in line["spans"]))
                         for line in item["lines"]]
                text = "\n".join(line["text"] for line in lines)
                if text.strip():
                    extra = {"text_origin": "ocr_or_native"} if ocr_applied and chars else (
                        {"text_origin": "ocr"} if ocr_applied else {})
                    blocks.append(as_block(item["bbox"], text, lines=lines, **extra))
            image_boxes = []
            for image in raster:
                b = image["bbox"]
                if (b[2]-b[0])*(b[3]-b[1]) > 0.01*data["width"]*data["height"]:
                    image_boxes.append(box(b))
            tables = []
            if with_tables and hasattr(page, "find_tables") and len(blocks) > 1:
                try:
                    for table in page.find_tables().tables:
                        tables.append({"bbox_pt": box(table.bbox), "rows": table.extract(),
                                       "cell_boxes_pt": [box(cell) if cell else None for cell in table.cells],
                                       "header_names": table.header.names, "header_external": table.header.external})
                except (RuntimeError, ValueError, TypeError) as error:
                    warnings.append(f"table detection: {error}")
            yield {"page": idx, "size_pt": [data["width"], data["height"]], "blocks": blocks,
                   "tables": tables, "images_bbox_pt": image_boxes, "warnings": warnings}


def poppler_pages(path):
    if not shutil.which("pdftotext"):
        raise ValueError("install PyMuPDF or provide Poppler pdftotext")
    with TemporaryDirectory() as tmp:
        xml = Path(tmp) / "boxes.xhtml"
        proc = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(path), str(xml)],
                              capture_output=True, text=True, timeout=120)
        if proc.returncode:
            raise ValueError(proc.stderr.strip() or "pdftotext failed")
        root = ET.parse(xml).getroot()
        for elem in root.iter():
            elem.tag = elem.tag.split("}")[-1]
        for idx, page in enumerate(root.iter("page"), 1):
            blocks = []
            for block in page.iter("block"):
                keys = ("xMin", "yMin", "xMax", "yMax")
                lines = [as_block([line.attrib[k] for k in keys],
                                  " ".join(w.text or "" for w in line.iter("word")))
                         for line in block.iter("line")]
                text = "\n".join(line["text"] for line in lines)
                if text.strip():
                    blocks.append(as_block([block.attrib[k] for k in keys], text, lines=lines))
            yield {"page": idx, "size_pt": [float(page.get("width")), float(page.get("height"))],
                   "blocks": blocks, "tables": [], "images_bbox_pt": [],
                   "warnings": ["Poppler fallback: image and table geometry require visual inspection"]}


def gutter(core, width, height):
    # Some PDF producers wrap same-baseline text from both columns into a
    # single block. Check its component line boxes before treating it as spanning.
    fragments = [line for block in core for line in (block.get("lines") or [block])]
    options = []
    for ratio in (.36, .40, .44, .47, .50, .53, .56, .60, .64):
        x = ratio * width
        left = [b for b in fragments if b["bbox_pt"][2] <= x-3
                and b["bbox_pt"][2]-b["bbox_pt"][0] >= .10*width]
        right = [b for b in fragments if b["bbox_pt"][0] >= x+3
                 and b["bbox_pt"][2]-b["bbox_pt"][0] >= .10*width]
        matches = [(a, b) for a in left for b in right
                   if min(a["bbox_pt"][3], b["bbox_pt"][3]) - max(a["bbox_pt"][1], b["bbox_pt"][1]) >= 2]
        if len(matches) < 2:
            continue
        centers = [(a["bbox_pt"][1]+a["bbox_pt"][3])/2 for a, _ in matches]
        # Two spatially distinct rows are needed, so one side-by-side label
        # and its value will not switch a whole page into column mode.
        if max(centers)-min(centers) < .022*height:
            continue
        if min(b["bbox_pt"][0]-a["bbox_pt"][2] for a,b in matches) < .028*width:
            continue
        score = len(matches) - abs(ratio-.5) * 4
        options.append((score, x))
    return max(options)[1] if options else None


def separate_columns(block, split):
    lines = block.get("lines", [])
    if split is None or len(lines) < 2:
        return [block]
    # A producer may put every cell of a table row into one text block. Three
    # or more fragments on one baseline are table-like, not merged columns.
    centers = sorted((line["bbox_pt"][1] + line["bbox_pt"][3]) / 2 for line in lines)
    if any(sum(abs(other - center) <= 2 for other in centers) >= 3 for center in centers):
        return [block]
    left, right = [], []
    for line in lines:
        x0, _, x1, _ = line["bbox_pt"]
        if x1 < split-2:
            left.append(line)
        elif x0 > split+2:
            right.append(line)
        else:
            return [block]
    if not left or not right:
        return [block]
    output = []
    for part in (left, right):
        boxes = [line["bbox_pt"] for line in part]
        bounds = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                  max(b[2] for b in boxes), max(b[3] for b in boxes)]
        result = as_block(bounds, "\n".join(line["text"] for line in part), **({"text_origin": block["text_origin"]} if "text_origin" in block else {}))
        result["kind"] = tag(result)
        output.append(result)
    return output


def ordered(core, split):
    if split is None:
        return sorted(core, key=bbox_key)
    # Poppler often emits one block per table cell. Detect rows with at least
    # three short fragments crossing the gutter and keep those rows in x order
    # instead of sending half the cells to the end of the right column.
    table_rows = {}
    ordered_core = sorted(core, key=bbox_key)
    for block in ordered_core:
        center = (block["bbox_pt"][1] + block["bbox_pt"][3]) / 2
        row = [other for other in ordered_core
               if abs((other["bbox_pt"][1] + other["bbox_pt"][3]) / 2 - center) <= 2]
        if len(row) >= 3 and any((x["bbox_pt"][0] + x["bbox_pt"][2]) / 2 < split for x in row) \
                and any((x["bbox_pt"][0] + x["bbox_pt"][2]) / 2 > split for x in row):
            row = sorted(row, key=lambda x: x["bbox_pt"][0])
            for item in row:
                table_rows[id(item)] = row
    left = []
    right = []
    output = []
    emitted_rows = set()
    for block in ordered_core:
        if id(block) in table_rows:
            row = table_rows[id(block)]
            row_key = tuple(id(item) for item in row)
            if row_key not in emitted_rows:
                output.extend(left + right + row)
                left, right = [], []
                emitted_rows.add(row_key)
            continue
        x0, y0, x1, _ = block["bbox_pt"]
        # A short, left-aligned section heading can start a full-width region.
        # Treat it as a break only after the pending right column has finished;
        # same-baseline headings such as Methods/Results remain column-local.
        heading_break = (block.get("kind") == "heading_candidate" and x0 < split and right
                         and max(item["bbox_pt"][3] for item in right) <= y0 + 2)
        if heading_break or x0+3 < split < x1-3:
            output.extend(left + right + [block])
            left, right = [], []
        elif (x0+x1)/2 <= split:
            left.append(block)
        else:
            right.append(block)
    return output + left + right


def tag(block):
    text = block["text"].strip()
    first = text.splitlines()[0].strip()
    if CAPTION.match(first):
        return "caption"
    if len(text) < 110 and HEADING.match(text):
        return "heading_candidate"
    if len(text) <= 230 and FORMULA.search(text) and re.search(r"\(\d+[a-z]?\)\s*$", text):
        return "equation_candidate"
    return "text"


def finalize(pages):
    margins = Counter()
    for page in pages:
        height = page["size_pt"][1]
        margins.update({normalized_margin(b["text"]) for b in page["blocks"]
                        if (b["bbox_pt"][3] < .075*height or b["bbox_pt"][1] > .925*height)
                        and len(b["text"]) < 125})
    for page in pages:
        width, height = page["size_pt"]
        core, marginal = [], []
        for block in page["blocks"]:
            x0, y0, x1, y1 = block["bbox_pt"]
            if (y1 < .075*height or y0 > .925*height) and (
                    (len(block["text"]) < 125 and margins[normalized_margin(block["text"])] >= 2)
                    or re.fullmatch(r"\s*\d+\s*", block["text"])):
                block["kind"] = "margin_candidate"
                marginal.append(block)
            else:
                block["kind"] = tag(block)
                core.append(block)
        split = gutter(core, width, height)
        page["column_gutter_x_pt"] = split
        split_core = [part for block in core for part in separate_columns(block, split)]
        page["blocks"] = ordered(split_core, split) + sorted(marginal, key=bbox_key)
        for block in page["blocks"]:
            block.pop("lines", None)
        page["text_char_count"] = sum(len(b["text"].strip()) for b in core)
        if page["text_char_count"] < 40:
            page["warnings"].append("sparse text layer: render and inspect for OCR, blank pages, or vector-only content")
        if any("\ufffd" in b["text"] for b in core):
            page["warnings"].append("replacement glyph detected; visually verify the affected blocks")
        for idx, block in enumerate(page["blocks"], 1):
            block["id"] = f"p{page['page']:04d}-b{idx:03d}"
        for idx, table in enumerate(page["tables"], 1):
            table["id"] = f"p{page['page']:04d}-t{idx:02d}"
        for kind, bounds in (("figure", page["images_bbox_pt"]),
                             ("table", [t["bbox_pt"] for t in page["tables"]])):
            candidates = [b for b in page["blocks"] if b["kind"] == "caption" and
                          (bool(re.match(r"(?:table|表)", b["text"].strip(), re.I)) == (kind == "table"))]
            for b in candidates:
                x0, y0, x1, y1 = b["bbox_pt"]
                shared = [r for r in bounds if min(x1, r[2])-max(x0, r[0]) > 0]
                if shared:
                    nearest = min(shared, key=lambda r: max(0, y0-r[3], r[1]-y1))
                    if max(0, y0-nearest[3], nearest[1]-y1) <= .14*height:
                        b["nearby_geometry_candidate_pt"] = nearest
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--tables", action="store_true")
    args = parser.parse_args()
    try:
        pages = list(fitz_pages(args.pdf, args.tables))
        backend = "pymupdf"
    except ImportError:
        pages = list(poppler_pages(args.pdf))
        backend = "poppler-bbox-layout"
    finalize(pages)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"source": args.pdf.name, "backend": backend,
                                    "coordinates": "points, top-left origin",
                                    "pages": pages}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(pages)} pages, {sum(len(p['blocks']) for p in pages)} blocks → {args.out}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"PDF extraction: {error}", file=sys.stderr)
        sys.exit(2)
