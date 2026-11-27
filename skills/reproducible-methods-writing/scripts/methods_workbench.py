#!/usr/bin/env python3
"""Render evidence-grounded Methods prose, run-scoped parameters and validation."""
from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path
import sys

import audit_evidence
import contract_tools as contract


def finalize(case: dict, draft_path: Path, source: Path, output: Path) -> int:
    result = contract.scaffold(case, source)
    contract.dump(output / "result.json", result)
    data = contract.load(draft_path)
    sections = data.get("sections", [])
    items = data.get("items", [])
    evidence = data.get("evidence", [])
    audit = audit_evidence.audit(data, source)
    problems = list(audit["errors"])
    item_ids = {item.get("id") for item in items if item.get("evidence_ids")}
    paragraphs = []
    for n, section in enumerate(sections, 1):
        title, text = section.get("title", "").strip(), section.get("text", "").strip()
        refs = set(section.get("item_ids", []))
        if not title or not text:
            problems.append(f"section {n} needs title and manuscript prose")
        if not refs or not refs <= item_ids:
            problems.append(f"section {n} needs evidence-linked item IDs")
        if title and text:
            paragraphs.extend((f"## {title}", "", text, ""))
    if not paragraphs:
        problems.append("no Methods prose supplied")
    parameters = [item for item in items if item.get("parameter")]
    for item in parameters:
        if not item.get("scope") or not item.get("run") or not item.get("value_role"):
            problems.append(f"{item['id']}: parameter needs scope, run and value_role")
    issues = [{"kind": "validation", "detail": item} for item in problems]
    issues.extend(audit["review"])
    issues.extend(data.get("uncertainties", []))
    manuscript = "\n".join(["# Methods and experiments", "", *paragraphs]).rstrip() + "\n" if paragraphs else ""
    if manuscript:
        (output / "methods.md").write_text(manuscript, encoding="utf-8")
    columns = ["id", "scope", "run", "parameter", "value", "unit", "value_role", "status", "evidence_ids"]
    table = io.StringIO(newline="")
    writer = csv.DictWriter(table, fieldnames=columns, delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    for row in parameters:
        writer.writerow({**row, "evidence_ids": "; ".join(row.get("evidence_ids", []))})
    (output / "parameter-table.tsv").write_text(table.getvalue(), encoding="utf-8")
    contract.dump(output / "method-evidence.json", {"items": items, "evidence": evidence})
    payload = {"methods_text": manuscript, "sections": sections, "parameters": parameters,
               "evidence": evidence, "evidence_map": items,
               "deliverable": {"manuscript": "methods.md", "parameters": "parameter-table.tsv",
                               "evidence": "method-evidence.json"} if manuscript else {}}
    schema = contract.property_schemas(contract.contract_spec(case))
    for key, value in payload.items():
        if schema.get(key, {}).get("type") == "string" and key == "deliverable":
            value = manuscript
        result[key] = value
    for key in contract.field_names(contract.contract_spec(case)):
        if key in data and key not in payload and key not in {"case_id", "sources", "status", "change_records", "uncertainties"}:
            result[key] = data[key]
    result["status"] = "partial" if issues else "success"
    result["uncertainties"] = issues
    result["change_records"] = [{"action": "render", "sections": len(paragraphs) // 4},
                                {"action": "audit", "parameters": len(parameters)}]
    report = contract.verify(case, result, source, output)
    if report["errors"]:
        result["status"] = "partial"
        issues.extend({"kind": "contract", "detail": item} for item in report["errors"])
    contract.dump(output / "methods-audit.json", {**audit, "errors": problems, "contract": report})
    contract.dump(output / "result.json", result)
    print(f"{result['status']}: {len(paragraphs) // 4} sections, {len(parameters)} parameters, {len(issues)} review items")
    return int(bool(issues))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    start = modes.add_parser("scaffold")
    done = modes.add_parser("finalize")
    for mode in (start, done):
        mode.add_argument("case", type=Path)
        mode.add_argument("--input-root", type=Path, default=Path("/input"))
        mode.add_argument("--output-root", type=Path, default=Path("/app/output"))
    done.add_argument("draft", type=Path)
    args = parser.parse_args()
    case = contract.load(args.case)
    if args.command == "scaffold":
        contract.dump(args.output_root / "result.json", contract.scaffold(case, args.input_root))
        return 0
    return finalize(case, args.draft, args.input_root, args.output_root)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"methods workbench: {error}", file=sys.stderr)
        sys.exit(2)
