#!/usr/bin/env python3
"""Scaffold and verify benchmark result.json files without guessing missing facts."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

COMMON_LISTS = {
    "sections", "text_blocks", "tables", "figures", "formulas", "claims",
    "evidence", "uncertainties", "sources", "change_records", "translated_segments",
    "glossary", "findings", "knowledge_points", "anchors", "entities", "edges",
    "aliases", "queries",
}
COMMON_OBJECTS = {"case_identifiers", "paper_card", "translation_result", "coverage"}
ID_KEYS = ("id", "segment_id", "section_id", "node_id", "edge_id", "evidence_id")
ALLOWED_STATUS = {"complete", "partial", "blocked", "failed", "ok", "success"}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def contract_spec(case: dict[str, Any]) -> Any:
    return case.get("output_contract") or case.get("output_schema") or case.get("expected_output") or {}


def field_names(spec: Any) -> list[str]:
    if isinstance(spec, list):
        return [str(x) for x in spec if isinstance(x, str)]
    if not isinstance(spec, dict):
        return []
    for key in ("required_fields", "required", "fields", "keys"):
        value = spec.get(key)
        if isinstance(value, list) and all(isinstance(x, str) for x in value):
            return value
        if isinstance(value, dict):
            return list(value)
    properties = spec.get("properties")
    if isinstance(properties, dict):
        return list(properties)
    ignored = {"description", "artifacts", "files", "schema", "type", "notes", "format"}
    keys = [k for k in spec if k not in ignored]
    return keys if keys and all(isinstance(k, str) for k in keys) else []


def declared_artifacts(case: dict[str, Any]) -> list[str]:
    values: list[Any] = []
    for root in (case, contract_spec(case)):
        if isinstance(root, dict):
            for key in ("artifacts", "files", "required_files", "output_files"):
                if isinstance(root.get(key), list):
                    values.extend(root[key])
    output = []
    for item in values:
        if isinstance(item, str):
            output.append(item)
        elif isinstance(item, dict):
            value = item.get("path") or item.get("file") or item.get("name")
            if value:
                output.append(str(value))
    return list(dict.fromkeys(output))


def property_schemas(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        return {}
    properties = spec.get("properties")
    if isinstance(properties, dict):
        return properties
    fields = spec.get("fields")
    if isinstance(fields, dict):
        return fields
    return {key: value for key, value in spec.items() if isinstance(value, dict) and "type" in value}


def empty_value(name: str, schema: Any = None) -> Any:
    kind = schema.get("type") if isinstance(schema, dict) else None
    if isinstance(kind, list):
        kind = next((x for x in kind if x != "null"), None)
    if kind == "array":
        return []
    if kind == "object":
        return {}
    if kind in {"number", "integer"}:
        return 0
    if kind == "boolean":
        return False
    if name in COMMON_LISTS or name.endswith(("_list", "_records", "_items")):
        return []
    if name in COMMON_OBJECTS or name.endswith(("_map", "_summary")):
        return {}
    if name == "status":
        return "partial"
    if name == "case_id":
        return ""
    return ""


def inventory(input_root: Path) -> list[dict[str, Any]]:
    rows = []
    if not input_root.exists():
        return rows
    for path in sorted(p for p in input_root.rglob("*") if p.is_file()):
        try:
            data = path.read_bytes()
        except OSError:
            continue
        rows.append({"path": path.relative_to(input_root).as_posix(), "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    return rows


def scaffold(case: dict[str, Any], input_root: Path) -> dict[str, Any]:
    spec = contract_spec(case)
    names = field_names(spec)
    schemas = property_schemas(spec)
    result = {name: empty_value(name, schemas.get(name)) for name in names}
    result["case_id"] = case.get("case_id") or case.get("id") or result.get("case_id", "")
    result.setdefault("status", "partial")
    result.setdefault("uncertainties", [{"kind": "work_in_progress", "detail": "Result scaffold created before analysis."}])
    result.setdefault("sources", inventory(input_root))
    result.setdefault("change_records", [{"action": "scaffold", "detail": "Preserved output-contract keys before analysis."}])
    return result


def source_texts(root: Path) -> list[tuple[str, str]]:
    texts = []
    if not root.exists():
        return texts
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".txt", ".md", ".json", ".csv", ".tsv"}:
            try:
                texts.append((path.relative_to(root).as_posix(), path.read_text(encoding="utf-8-sig")))
            except (OSError, UnicodeError):
                pass
    return texts


def walk(value: Any, path: str = "$"):
    if isinstance(value, dict):
        yield path, value
        for key, child in value.items():
            yield from walk(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]")


def verify(case: dict[str, Any], result: dict[str, Any], input_root: Path, output_root: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    spec = contract_spec(case)
    required = field_names(spec)
    schemas = property_schemas(spec)
    for key in required:
        if key not in result:
            errors.append(f"missing contract field: {key}")
        elif result[key] is None:
            errors.append(f"null contract field: {key}")
        elif key in schemas:
            kind = schemas[key].get("type") if isinstance(schemas[key], dict) else None
            kinds = set(kind if isinstance(kind, list) else [kind])
            value = result[key]
            valid = (not kinds or None in kinds or
                     ("object" in kinds and isinstance(value, dict)) or
                     ("array" in kinds and isinstance(value, list)) or
                     ("string" in kinds and isinstance(value, str)) or
                     ("integer" in kinds and isinstance(value, int) and not isinstance(value, bool)) or
                     ("number" in kinds and isinstance(value, (int, float)) and not isinstance(value, bool)) or
                     ("boolean" in kinds and isinstance(value, bool)) or
                     ("null" in kinds and value is None))
            if not valid:
                errors.append(f"{key} has wrong type; expected {kind}")
    expected_case = case.get("case_id") or case.get("id")
    if expected_case and result.get("case_id") != expected_case:
        errors.append("case_id does not match input")
    for key in required:
        if key in COMMON_LISTS and key in result and not isinstance(result[key], list):
            errors.append(f"{key} must be a list")
        if key in COMMON_OBJECTS and key in result and not isinstance(result[key], dict):
            errors.append(f"{key} must be an object")
    status = result.get("status")
    if status and status not in ALLOWED_STATUS:
        warnings.append(f"unrecognized status: {status}")
    uncertainty = result.get("uncertainties", result.get("uncertainty"))
    if status not in {"complete", "ok", "success"} and not uncertainty:
        errors.append("non-complete result needs uncertainty detail")
    if not result.get("change_records"):
        warnings.append("missing change_records audit trail")
    if not result.get("sources") and not result.get("evidence"):
        warnings.append("missing sources/evidence provenance")
    all_ids = []
    coverage = result.get("coverage") if isinstance(result.get("coverage"), dict) else {}
    pages_total = coverage.get("pages_total")
    page_sizes = coverage.get("page_sizes_pt", {}) if isinstance(coverage.get("page_sizes_pt", {}), dict) else {}
    for list_name, rows in result.items():
        if not isinstance(rows, list):
            continue
        local_ids = []
        for row in rows:
            if isinstance(row, dict):
                value = next((row[key] for key in ID_KEYS if row.get(key)), None)
                if value is not None:
                    local_ids.append(str(value))
        for key, count in Counter(local_ids).items():
            if count > 1:
                warnings.append(f"duplicate identifier in {list_name}: {key}")
    for obj_path, obj in walk(result):
        for key in ID_KEYS:
            if key in obj and obj[key]:
                all_ids.append((str(obj[key]), obj_path))
                break
        page = obj.get("page")
        if isinstance(page, int) and page < 1:
            errors.append(f"{obj_path}.page must be 1-based")
        if isinstance(page, int) and isinstance(pages_total, int) and page > pages_total:
            errors.append(f"{obj_path}.page exceeds pages_total")
        for key in ("block_id", "evidence_id"):
            value = obj.get(key)
            match = re.fullmatch(r"p(\d{4})-b\d{3}", str(value)) if value else None
            if match and isinstance(pages_total, int) and int(match.group(1)) > pages_total:
                errors.append(f"{obj_path}.{key} points beyond pages_total")
        bounds = obj.get("bbox_pt")
        if isinstance(bounds, list) and len(bounds) == 4 and all(isinstance(x, (int, float)) for x in bounds):
            x0, y0, x1, y1 = bounds
            if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
                errors.append(f"{obj_path}.bbox_pt is invalid")
            size = page_sizes.get(str(page)) if isinstance(page, int) else None
            if isinstance(size, list) and len(size) == 2 and (x1 > size[0] + 1 or y1 > size[1] + 1):
                errors.append(f"{obj_path}.bbox_pt exceeds page bounds")
        locator = str(obj.get("locator", ""))
        if re.search(r"(?:^|\s)(?:/[A-Za-z]|[A-Za-z]:\\)", locator):
            warnings.append(f"{obj_path}: locator contains an absolute path")
    if coverage.get("backend") and isinstance(result.get("text_blocks"), list) and isinstance(result.get("evidence"), list):
        block_ids = {str(row.get("block_id")) for row in result["text_blocks"]
                     if isinstance(row, dict) and row.get("block_id")}
        evidence_blocks = set()
        for row in result["evidence"]:
            if not isinstance(row, dict):
                continue
            locator = row.get("locator", {})
            value = locator.get("block_id") if isinstance(locator, dict) else None
            if value:
                evidence_blocks.add(str(value))
        for value in sorted(block_ids - evidence_blocks):
            errors.append(f"text block lacks matching evidence anchor: {value}")
        for value in sorted(evidence_blocks - block_ids):
            errors.append(f"evidence points to unknown text block: {value}")
    texts = source_texts(input_root)
    for obj_path, obj in walk(result):
        quote = obj.get("quote") or obj.get("excerpt")
        if not isinstance(quote, str) or not quote.strip():
            continue
        folded = re.sub(r"\s+", " ", quote).strip()
        if len(folded) >= 12 and texts and not any(folded in re.sub(r"\s+", " ", text) for _, text in texts):
            warnings.append(f"{obj_path}: quote not found verbatim in text inputs; verify against PDF/image")
    artifacts = []
    for value in declared_artifacts(case):
        candidate = Path(value)
        safe = not candidate.is_absolute() and ".." not in candidate.parts
        exists = safe and (output_root / candidate).is_file()
        artifacts.append({"path": value, "safe_relative_path": safe, "exists": exists})
        if not safe:
            errors.append(f"unsafe artifact path: {value}")
        elif not exists:
            errors.append(f"missing declared artifact: {value}")
    return {"ok": not errors, "required_fields": required, "errors": errors,
            "warnings": list(dict.fromkeys(warnings)), "artifacts": artifacts,
            "counts": {"ids": len(all_ids), "input_files": len(inventory(input_root))}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inspect_p = sub.add_parser("inspect")
    scaffold_p = sub.add_parser("scaffold")
    verify_p = sub.add_parser("verify")
    for child in (inspect_p, scaffold_p, verify_p):
        child.add_argument("case", type=Path)
    inspect_p.add_argument("--input-root", type=Path, default=Path("/input"))
    scaffold_p.add_argument("--input-root", type=Path, default=Path("/input"))
    scaffold_p.add_argument("--out", type=Path, default=Path("/app/output/result.json"))
    verify_p.add_argument("result", type=Path)
    verify_p.add_argument("--input-root", type=Path, default=Path("/input"))
    verify_p.add_argument("--output-root", type=Path, default=Path("/app/output"))
    verify_p.add_argument("--report", type=Path)
    args = parser.parse_args()
    case = load(args.case)
    if args.command == "inspect":
        value = {"case_id": case.get("case_id") or case.get("id"),
                 "contract_fields": field_names(contract_spec(case)),
                 "declared_artifacts": declared_artifacts(case),
                 "input_inventory": inventory(args.input_root)}
    elif args.command == "scaffold":
        value = scaffold(case, args.input_root)
        dump(args.out, value)
        print(args.out)
        return 0
    else:
        value = verify(case, load(args.result), args.input_root, args.output_root)
        if args.report:
            dump(args.report, value)
        print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0 if value["ok"] else 1
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        print(f"contract tools: {error}", file=sys.stderr)
        raise SystemExit(2)
