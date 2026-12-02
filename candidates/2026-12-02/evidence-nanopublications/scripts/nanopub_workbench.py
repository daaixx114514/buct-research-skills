#!/usr/bin/env python3
"""Validate evidence-bound atomic assertions and build contract-complete nanopublications."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
from xml.etree import ElementTree

import nanopub

CONTROLLED = {
    "has_value", "increases", "decreases", "associated_with", "correlated_with",
    "causes", "inhibits", "activates", "measured_by", "observed_in", "compared_with",
    "has_property", "uses_method", "has_outcome", "not_different_from", "supports",
}
CONFIDENCE = {"direct", "supported", "inference", "conflict"}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def contract_fields(case: dict) -> list[str]:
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
    if kind == "array" or key in {"nanopublications", "records", "assertions", "evidence", "uncertainties", "change_log"}:
        return []
    if kind == "object" or key in {"coverage", "deliverable"}:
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


def inventory(root: Path) -> list[dict]:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        rows.append({"path": path.relative_to(root).as_posix(), "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    return rows


def scaffold(case: dict, root: Path) -> dict:
    result = {key: empty(key, schemas(case).get(key, {})) for key in contract_fields(case)}
    result.update({"case_id": case.get("case_id") or case.get("id", ""), "status": "partial",
                   "uncertainties": [{"kind": "work_in_progress", "detail": "Early result scaffold."}],
                   "sources": inventory(root), "change_records": [{"action": "scaffold"}]})
    return result


def fold(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


XML_SUFFIXES = {".xml", ".jats", ".nxml"}
PARAGRAPH_LOCATOR = re.compile(r"^(?:paragraph\s+|para\.\s+|p#)([\w.-]+)(?=$|[\s,;:])", re.I)


def paragraph_text(path, paragraph_id):
    tree = ElementTree.parse(path)
    matches = [node for node in tree.iter() if node.tag.rsplit("}", 1)[-1] == "p"
               and paragraph_id in (node.get("id"), node.get("{http://www.w3.org/XML/1998/namespace}id"))]
    if len(matches) != 1:
        raise ValueError("original XML paragraph ID is missing or ambiguous")
    return "".join(matches[0].itertext())


def safe_source(root: Path, relative: Any) -> Path | None:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        return None
    path = (root / relative).resolve()
    return path if path.is_relative_to(root.resolve()) and path.is_file() else None


def normalized_records(data: dict) -> list[dict]:
    rows = []
    for raw in data.get("records", []):
        row = json.loads(json.dumps(raw, ensure_ascii=False))
        quantity = row.get("object")
        if (isinstance(quantity, dict) and set(quantity) == {"value", "unit"}
                and type(quantity["value"]) in (str, int, float)
                and str(quantity["value"]).strip() and isinstance(quantity["unit"], str)
                and quantity["unit"].strip()):
            row["object_quantity"] = quantity
            row["object"] = f"{quantity['value']} {quantity['unit']}"
        elif isinstance(quantity, dict) and quantity:
            row["object_structured"] = quantity
            row["object"] = json.dumps(quantity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        semantic = {key: row.get(key) for key in ("subject", "predicate", "object", "statement", "conditions")}
        row.setdefault("id", "np-" + nanopub.digest(semantic)[:16])
        row.setdefault("conditions", {})
        rows.append(row)
    return rows


def audit(records: list[dict], root: Path) -> dict:
    errors, warnings = [], []
    ids = Counter(str(row.get("id", "")) for row in records)
    invalid_indices = []
    semantic_seen: dict[str, str] = {}
    evidence_count = 0
    if not records:
        errors.append("ledger contains no assertions")
    for row_index, row in enumerate(records):
        previous_errors = len(errors)
        rid = str(row.get("id", "?"))
        if ids[rid] > 1:
            errors.append(f"duplicate record id: {rid}")
        for key in ("subject", "predicate", "object", "statement"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                errors.append(f"{rid}: missing {key}")
        if not isinstance(row.get("conditions"), dict):
            errors.append(f"{rid}: conditions must be an object")
        atomicity = row.get("atomicity", {})
        if atomicity.get("decision") not in {"atomic", "split_from_source"} or not atomicity.get("basis"):
            errors.append(f"{rid}: atomicity needs decision and basis")
        predicate = str(row.get("predicate", "")).strip()
        if predicate not in CONTROLLED and not row.get("predicate_iri"):
            errors.append(f"{rid}: uncontrolled predicate needs predicate_iri or controlled label")
        signature = nanopub.digest({key: row.get(key) for key in ("subject", "predicate", "object", "conditions")})
        if signature in semantic_seen:
            errors.append(f"{rid}: duplicate semantic assertion of {semantic_seen[signature]}; merge evidence explicitly")
        confidence = row.get("confidence", {})
        if confidence.get("level") not in CONFIDENCE or not confidence.get("basis"):
            errors.append(f"{rid}: confidence needs level {sorted(CONFIDENCE)} and basis")
        evidence = row.get("evidence", [])
        if not evidence:
            errors.append(f"{rid}: assertion needs evidence")
        locations = set()
        for index, item in enumerate(evidence, 1):
            evidence_count += 1
            prefix = f"{rid}.evidence[{index}]"
            if not all(isinstance(item.get(k), str) and item[k].strip() for k in ("excerpt", "locator")):
                errors.append(f"{prefix}: excerpt and locator required")
            if item.get("support") not in {"direct", "indirect", "conflicting"}:
                errors.append(f"{prefix}: support must be direct/indirect/conflicting")
            source = item.get("source", {})
            source_key = next((source.get(key) for key in ("doi", "iri", "path", "title") if source.get(key)), "")
            locations.add((fold(source_key), fold(item.get("locator", ""))))
            if not source.get("title"):
                errors.append(f"{prefix}: source.title required")
            if not source.get("authors") or not source.get("year"):
                warnings.append(f"{prefix}: source authors/year incomplete")
            source_name = source.get("path")
            original = safe_source(root, source_name)
            text_name = item.get("text_path")
            text_source = safe_source(root, text_name) if text_name else original
            if source_name and original is None:
                errors.append(f"{prefix}: source path is missing or unsafe")
            paragraph_match = PARAGRAPH_LOCATOR.match(fold(item.get("locator", "")))
            paragraph_id = item.get("paragraph_id") or (paragraph_match[1] if paragraph_match else None)
            if text_name and text_source is None:
                errors.append(f"{prefix}: text_path is missing or unsafe")
            if paragraph_id and original and original.suffix.lower() in XML_SUFFIXES:
                if paragraph_match and paragraph_id != paragraph_match[1]:
                    errors.append(f"{prefix}: conflicting XML paragraph IDs")
                else:
                    try:
                        cited_text = paragraph_text(original, paragraph_id)
                    except (ElementTree.ParseError, ValueError, OSError) as error:
                        errors.append(f"{prefix}: {error}")
                    else:
                        if fold(item.get("excerpt", "")) not in fold(cited_text):
                            errors.append(f"{prefix}: excerpt absent from specified XML paragraph {paragraph_id}")
            elif text_source is None or (not text_name and text_source.suffix.lower() not in
                                         {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".html", ".rst"} | XML_SUFFIXES):
                warnings.append(f"{prefix}: excerpt not checked by text matching; review specified locator")
            else:
                try:
                    source_text = text_source.read_text(encoding="utf-8-sig")
                except (OSError, UnicodeError):
                    errors.append(f"{prefix}: cannot read source as UTF-8 text")
                else:
                    if fold(item.get("excerpt", "")) not in fold(source_text):
                        errors.append(f"{prefix}: excerpt absent from indicated source")
            if len(fold(item.get("excerpt", ""))) > 800:
                warnings.append(f"{prefix}: excerpt is broad; reduce to minimum sufficient span")
        if confidence.get("level") == "conflict" and len(locations) < 2:
            errors.append(f"{rid}: conflict needs at least two independently located evidence items")
        if len(errors) > previous_errors:
            invalid_indices.append(row_index)
        else:
            semantic_seen[signature] = rid
    return {"ok": not errors, "errors": list(dict.fromkeys(errors)),
            "warnings": list(dict.fromkeys(warnings)),
            "invalid_record_indices": invalid_indices,
            "counts": {"records": len(records), "evidence": evidence_count,
                       "controlled_predicates": len(CONTROLLED)}}


def jsonld(records: list[dict]) -> dict:
    context = {"np": "http://www.nanopub.org/nschema#", "prov": "http://www.w3.org/ns/prov#",
               "dct": "http://purl.org/dc/terms/", "ev": "urn:paper-evidence:terms:"}
    graph = []
    for row in records:
        base = nanopub.publication_iri(row)
        graph.append({"@id": base, "@type": "np:Nanopublication",
                      "np:hasAssertion": {"@id": base + ":assertion"},
                      "np:hasProvenance": {"@id": base + ":provenance"},
                      "np:hasPublicationInfo": {"@id": base + ":pubinfo"},
                      "ev:recordId": row["id"]})
    return {"@context": context, "@graph": graph}


def contract_errors(case: dict, result: dict) -> list[str]:
    type_map = {"array": list, "object": dict, "string": str, "boolean": bool,
                "integer": int, "number": (int, float)}
    errors = []
    for key in contract_fields(case):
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


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    start = sub.add_parser("scaffold")
    start.add_argument("case", type=Path)
    start.add_argument("--input-root", type=Path, default=Path("/input"))
    start.add_argument("--out", type=Path, default=Path("/app/output/result.json"))
    done = sub.add_parser("finalize")
    done.add_argument("case", type=Path)
    done.add_argument("ledger", type=Path)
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
    ledger = load(args.ledger)
    records = normalized_records(ledger)
    report = audit(records, args.input_root)
    invalid = set(report["invalid_record_indices"])
    accepted = [row for index, row in enumerate(records) if index not in invalid]
    for row in accepted:
        row["nanopub_iri"] = nanopub.publication_iri(row)
    trig, exported = nanopub.emit({"records": accepted})
    (args.output_root / "nanopublications.trig").write_text(trig + "\n", encoding="utf-8")
    dump(args.output_root / "nanopublications.json", {"records": accepted})
    dump(args.output_root / "nanopublications.jsonld", jsonld(accepted))
    report["counts"]["exported"] = exported
    dump(args.output_root / "qa-report.json", report)
    evidence = [{"record_id": row["id"], **item} for row in accepted for item in row.get("evidence", [])]
    artifacts = {"trig": "nanopublications.trig",
                 "json": "nanopublications.json", "jsonld": "nanopublications.jsonld", "qa": "qa-report.json"}
    coverage = {"records": len(records), "exported": exported, "evidence_items": len(evidence)}
    payload = {"nanopublications": accepted, "records": accepted, "assertions": accepted,
               "evidence": evidence, "coverage": coverage, "deliverable": artifacts}
    for key in contract_fields(case):
        if key in payload:
            result[key] = fit(case, key, payload[key])
        elif any(token in key.lower() for token in ("nanopub", "assertion", "record")):
            result[key] = fit(case, key, accepted)
        elif "evidence" in key.lower():
            result[key] = fit(case, key, evidence)
        elif any(token in key.lower() for token in ("deliver", "artifact", "output")):
            result[key] = fit(case, key, artifacts)
    gaps = ledger.get("uncertainties", [])
    if not isinstance(gaps, list):
        gaps = [gaps]
    result.update({"status": "success" if report["ok"] and not report["warnings"] and not gaps else "partial",
                   "uncertainties": (gaps + [{"kind": "validation", "detail": x} for x in report["errors"]] +
                                     [{"kind": "review", "detail": x} for x in report["warnings"]]),
                   "change_records": [{"action": "normalize_atomic_assertions", "count": len(records)},
                                      {"action": "validate_evidence", "count": len(evidence)},
                                      {"action": "serialize", "formats": ["TriG", "JSON", "JSON-LD"]}],
                   "sources": inventory(args.input_root), "quality": report, "artifacts": artifacts})
    type_issues = contract_errors(case, result)
    if type_issues:
        report["errors"].extend(type_issues)
        report["ok"] = False
        result["status"] = "partial"
        result["uncertainties"].extend({"kind": "contract", "detail": x} for x in type_issues)
        dump(args.output_root / "qa-report.json", report)
    dump(args.output_root / "result.json", result)
    print(json.dumps({"status": result["status"], **report}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"nanopub workbench: {error}", file=sys.stderr)
        raise SystemExit(2)
