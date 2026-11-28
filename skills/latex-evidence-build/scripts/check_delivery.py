"""Check an actual case result and the files to be handed to its reader."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def pdf_text(path):
    try:
        run = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"],
                             capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return run.stdout.decode("utf-8", "replace") if run.returncode == 0 else None


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(contract, result):
    errors, manual = [], []
    if isinstance(contract, dict) and any(k in contract for k in ("properties", "$schema", "required")):
        for key in contract.get("required", []):
            if key not in result:
                errors.append(f"missing required field: {key}")
        if "properties" in contract or "$schema" in contract:
            try:
                from jsonschema.validators import validator_for
                cls = validator_for(contract)
                cls.check_schema(contract)
                errors.extend(f"{e.json_path}: {e.message}" for e in cls(contract).iter_errors(result))
            except ImportError:
                types = {"string": str, "array": list, "object": dict, "integer": int,
                         "boolean": bool, "number": (int, float)}
                for key, spec in (contract.get("properties") or {}).items():
                    if key not in result or not isinstance(spec, dict):
                        continue
                    kind = spec.get("type")
                    if isinstance(kind, str) and kind in types and not isinstance(result[key], types[kind]):
                        errors.append(f"{key}: expected {kind}")
                    if isinstance(spec.get("enum"), list) and result[key] not in spec["enum"]:
                        errors.append(f"{key}: {result[key]!r} not in {spec['enum']}")
            except Exception as exc:
                manual.append(f"schema validation incomplete: {exc}")
    elif isinstance(contract, dict):
        for key in contract:
            if key not in result:
                errors.append(f"missing contract field: {key}")
        manual.append("field-map descriptions and value types require inspection against the case")
    elif isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                key = item
            elif isinstance(item, dict) and isinstance(item.get("name"), str):
                if item.get("required") is False and item["name"] not in result:
                    continue
                key = item["name"]
                kind = item.get("type")
                if key in result and isinstance(kind, str):
                    types = {"string": (str,), "array": (list,), "object": (dict,), "integer": (int,),
                             "boolean": (bool,), "number": (int, float), "null": (type(None),)}
                    if kind in types and type(result[key]) not in types[kind]:
                        errors.append(f"{key}: expected {kind}")
                    elif kind not in types:
                        manual.append(f"{key}: check case-defined type {kind}")
            else:
                manual.append("inspect the unrecognized field descriptor in the case")
                continue
            if key not in result:
                errors.append(f"missing contract field: {key}")
    else:
        manual.append("inspect the actual contract notation and reconcile every requested item")
    return errors, manual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--artifact", action="append", default=[], help="required file, relative to output")
    parser.add_argument("--artifacts-only", action="store_true",
                        help="local artifact task without result.json or output_contract")
    args = parser.parse_args()
    root = args.output.resolve()
    try:
        case = load(args.case)
        if not isinstance(case, dict):
            raise ValueError("case must be a JSON object")
        errors, manual = [], []
        if args.artifacts_only:
            if "output_contract" in case or not args.artifact:
                raise ValueError("artifact-only checks require explicit files and a case without output_contract")
        else:
            result = load(root / "result.json")
            if not isinstance(result, dict):
                raise ValueError("result must be a JSON object")
            errors, manual = check(case.get("output_contract"), result)
            case_key = next((k for k in ("case_id", "id") if k in case), None)
            if case_key is None or "case_id" not in result or result["case_id"] != case[case_key]:
                errors.append("result.case_id missing or different from the supplied case identifier")
        for name in args.artifact:
            path = (root / name).resolve()
            if Path(name).is_absolute() or not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
                errors.append(f"missing, empty or outside output: {name}")
            elif path.suffix.lower() == ".pdf":
                with path.open("rb") as handle:
                    if handle.read(5) != b"%PDF-":
                        errors.append(f"invalid PDF header: {name}")
                        continue
                text = pdf_text(path)
                if text is None:
                    manual.append(f"{name}: pdftotext unavailable; inspect rendered pages for ?? and [?]")
                else:
                    if re.search(r"\?\?|\[\s*\?\s*\]", text):
                        errors.append(f"{name}: unresolved reference marker (?? or [?]) in the PDF text")
                    if not text.strip():
                        manual.append(f"{name}: no extractable text; check the rendered pages")
    except (OSError, ValueError, TypeError) as exc:
        errors, manual = [str(exc)], []
    print(json.dumps({"errors": errors, "manual_review": manual}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
