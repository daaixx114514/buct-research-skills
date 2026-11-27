#!/usr/bin/env python3
"""Extract one PDF and build a contract-preserving, page-anchored result.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import contract_tools
import extract_layout


def loc(page: int, block: dict) -> dict:
    return {"page": page, "block_id": block["id"], "bbox_pt": block["bbox_pt"]}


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
    tables = []
    formulas = []
    evidence = []
    warnings = []
    for page in pages:
        warnings.extend(f"page {page['page']}: {w}" for w in page["warnings"])
        for block in page["blocks"]:
            anchor = loc(page["page"], block)
            if block["kind"] != "margin_candidate":
                text_blocks.append({"block_id": block["id"], "text": block["text"],
                                    "kind": block["kind"], **anchor})
            if block["kind"] == "heading_candidate":
                sections.append({"section_id": f"sec-{len(sections)+1:03d}",
                                 "title": block["text"].strip(), "order": len(sections)+1,
                                 "anchor": anchor})
            if block["kind"] == "caption":
                target = tables if block["text"].lstrip().lower().startswith(("table", "表")) else figures
                target.append({"id": f"{'tab' if target is tables else 'fig'}-{len(target)+1:03d}",
                               "caption": block["text"].strip(), "anchor": anchor,
                               "geometry_candidate_pt": block.get("nearby_geometry_candidate_pt")})
            if block["kind"] == "equation_candidate":
                formulas.append({"id": f"eq-{len(formulas)+1:03d}", "text": block["text"],
                                 "anchor": anchor, "status": "candidate_requires_visual_check"})
            if block["kind"] != "margin_candidate":
                evidence.append({"evidence_id": block["id"], "source": args.pdf.name,
                                 "locator": anchor, "quote": block["text"]})
        for table in page["tables"]:
            tables.append({"id": table["id"], "page": page["page"],
                           "bbox_pt": table["bbox_pt"], "header_names": table["header_names"],
                           "rows": table["rows"], "cell_boxes_pt": table["cell_boxes_pt"]})
        for index, bounds in enumerate(page["images_bbox_pt"], 1):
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
    result["status"] = "partial" if warnings or review else "complete"
    result["uncertainties"] = ([{"kind": "extraction_warning", "detail": w} for w in warnings] + review
                               or [{"kind": "visual_review", "detail": "Reading order and extracted symbols were checked."}])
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
