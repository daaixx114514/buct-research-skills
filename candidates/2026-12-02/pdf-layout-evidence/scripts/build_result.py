#!/usr/bin/env python3
"""Extract one PDF and build a contract-preserving, page-anchored result.json."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys

import contract_tools
import extract_layout


def loc(page: int, block: dict) -> dict:
    return {"page": page, "block_id": block["id"], "bbox_pt": block["bbox_pt"]}


def figure_links(page, captions):
    """Link a caption and raster only when the page geometry supports both uniquely."""
    images = page["images_bbox_pt"]
    by_caption = {}
    by_image = {}
    for caption in captions:
        x0, y0, x1, y1 = caption["bbox_pt"]
        for index, (left, top, right, bottom) in enumerate(images, 1):
            overlap = min(x1, right) - max(x0, left)
            gap = max(y0 - bottom, top - y1)
            if overlap <= 0 or overlap < 0.5 * min(x1 - x0, right - left):
                continue
            if not 0 <= gap <= 0.06 * page["size_pt"][1]:
                continue
            by_caption.setdefault(caption["id"], []).append(index)
            by_image.setdefault(index, []).append(caption["id"])
    return {key: matches[0] for key, matches in by_caption.items()
            if len(matches) == 1 and len(by_image[matches[0]]) == 1}


def logical_tables(pages):
    """Join only positively identified continuations. Keep the original cells and page anchors."""
    result, previous = [], {}
    for page in pages:
        captions = [b for b in page["blocks"] if b["kind"] == "caption" and
                    re.match(r"(?:table|表)", b["text"].strip(), re.I)]
        used = set()
        for table in page["tables"]:
            bounds = table["bbox_pt"]
            matches = [b for b in captions if b["id"] not in used
                       and b.get("nearby_geometry_candidate_pt") == bounds]
            caption = min(matches, key=lambda b: min(abs(b["bbox_pt"][3]-bounds[1]),
                                                    abs(b["bbox_pt"][1]-bounds[3]))) if matches else None
            title = caption["text"].strip() if caption else ""
            number = re.match(r"(?:table|表)\s*([A-Z]?\d+(?:[.-]\d+)*)", title, re.I)
            key = number.group(1).lower() if number else None
            if caption:
                used.add(caption["id"])
            frag = {"id": table["id"], "page": page["page"], "bbox_pt": bounds,
                    "rows": table["rows"], "cell_boxes_pt": table["cell_boxes_pt"]}
            if caption:
                frag["caption_anchor"] = loc(page["page"], caption)
            head = [str(x or "").strip().casefold() for x in table["header_names"]]
            prior = previous.get(key)
            continuation = re.search(r"\b(?:continued|cont['’]?d|cont\.?)(?=$|[\s)\]：:,.])|续", title, re.I)
            if prior and continuation and prior["fragments"][-1]["page"] == page["page"] - 1 and head == [
                    str(x or "").strip().casefold() for x in prior["header_names"]]:
                rows = list(table["rows"])
                if rows and [str(x or "").strip().casefold() for x in rows[0]] == head:
                    rows = rows[1:]
                prior["rows"].extend(rows)
                prior["fragments"].append(frag)
            else:
                record = dict(frag, caption=title, header_names=table["header_names"],
                              rows=list(table["rows"]), fragments=[frag])
                result.append(record)
                if key:
                    previous[key] = record
        for cap in captions:
            if cap["id"] not in used:
                result.append({"id": "caption-" + cap["id"], "caption": cap["text"].strip(),
                               "anchor": loc(page["page"], cap), "status": "table_region_unresolved"})
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--input-root", type=Path, default=Path("/input"))
    parser.add_argument("--output-root", type=Path, default=Path("/app/output"))
    parser.add_argument("--work-root", type=Path, default=Path("/app/work"))
    parser.add_argument("--tables", action="store_true")
    args = parser.parse_args()
    case = contract_tools.load(args.case)
    result = contract_tools.scaffold(case, args.input_root)
    contract_tools.dump(args.output_root / "result.json", result)

    if not args.pdf.is_file():
        result["status"] = "failed"
        result["uncertainties"] = [{"kind": "input_missing", "detail": args.pdf.name}]
        result["change_records"] = [{"action": "scaffold"}, {"action": "stop", "reason": "input PDF missing"}]
        contract_tools.dump(args.output_root / "result.json", result)
        print(f"build result: input PDF not found: {args.pdf}", file=sys.stderr)
        return 2

    try:
        pages = list(extract_layout.fitz_pages(args.pdf, args.tables))
        backend = "pymupdf"
    except ImportError:
        pages = list(extract_layout.poppler_pages(args.pdf))
        backend = "poppler-bbox-layout"
    extract_layout.finalize(pages)
    ledger = {"source": args.pdf.name, "backend": backend,
              "coordinates": "PDF points; top-left origin", "pages": pages}
    contract_tools.dump(args.work_root / "layout-ledger.json", ledger)

    text_blocks = []
    sections = []
    figures = []
    tables = logical_tables(pages)
    formulas = []
    evidence = []
    warnings = []
    scan_gaps = []
    for page in pages:
        figure_captions = [block for block in page["blocks"] if block["kind"] == "caption"
                           and not re.match(r"(?:table|表)", block["text"].strip(), re.I)]
        links = figure_links(page, figure_captions)
        linked_images = set(links.values())
        warnings.extend(f"page {page['page']}: {w}" for w in page["warnings"])
        scan_gaps.extend(
            {"kind": "scan_region_unresolved", "page": page["page"], **gap}
            for gap in page.get("ocr_gaps", [])
        )
        for block in page["blocks"]:
            anchor = loc(page["page"], block)
            if block["kind"] != "margin_candidate":
                text_blocks.append({"block_id": block["id"], "text": block["text"],
                                    "kind": block["kind"], **({"text_origin": block["text_origin"]} if "text_origin" in block else {}), **anchor})
            if block["kind"] == "heading_candidate":
                sections.append({"section_id": f"sec-{len(sections)+1:03d}",
                                 "title": block["text"].strip(), "order": len(sections)+1,
                                 "anchor": anchor})
            if block["kind"] == "caption" and not re.match(r"(?:table|表)", block["text"].strip(), re.I):
                figure = {"id": f"fig-{len(figures)+1:03d}", "caption": block["text"].strip(),
                          "anchor": anchor, "geometry_candidate_pt": block.get("nearby_geometry_candidate_pt")}
                if block["id"] in links:
                    index = links[block["id"]]
                    geometry = page["images_bbox_pt"][index - 1]
                    figure.update(image_id=f"p{page['page']:04d}-img{index:02d}", page=page["page"],
                                  bbox_pt=geometry, geometry_candidate_pt=geometry,
                                  status="linked_by_unique_page_geometry")
                figures.append(figure)
            if block["kind"] == "equation_candidate":
                formulas.append({"id": f"eq-{len(formulas)+1:03d}", "text": block["text"],
                                 "anchor": anchor, "status": "candidate_requires_visual_check"})
            if block["kind"] != "margin_candidate":
                evidence.append({"evidence_id": block["id"], "source": args.pdf.name,
                                 "locator": anchor, "quote": block["text"]})
        for index, bounds in enumerate(page["images_bbox_pt"], 1):
            if index in linked_images:
                continue
            figures.append({"id": f"p{page['page']:04d}-img{index:02d}", "page": page["page"],
                            "bbox_pt": bounds, "status": "image_region_requires_caption_link"})

    values = {
        "case_identifiers": {"case_id": result.get("case_id"), "source_file": args.pdf.name},
        "sections": sections, "text_blocks": text_blocks, "tables": tables,
        "figures": figures, "formulas": formulas, "evidence": evidence, "claims": [],
        "coverage": {"pages_total": len(pages), "pages_processed": len(pages),
                     "blocks": len(text_blocks), "backend": backend,
                     "page_sizes_pt": {str(page["page"]): page["size_pt"] for page in pages}},
    }
    for key, value in values.items():
        if key in result or key in contract_tools.field_names(contract_tools.contract_spec(case)):
            result[key] = value
    review = ([{"kind": "formula_review", "detail": item["id"]} for item in formulas]
              + [{"kind": "figure_review", "detail": item["id"]} for item in figures
                 if item.get("status", "").endswith("caption_link")])
    review.extend(
        {"kind": "table_review", "detail": table["caption"], **table["anchor"]}
        for table in tables if table.get("status") == "table_region_unresolved"
    )
    result["status"] = "partial" if warnings or review or scan_gaps else "complete"
    result["uncertainties"] = ([{"kind": "extraction_warning", "detail": w} for w in warnings] + scan_gaps + review
                               or [{"kind": "visual_review", "detail": "Automatic extraction completed; spatial anchors are available for visual review."}])
    result["change_records"] = [{"action": "extract", "source": args.pdf.name,
                                 "backend": backend, "pages": len(pages)},
                                {"action": "structure", "sections": len(sections),
                                 "blocks": len(text_blocks), "tables": len(tables)}]
    args.output_root.mkdir(parents=True, exist_ok=True)
    contract_tools.dump(args.output_root / "document-structure.json", values)
    contract_tools.dump(args.output_root / "result.json", result)
    report = contract_tools.verify(case, result, args.input_root, args.output_root)
    contract_tools.dump(args.output_root / "validation.json", report)
    print(json.dumps({"result": str(args.output_root / "result.json"), **report}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"build result: {error}", file=sys.stderr)
        raise SystemExit(2)
