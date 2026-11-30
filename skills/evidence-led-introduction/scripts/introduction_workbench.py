#!/usr/bin/env python3
"""Validate and render an evidence-led introduction, related work, gap and contribution chain."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from typing import Any

import audit_evidence

SECTIONS = ("background", "related_work", "research_gap", "contributions")


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fields(case: dict) -> list[str]:
    spec = case.get("output_contract", {})
    if isinstance(spec, list):
        return [x for x in spec if isinstance(x, str)]
    if not isinstance(spec, dict):
        return []
    if isinstance(spec.get("required_fields"), list):
        return spec["required_fields"]
    if isinstance(spec.get("properties"), dict):
        return list(spec["properties"])
    return [k for k in spec if k not in {"description", "artifacts", "files", "schema"}]


def schemas(case: dict) -> dict:
    spec = case.get("output_contract", {})
    return spec.get("properties", {}) if isinstance(spec, dict) and isinstance(spec.get("properties"), dict) else {}


def empty(key: str, schema: dict) -> Any:
    kind = schema.get("type") if isinstance(schema, dict) else None
    if isinstance(kind, list):
        kind = next((x for x in kind if x != "null"), None)
    if kind == "array" or key in {"evidence_map", "change_log", "preserved_facts"}:
        return []
    if kind == "object":
        return {}
    if kind in {"number", "integer"}:
        return 0
    if kind == "boolean":
        return False
    return ""


def fit(case: dict, key: str, value: Any) -> Any:
    kind = schemas(case).get(key, {}).get("type")
    if isinstance(kind, list):
        kind = next((x for x in kind if x != "null"), None)
    if kind == "string" and not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if kind == "object" and isinstance(value, list):
        return {"items": value}
    if kind == "array" and not isinstance(value, list):
        return [value]
    return value


def contract_errors(case: dict, result: dict) -> list[str]:
    errors = []
    type_map = {"array": list, "object": dict, "string": str, "boolean": bool,
                "integer": int, "number": (int, float)}
    for key in fields(case):
        if key not in result or result[key] is None:
            errors.append(f"missing/null contract field: {key}")
            continue
        kind = schemas(case).get(key, {}).get("type")
        kinds = kind if isinstance(kind, list) else [kind]
        if kind and not any(k == "null" and result[key] is None or
                            k in type_map and isinstance(result[key], type_map[k]) and
                            not (k in {"integer", "number"} and isinstance(result[key], bool)) for k in kinds):
            errors.append(f"wrong contract type for {key}: expected {kind}")
    return errors


def inventory(root: Path) -> list[dict]:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        rows.append({"path": path.relative_to(root).as_posix(), "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    return rows


def scaffold(case: dict, root: Path) -> dict:
    result = {key: empty(key, schemas(case).get(key, {})) for key in fields(case)}
    result.update({"case_id": case.get("case_id") or case.get("id", ""), "status": "partial",
                   "uncertainties": [{"kind": "work_in_progress", "detail": "Early result scaffold."}],
                   "sources": inventory(root), "change_records": [{"action": "scaffold"}]})
    return result


def audit(data: dict, root: Path) -> dict:
    errors, warnings = [], []
    for section in SECTIONS:
        if not str(data.get(section, "")).strip():
            errors.append(f"missing complete section: {section}")
    evidence = data.get("evidence", [])
    claims = data.get("claims", [])
    evidence_by_id = {str(x.get("id")): x for x in evidence if x.get("id")}
    claim_by_id = {str(x.get("id")): x for x in claims if x.get("id")}
    ledger = {"evidence": [{"id": x.get("id"), "source": x.get("source"),
                             "locator": x.get("locator"), "excerpt": x.get("excerpt"),
                             **({"page": x["page"]} if x.get("page") is not None else {}),
                             "text_path": (x.get("source") if isinstance(x.get("source"), str)
                                           and (root / x["source"]).is_file() else x.get("text_path"))} for x in evidence],
              "items": [{"id": x.get("id"), "statement": x.get("statement", ""),
                          "status": x.get("status", "supported"),
                          "evidence_ids": x.get("evidence_ids", []),
                          "depends_on": x.get("depends_on", []), "reason": x.get("reason")}
                         for x in claims]}
    base = audit_evidence.audit(ledger, root)
    errors.extend(base["errors"])
    claim_ids = set(claim_by_id)
    matrix = data.get("comparison_matrix", [])
    rows_by_id = {str(row["id"]): row for row in matrix if row.get("id")}
    represented = {str(x.get("section")) for x in claims if x.get("statement")}
    for section in SECTIONS:
        if section not in represented:
            errors.append(f"section lacks claim-evidence mapping: {section}")
    external_sections = {"background", "related_work", "research_gap"}
    for claim in claims:
        section = claim.get("section")
        if section not in SECTIONS:
            errors.append(f"{claim.get('id', '?')}: section must be one of {', '.join(SECTIONS)}")
        if section in external_sections and not claim.get("evidence_ids"):
            errors.append(f"{claim.get('id', '?')}: external claim lacks evidence")
        if section == "research_gap" and not claim.get("depends_on"):
            errors.append(f"{claim.get('id', '?')}: research gap needs comparison dependencies")
        if section == "research_gap" and not claim.get("scope"):
            errors.append(f"{claim.get('id', '?')}: research gap needs an explicit scope")
        if section == "research_gap":
            bad = [x for x in claim.get("depends_on", [])
                   if claim_by_id.get(str(x), {}).get("section") != "related_work"]
            if bad:
                errors.append(f"{claim.get('id', '?')}: gap dependencies must be related-work claims: {bad}")
        if section == "related_work" and claim.get("comparison_mode") == "quantitative":
            compared = list(dict.fromkeys(str(key) for key in claim.get("comparison_rows", [])))
            dimensions = ("metric", "unit", "conditions", "baseline")
            contexts = [tuple(audit_evidence.fold(str(rows_by_id[key].get(field) or "")).casefold()
                              for field in dimensions) for key in compared if key in rows_by_id]
            if len(contexts) < 2 or len(contexts) != len(compared) or not all(all(ctx) for ctx in contexts):
                errors.append(f"{claim.get('id', '?')}: quantitative comparison needs two complete comparable rows")
            elif len(set(contexts)) > 1:
                errors.append(f"{claim.get('id', '?')}: quantitative ranking joins unlike measurements")
        if section == "contributions":
            if claim.get("work_status") not in {"completed", "ongoing", "planned"}:
                errors.append(f"{claim.get('id', '?')}: contribution needs completed/ongoing/planned work_status")
            if not claim.get("evidence_ids"):
                errors.append(f"{claim.get('id', '?')}: contribution needs manuscript evidence")
            elif not any(evidence_by_id.get(str(x), {}).get("source_kind") in {"manuscript", "author_material"}
                         for x in claim.get("evidence_ids", [])):
                errors.append(f"{claim.get('id', '?')}: contribution evidence must be marked manuscript/author_material")
            author_evidence = [evidence_by_id.get(str(key), {}) for key in claim.get("evidence_ids", [])]
            declared_statuses = [ev.get("work_status") for ev in author_evidence
                                 if ev.get("source_kind") in {"manuscript", "author_material"}]
            if (claim.get("work_status") == "completed" and declared_statuses
                    and all(status in {"planned", "ongoing"} for status in declared_statuses)):
                errors.append(f"{claim.get('id', '?')}: completed contribution has only planned/ongoing evidence")
    for row in matrix:
        if not row.get("id") or not row.get("route") or not row.get("object") or not row.get("evidence_ids"):
            errors.append("each comparison row needs id, route, object and evidence_ids")
        if not row.get("conditions"):
            warnings.append(f"{row.get('id', '?')}: comparison conditions not explicit")
        for key in row.get("claim_ids", []):
            if str(key) not in claim_ids:
                errors.append(f"comparison {row.get('id', '?')} references unknown claim {key}")
    if not data.get("comparison_matrix"):
        warnings.append("related-work comparison matrix is empty")
    matrix_claims = {str(x) for row in data.get("comparison_matrix", []) for x in row.get("claim_ids", [])}
    for claim in claims:
        if claim.get("section") == "research_gap":
            missing = [str(x) for x in claim.get("depends_on", []) if str(x) not in matrix_claims]
            if missing:
                errors.append(f"{claim.get('id', '?')}: gap dependencies absent from comparison matrix: {missing}")
    source_ids = {str(x.get("source")) for x in evidence if x.get("source")}
    used_sources = {str(x) for claim in claims for x in claim.get("source_ids", [])}
    used_sources.update(str(evidence_by_id[str(key)]["source"])
                        for claim in claims for key in claim.get("evidence_ids", [])
                        if evidence_by_id.get(str(key), {}).get("source"))
    excluded_sources = set()
    for decision in data.get("source_decisions", []):
        source = decision.get("source")
        if decision.get("status") != "excluded":
            continue
        if not source or not str(decision.get("reason", "")).strip():
            errors.append("each excluded source needs a source and reason")
        elif source in used_sources:
            errors.append(f"{source}: source is both cited and excluded")
        else:
            excluded_sources.add(source)
    unused = sorted(source_ids - used_sources - excluded_sources)
    if unused:
        warnings.append(f"sources not represented by claims: {', '.join(unused)}")
    return {"ok": not errors, "errors": list(dict.fromkeys(errors)),
            "warnings": list(dict.fromkeys(warnings + [w for w in base["review"] if isinstance(w, str)])),
            "ledger": base,
            "counts": {"claims": len(claims), "evidence": len(evidence),
                       "comparison_rows": len(data.get("comparison_matrix", []))}}


def render(data: dict) -> str:
    titles = {"background": "Research background", "related_work": "Related work",
              "research_gap": "Research gap", "contributions": "Contributions"}
    lines = [f"# {data.get('title', 'Introduction and related work')}", ""]
    for key in SECTIONS:
        lines += [f"## {titles[key]}", "", str(data.get(key, "")).strip(), ""]
    bibliography = data.get("bibliography")
    if isinstance(bibliography, str) and bibliography.strip():
        lines += ["## References", "", bibliography.strip(), ""]
    return "\n".join(lines).rstrip() + "\n"


def comparison_tsv(rows: list[dict]) -> str:
    columns = ["id", "group", "route", "object", "conditions", "result", "limitation", "evidence_ids"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, delimiter="\t", extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        cooked = dict(row)
        for key in ("conditions", "evidence_ids"):
            if isinstance(cooked.get(key), list):
                cooked[key] = "; ".join(map(str, cooked[key]))
            elif isinstance(cooked.get(key), dict):
                cooked[key] = json.dumps(cooked[key], ensure_ascii=False, sort_keys=True)
        writer.writerow(cooked)
    return stream.getvalue()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    start = sub.add_parser("scaffold")
    start.add_argument("case", type=Path)
    start.add_argument("--input-root", type=Path, default=Path("/input"))
    start.add_argument("--out", type=Path, default=Path("/app/output/result.json"))
    done = sub.add_parser("finalize")
    done.add_argument("case", type=Path)
    done.add_argument("draft", type=Path)
    done.add_argument("--input-root", type=Path, default=Path("/input"))
    done.add_argument("--output-root", type=Path, default=Path("/app/output"))
    args = p.parse_args()
    case = load(args.case)
    if args.command == "scaffold":
        dump(args.out, scaffold(case, args.input_root))
        return 0
    args.output_root.mkdir(parents=True, exist_ok=True)
    result = scaffold(case, args.input_root)
    dump(args.output_root / "result.json", result)
    data = load(args.draft)
    manuscript = render(data)
    (args.output_root / "introduction.md").write_text(manuscript, encoding="utf-8")
    report = audit(data, args.input_root)
    (args.output_root / "comparison-matrix.tsv").write_text(comparison_tsv(data.get("comparison_matrix", [])), encoding="utf-8")
    dump(args.output_root / "claim-evidence-map.json", {"claims": data.get("claims", []),
                                                         "evidence": data.get("evidence", []),
                                                         "source_decisions": data.get("source_decisions", [])})
    dump(args.output_root / "intro-audit.json", report)
    evidence_map = []
    evidence_by_id = {x.get("id"): x for x in data.get("evidence", [])}
    for claim in data.get("claims", []):
        evidence_map.append({**claim, "evidence": [evidence_by_id.get(x) for x in claim.get("evidence_ids", [])]})
    result.update({"status": "success" if report["ok"] and not report["warnings"] else "partial",
                   "deliverable": fit(case, "deliverable", manuscript),
                   "evidence_map": fit(case, "evidence_map", evidence_map),
                   "change_log": fit(case, "change_log", data.get("change_log", [{"action": "compose", "sections": list(SECTIONS)},
                                                                                    {"action": "evidence_audit", **report["counts"]}])),
                   "preserved_facts": fit(case, "preserved_facts", [{"id": x.get("id"), "source": x.get("source"),
                                                                      "locator": x.get("locator"), "excerpt": x.get("excerpt")}
                                                                     for x in data.get("evidence", [])]),
                   "uncertainties": (list(data.get("uncertainties", [])) +
                                     [{"kind": "validation", "detail": x} for x in report["errors"]] +
                                     [{"kind": "review", "detail": x} for x in report["warnings"]]),
                   "change_records": [{"action": "compose", "artifact": "introduction.md"},
                                      {"action": "validate_gap_contribution", **report["counts"]}]})
    if "source_decisions" in fields(case):
        result["source_decisions"] = fit(case, "source_decisions", data.get("source_decisions", []))
    type_issues = contract_errors(case, result)
    if type_issues:
        report["errors"].extend(type_issues)
        report["ok"] = False
        result["status"] = "partial"
        result["uncertainties"].extend({"kind": "contract", "detail": x} for x in type_issues)
    dump(args.output_root / "result.json", result)
    print(json.dumps({"status": result["status"], **report}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"introduction workbench: {error}", file=sys.stderr)
        raise SystemExit(2)
