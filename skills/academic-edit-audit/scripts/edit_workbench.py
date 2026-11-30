#!/usr/bin/env python3
"""Finalize an academic edit into a contract-complete text, change log and semantic audit."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

import audit_alignment
from document_spans import bind_document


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
    if kind == "array" or key in {"changes", "rejected_changes", "terminology", "abbreviations", "evidence"}:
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
        allowed = schemas(case).get(key, {}).get("enum")
        if isinstance(allowed, list) and result[key] not in allowed:
            errors.append(f"{key} is outside its declared enum")
    return errors


def inventory(root: Path) -> list[dict]:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        rows.append({"path": path.relative_to(root).as_posix(), "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    return rows


def case_status(case: dict, complete: bool) -> str:
    choices = ("success", "complete", "completed") if complete else ("partial", "incomplete")
    declared = schemas(case).get("status", {}).get("enum", [])
    if not isinstance(declared, list):
        return choices[0]
    for choice in choices:
        for label in declared:
            if isinstance(label, str) and label.casefold() == choice:
                return label
    return choices[0]


def scaffold(case: dict, root: Path) -> dict:
    result = {key: empty(key, schemas(case).get(key, {})) for key in fields(case)}
    result.update({"case_id": case.get("case_id") or case.get("id", ""), "status": case_status(case, complete=False),
                   "uncertainties": [{"kind": "work_in_progress", "detail": "Early result scaffold."}],
                   "sources": inventory(root), "change_records": [{"action": "scaffold"}]})
    return result


def abbreviations(text: str) -> list[dict]:
    seen = set()
    rows = []
    pattern = re.compile(r"\b([A-Za-z][A-Za-z\- ]{2,80}?)\s*\(([A-Z][A-Z0-9\-]{1,14})\)")
    for match in pattern.finditer(text):
        short = match.group(2)
        if short not in seen:
            seen.add(short)
            rows.append({"abbreviation": short, "definition": match.group(1).strip(),
                         "offset": match.start()})
    return rows


def validate_manifest(data: dict) -> list[str]:
    errors = []
    source = data.get("source", [])
    target = data.get("target", [])
    if (not source or not target) and not (data.get("source_document") and not source and not target):
        errors.append("source and target segments are required")
    target_by_id = {str(x.get("id")): x for x in target}
    for row in source:
        key = str(row.get("id", ""))
        revised = target_by_id.get(key)
        if not key or revised is None:
            continue
        if row.get("text") != revised.get("text") and revised.get("status", "accepted") == "accepted":
            if not revised.get("edit_type") or not revised.get("reason"):
                errors.append(f"{key}: changed text needs edit_type and specific reason")
    return errors


def render(data: dict) -> tuple[str, list[dict], list[dict], list[dict]]:
    target = {str(x["id"]): x for x in data["target"]}
    accepted, rejected, evidence, paragraphs = [], [], [], []
    for source in data["source"]:
        revised = target.get(str(source["id"]), {})
        status = revised.get("status", "accepted")
        row = {"id": source["id"], "locator": source.get("locator", source["id"]),
               "original": source.get("text", ""), "edited": revised.get("text", ""),
               "edit_type": revised.get("edit_type", "unchanged"),
               "reason": revised.get("reason", "No language change required."),
               "author_confirmation": revised.get("author_confirmation", False)}
        (rejected if status == "rejected" else accepted).append(row)
        final_text = source.get("text", "") if status == "rejected" else revised.get("text", source.get("text", ""))
        paragraphs.append(final_text)
        one = audit_alignment.audit({"source": [source], "target": [{"id": source["id"], "text": final_text}],
                                     "glossary": data.get("glossary", [])})
        kinds = {x["kind"] for x in one["issues"]}
        evidence.append({"id": source["id"], "locator": row["locator"],
                         "numbers_preserved": "number" not in kinds,
                         "citations_preserved": "citation" not in kinds,
                         "hedging_preserved": "claim_strength" not in kinds,
                         "negation_preserved": "negation_scope" not in kinds,
                         "direction_preserved": "direction_reversal" not in kinds,
                         "issues": one["issues"]})
    return data.get("separator", "\n\n").join(paragraphs), accepted, rejected, evidence


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    start = sub.add_parser("scaffold")
    start.add_argument("case", type=Path)
    start.add_argument("--input-root", type=Path, default=Path("/input"))
    start.add_argument("--out", type=Path, default=Path("/app/output/result.json"))
    done = sub.add_parser("finalize")
    done.add_argument("case", type=Path)
    done.add_argument("manifest", type=Path)
    done.add_argument("--input-root", type=Path, default=Path("/input"))
    done.add_argument("--output-root", type=Path, default=Path("/app/output"))
    done.add_argument("--document-out", type=Path, help="also write the edited document at this relative path")
    args = p.parse_args()
    case = load(args.case)
    if args.command == "scaffold":
        dump(args.out, scaffold(case, args.input_root))
        return 0
    args.output_root.mkdir(parents=True, exist_ok=True)
    early = scaffold(case, args.input_root)
    dump(args.output_root / "result.json", early)
    data = load(args.manifest)
    # A bilingual correspondence or descriptive term is useful to an editor but
    # cannot be applied as a same-language replacement rule.
    terms = data.get("terminology", []).copy()
    replacements = []
    for term in data.get("glossary", []):
        if isinstance(term, dict) and all(isinstance(term.get(k), str) and term[k].strip()
                                          for k in ("source", "target")):
            replacements.append(term)
        else:
            terms.append(term)
    data["glossary"] = replacements
    detected = audit_alignment.audit(data)["issues"]
    protected = {"number", "unit", "citation", "formula", "tex_command", "figure_table_equation", "entity_value"}
    blocked = {}
    for finding in detected:
        if finding["kind"] in protected:
            blocked.setdefault(str(finding["id"]), []).append(finding["kind"])
    guarded = []
    for row in data["target"]:
        issues = blocked.get(str(row["id"]))
        if issues and row.get("status", "accepted") == "accepted":
            row["status"] = "rejected"
            row["reason"] = "Protected content changed: " + ", ".join(issues)
            guarded.append(row["id"])
    document, location_errors = bind_document(data, args.input_root)
    polished, changes, rejected, evidence = render(data)
    if document is not None:
        polished = document
    originals = {row["id"]: row["text"] for row in data["source"]}
    shipped = [{**row, "text": originals[row["id"]]}
               if row.get("status") == "rejected" and row["id"] in originals else row
               for row in data["target"]]
    alignment = audit_alignment.audit({**data, "target": shipped})
    errors = location_errors + validate_manifest(data)
    errors.extend(f"{ident}: proposed edit would change protected content" for ident in guarded)
    if document is None and data.get("target_text"):
        if data["target_text"].split() == polished.split():
            polished = data["target_text"]
        else:
            errors.append("target_text differs from the reviewed segments; exported reviewed segments")
    blocking = [x for x in alignment["issues"] if x["kind"] not in {"glossary_variant"}]
    terminology = [{"canonical": x.get("target"), "source": x.get("source"),
                    "disallowed": x.get("disallowed", [])} for x in data.get("glossary", [])]
    queries = []
    sources_by_id = {str(row["id"]): row for row in data["source"]}
    for note in data.get("uncertainties", []):
        item = dict(note) if isinstance(note, dict) else {"query": str(note)}
        ids = item.get("source_ids", [])
        if isinstance(ids, str):
            ids = [ids]
        if not isinstance(ids, list):
            errors.append("source_ids on an author query must be a list")
            ids = []
        if any(str(key) not in sources_by_id for key in ids):
            errors.append("author query references an unknown source segment")
        item["passages"] = [sources_by_id[str(key)] for key in ids if str(key) in sources_by_id]
        if not item.get("query") and not item.get("detail"):
            errors.append("author query needs its unresolved question or detail")
        queries.append(item)
    result = early
    abbreviation_rows = list(data.get("abbreviations", []))
    listed = {v.get("abbreviation") for v in abbreviation_rows if isinstance(v, dict)}
    abbreviation_rows.extend(row for row in abbreviations(polished) if row["abbreviation"] not in listed)
    payload = {"polished_text": polished, "changes": changes, "rejected_changes": rejected,
               "terminology": terminology + terms, "abbreviations": abbreviation_rows, "evidence": evidence}
    for key, value in payload.items():
        if key in fields(case) or key in {"polished_text", "changes", "evidence"}:
            result[key] = fit(case, key, value)
    result["status"] = case_status(case, complete=not errors and not blocking and not queries)
    result["uncertainties"] = (queries + [{"kind": "edit_review", "detail": x} for x in errors] +
                               [{"kind": x["kind"], "detail": json.dumps(x, ensure_ascii=False)} for x in blocking])
    result["change_records"] = [{"action": "language_edit", "accepted": len(changes),
                                  "rejected": len(rejected)},
                                 {"action": "semantic_guard", "issues": len(alignment["issues"])}]
    errors.extend(contract_errors(case, result))
    if errors:
        result["status"] = case_status(case, complete=False)
        result["uncertainties"].extend({"kind": "contract", "detail": x} for x in errors
                                        if not any(x == row.get("detail") for row in result["uncertainties"]))
    dump(args.output_root / "result.json", result)
    with (args.output_root / "polished.md").open("w", encoding="utf-8", newline="") as stream:
        stream.write(polished if document is not None else polished.rstrip() + "\n")
    if args.document_out:
        destination = (args.output_root / args.document_out).resolve()
        if args.document_out.is_absolute() or not destination.is_relative_to(args.output_root.resolve()):
            raise ValueError("--document-out must be relative to --output-root")
        if destination.name in {"result.json", "revision-log.md", "edit-audit.json"}:
            raise ValueError("--document-out cannot overwrite a companion artifact")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((args.output_root / "polished.md").read_bytes())
    dump(args.output_root / "edit-audit.json", {"manifest_errors": errors, "alignment": alignment,
                                               "protected_rejections": [finding for finding in detected
                                                                        if finding.get("id") in guarded]})
    change_lines = ["# Revision log", ""]
    for row in changes:
        change_lines += [f"## {row['id']} — {row['edit_type']}", "", f"- Location: {row['locator']}", f"- Original: {row['original']}",
                         f"- Edited: {row['edited']}", f"- Reason: {row['reason']}", ""]
    for row in rejected:
        change_lines += [f"## {row['id']} — rejected", "", f"- Retained: {row['original']}",
                         f"- Proposed edit: {row['edited']}", f"- Reason: {row['reason']}", ""]
    if queries:
        change_lines += ["## Author queries", ""]
        for item in queries:
            change_lines += [str(item.get("query") or item.get("detail") or item), ""]
            for segment in item["passages"]:
                change_lines += [f"- {segment.get('locator') or segment['id']} — {segment['text']}"]
            change_lines.append("")
    (args.output_root / "revision-log.md").write_text("\n".join(change_lines), encoding="utf-8")
    print(json.dumps({"status": result["status"], "issues": len(blocking),
                      "issue_counts": alignment["issue_counts"], "errors": errors}, ensure_ascii=False))
    return 0 if not errors and not blocking else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"edit workbench: {error}", file=sys.stderr)
        raise SystemExit(2)
