#!/usr/bin/env python3
"""Inspect a case contract or check a produced result and artifact paths."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import sys


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def names(value):
    if isinstance(value, list):
        return [item if isinstance(item, str) else item.get("name") or item.get("field")
                for item in value if isinstance(item, (str, dict))]
    if isinstance(value, dict):
        return [key for key, item in value.items()
                if not isinstance(item, dict) or item.get("required", True)]
    return []


def required_fields(contract):
    if isinstance(contract, list):
        found = names(contract)
    elif isinstance(contract, dict):
        if isinstance(contract.get("required"), list):
            found = names(contract["required"])
        else:
            found = []
            for key in ("required_fields", "required_keys", "required_top_level_fields", "required_json_keys", "fields"):
                found.extend(names(contract.get(key)))
            for key in ("result_json", "result.json", "schema", "json_schema"):
                if key in contract:
                    found.extend(required_fields(contract[key]))
    else:
        found = []
    return list(dict.fromkeys(key for key in found
                              if isinstance(key, str) and re.fullmatch(r"[\w.-]+", key)))


def inventory(root):
    return [{"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size}
            for path in sorted(root.rglob("*")) if path.is_file() and not path.is_symlink()]


def safe_artifact(root, relative):
    candidate = PurePosixPath(relative)
    if candidate.is_absolute() or ".." in candidate.parts or "\\" in relative or ":" in relative:
        return False
    target = (root / relative).resolve()
    return target.is_relative_to(root.resolve()) and target.is_file() and target.stat().st_size > 0


def delivery_errors(contract, result):
    properties = contract.get("properties", {}) if isinstance(contract, dict) else {}
    status_schema = properties.get("status", {}) if isinstance(properties, dict) else {}
    enum = status_schema.get("enum") if isinstance(status_schema, dict) else None
    status = result.get("status")
    defaults = ("complete", "completed", "success", "ok", "partial", "blocked", "failed", "unable_to_determine", "refused")
    errors = []
    if status not in (enum if isinstance(enum, list) else defaults):
        errors.append("top-level status must describe the run using the delivery contract")
    if not isinstance(result.get("sources"), (list, dict)) or not result["sources"]:
        errors.append("missing or empty delivery inventory: sources")
    change_field = "change_log" if "change_log" in required_fields(contract) else "change_records"
    if not isinstance(result.get(change_field), (list, dict)) or not result[change_field]:
        errors.append(f"missing or empty delivery inventory: {change_field}")
    if "uncertainties" not in result:
        errors.append("missing uncertainties")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--result", type=Path)
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument("--artifact", action="append", default=[])
    parser.add_argument("--delivery", action="store_true", help="check status and delivery audit metadata")
    args = parser.parse_args()
    case = read(args.case)
    contract = case.get("output_contract")
    fields = list(dict.fromkeys([*required_fields(contract), *args.require]))
    if args.result is None:
        print(json.dumps({"case_id": case.get("case_id", case.get("id")), "required_fields": fields,
                          "output_contract": contract, "case_keys": list(case),
                          "files": inventory(args.case.parent)}, ensure_ascii=False, indent=2))
        return 0
    result = read(args.result)
    if not isinstance(result, dict):
        raise ValueError("result must be a JSON object")
    errors = []
    case_id = case.get("case_id", case.get("id"))
    if "case_id" not in result or (case_id is not None and result["case_id"] != case_id):
        errors.append("case_id missing or differs from the supplied case")
    for name in fields:
        if name in result:
            continue
        value = result
        for part in name.split("."):
            if not isinstance(value, dict) or part not in value:
                errors.append(f"missing field: {name}")
                break
            value = value[part]
    if args.delivery:
        errors.extend(delivery_errors(contract, result))
    for name in args.artifact:
        if not safe_artifact(args.result.parent, name):
            errors.append(f"artifact missing, empty, or unsafe: {name}")
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    return 2 if errors else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, AttributeError) as error:
        print(f"case gate: {error}", file=sys.stderr)
        sys.exit(2)
