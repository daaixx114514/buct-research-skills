#!/usr/bin/env python3
"""Create and validate contract-shaped, evidence-linked paper notes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import audit_evidence
import contract_tools

CARD_FIELDS = ("title", "authors", "year", "research_question", "data", "methods",
               "conditions", "main_findings", "limitations", "conclusions")


def template(case: dict, input_root: Path) -> dict:
    result = contract_tools.scaffold(case, input_root)
    result.update({
        "paper_card": {key: "not_reported" for key in CARD_FIELDS},
        "summary": "", "sections": [], "knowledge_points": [], "anchors": [],
        "findings": [], "evidence": [], "coverage": {"sections_expected": 0, "sections_covered": 0},
    })
    return result


def note_audit(data: dict, root: Path) -> dict:
    errors = []
    warnings = []
    card = data.get("paper_card", {})
    for key in CARD_FIELDS:
        if key not in card or card[key] in (None, ""):
            errors.append(f"paper_card.{key} must be explicit; use not_reported when absent")
    sections = data.get("sections", [])
    orders = [x.get("order") for x in sections]
    if any(not isinstance(x, int) or x < 1 for x in orders) or len(orders) != len(set(orders)):
        errors.append("section order values must be unique positive integers")
    target_ids = {str(x.get("section_id")) for x in sections if x.get("section_id")}
    target_ids |= {str(x.get("id")) for x in data.get("knowledge_points", []) if x.get("id")}
    anchor_ids = set()
    for anchor in data.get("anchors", []):
        key = anchor.get("id") or anchor.get("anchor_id")
        if not key:
            errors.append("anchor missing id")
            continue
        if key in anchor_ids:
            errors.append(f"duplicate anchor: {key}")
        anchor_ids.add(key)
        if not anchor.get("source") or not anchor.get("locator") or not (anchor.get("quote") or anchor.get("excerpt")):
            errors.append(f"{key}: source, locator and quote are required")
        for target in anchor.get("target_ids", []):
            if str(target) not in target_ids:
                errors.append(f"{key}: unknown target {target}")
    ledger = {"evidence": [{"id": a.get("id") or a.get("anchor_id"), "source": a.get("source"),
                            "locator": a.get("locator"), "excerpt": a.get("quote") or a.get("excerpt"),
                            "text_path": a.get("text_path")} for a in data.get("anchors", [])],
              "items": []}
    for point in data.get("knowledge_points", []):
        links = point.get("anchor_ids", point.get("evidence_ids", []))
        ledger["items"].append({"id": point.get("id"), "statement": point.get("statement", ""),
                                "status": point.get("status", "supported"), "evidence_ids": links,
                                "reason": point.get("reason")})
    base = audit_evidence.audit(ledger, root)
    errors.extend(base["errors"])
    if not sections:
        warnings.append("no sections represented")
    if not data.get("summary"):
        warnings.append("summary is empty")
    return {"ok": not errors, "errors": list(dict.fromkeys(errors)), "warnings": warnings,
            "sections": len(sections), "knowledge_points": len(data.get("knowledge_points", [])),
            "anchors": len(anchor_ids), "ledger_review": base["review"]}


def render(data: dict) -> str:
    card = data.get("paper_card", {})
    lines = [f"# {card.get('title', 'Paper notes')}", "", data.get("summary", ""), "", "## Paper card", ""]
    lines.extend(f"- **{key.replace('_', ' ').title()}**: {card.get(key, 'not_reported')}" for key in CARD_FIELDS)
    for section in sorted(data.get("sections", []), key=lambda x: x.get("order", 10**9)):
        lines += ["", f"## {section.get('title', section.get('section_id', 'Section'))}", ""]
        lines.extend(f"- {point}" for point in section.get("key_points", []))
    lines += ["", "## Evidence index", ""]
    for anchor in data.get("anchors", []):
        lines.append(f"- `{anchor.get('id') or anchor.get('anchor_id')}` {anchor.get('source')} — {anchor.get('locator')}")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("scaffold")
    init.add_argument("case", type=Path)
    init.add_argument("--input-root", type=Path, default=Path("/input"))
    init.add_argument("--out", type=Path, default=Path("/app/output/result.json"))
    done = sub.add_parser("finalize")
    done.add_argument("case", type=Path)
    done.add_argument("draft", type=Path)
    done.add_argument("--input-root", type=Path, default=Path("/input"))
    done.add_argument("--output-root", type=Path, default=Path("/app/output"))
    args = p.parse_args()
    case = contract_tools.load(args.case)
    if args.command == "scaffold":
        contract_tools.dump(args.out, template(case, args.input_root))
        print(args.out)
        return 0
    args.output_root.mkdir(parents=True, exist_ok=True)
    try:
        draft_text = args.draft.read_text(encoding="utf-8-sig")
    except OSError:
        contract_tools.dump(args.output_root / "result.json", template(case, args.input_root))
        raise
    contract_tools.dump(args.output_root / "result.json", template(case, args.input_root))
    data = json.loads(draft_text)
    data["case_id"] = case.get("case_id") or case.get("id")
    data.setdefault("change_records", [{"action": "structure", "sections": len(data.get("sections", []))},
                                       {"action": "evidence_audit", "anchors": len(data.get("anchors", []))}])
    data.setdefault("sources", contract_tools.inventory(args.input_root))
    report = note_audit(data, args.input_root)
    data["status"] = "complete" if report["ok"] and not report["warnings"] else "partial"
    data.setdefault("uncertainties", [{"kind": "review", "detail": x} for x in report["warnings"]])
    if not data["uncertainties"]:
        data["uncertainties"] = [{"kind": "reader_check", "detail": "Check scope and comparison conditions against the paper."}]
    contract_tools.dump(args.output_root / "result.json", data)
    (args.output_root / "notes.md").write_text(render(data), encoding="utf-8")
    contract = contract_tools.verify(case, data, args.input_root, args.output_root)
    contract_tools.dump(args.output_root / "notes-audit.json", report)
    contract_tools.dump(args.output_root / "validation.json", contract)
    print(json.dumps({"notes": report, "contract": contract}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] and contract["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"notes workbench: {error}", file=sys.stderr)
        raise SystemExit(2)
