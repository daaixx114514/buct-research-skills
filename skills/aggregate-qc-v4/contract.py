"""Read a case, inventory source files, check a finished result. No external dependencies."""

import codecs
import csv
import hashlib
import json
import math
import os
import platform
import sys
from collections import Counter
from pathlib import Path

from qc import read_table, run


def load(p):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError("Repeated key " + k)
            d[k] = v
        return d

    return json.loads(
        Path(p).read_text(encoding="utf-8-sig"),
        object_pairs_hook=unique,
        parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)),
    )


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    q = p.with_name(p.name + ".tmp")
    q.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    os.replace(q, p)


def inventory(root):
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
            continue
        h = hashlib.sha256()
        with p.open("rb") as f:
            for b in iter(lambda: f.read(1048576), b""):
                h.update(b)
        yield {
            "path": p.relative_to(root).as_posix(),
            "bytes": p.stat().st_size,
            "sha256": h.hexdigest(),
        }


def validate(x, s, k="$"):
    if s is False:
        raise ValueError(k + " forbidden")
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError(k + " not finite")
    if not isinstance(s, dict):
        s = {}
    t = s.get("type")
    actual = {
        int: "integer",
        float: "number",
        str: "string",
        list: "array",
        dict: "object",
        bool: "boolean",
        type(None): "null",
    }[type(x)]
    types = t if isinstance(t, list) else [t]
    if t and actual not in types and not (actual == "integer" and "number" in types):
        raise ValueError(f"{k}: expected {t}, got {actual}")
    if "enum" in s and x not in s["enum"]:
        raise ValueError(k + " invalid enum")
    if "const" in s and x != s["const"]:
        raise ValueError(k + " wrong constant")
    if isinstance(x, dict):
        for key in s.get("required", []):
            if key not in x:
                raise ValueError(f"{k}.{key} missing")
        for key, v in x.items():
            validate(
                v,
                s.get("properties", {}).get(key, s.get("additionalProperties", True)),
                k + "." + key,
            )
    if isinstance(x, list):
        if not s.get("minItems", 0) <= len(x) <= s.get("maxItems", math.inf):
            raise ValueError(k + " wrong length")
        for j, v in enumerate(x):
            validate(v, s.get("items"), f"{k}[{j}]")


def profile(path):
    """Probe, never fix or overwrite. Guessed encodings/dialects require human confirmation."""
    raw = path.read_bytes()
    enc = "utf-8-sig"
    if raw.startswith((codecs.BOM_UTF32_BE, codecs.BOM_UTF32_LE)):
        enc = "utf-32"
    elif raw.startswith((codecs.BOM_UTF16_BE, codecs.BOM_UTF16_LE)):
        enc = "utf-16"
    info = {"probe_encoding": enc, "head_hex": raw[:16].hex()}
    try:
        s = raw.decode(enc, errors="strict")
        info["suspect_chars"] = {
            ascii(c): s.count(c) for c in "\u200b\ufeff\u00a0\ufffdÂÃ−µμ" if c in s
        }
        try:
            sep = csv.Sniffer().sniff(s[:32768], delimiters=",\t;|").delimiter
        except csv.Error:
            sep = "\t" if path.suffix.lower() == ".tsv" else ","
        info["probe_delimiter"] = sep
        h, rows = read_table(raw, enc, sep)
        info.update(header=h, rows=len(rows), fields={})
        for k in h:
            c = Counter(r[k] for _, r in rows)
            info["fields"][k] = {
                "distinct": len(c),
                "blanks": sum(n for v, n in c.items() if not v.strip()),
                "frequent": [[v[:80], n] for v, n in c.most_common(6)],
                "unusual": [
                    [v[:100], n]
                    for v, n in c.items()
                    if v != v.strip() or any(ord(ch) > 127 or ord(ch) < 32 for ch in v)
                ][:25],
                "rare": [[v[:80], n] for v, n in c.items() if n == 1][:8],
            }
    except (UnicodeError, ValueError, csv.Error) as exc:
        info["probe_failed"] = str(exc)
    return info


def at(obj, key):
    if isinstance(key, str) and isinstance(obj, dict) and key in obj:
        return obj[key]
    for part in key.split(".") if isinstance(key, str) else key:
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def artifact(root, rel):
    p = (root / rel).resolve()
    p.relative_to(root.resolve())
    if not p.is_file() or not p.stat().st_size:
        raise ValueError("Missing or empty " + rel)
    return p


def shorthand(contract):
    """Recognize only complete trees of JSON type names. Free prose stays manual."""
    types = {"string", "array", "integer", "number", "null", "object", "boolean"}
    if isinstance(contract, str):
        return {"type": contract} if contract in types else None
    if isinstance(contract, list) and len(contract) == 1:
        schema = shorthand(contract[0])
        if schema:
            return {"type": "array", "items": schema}
    if isinstance(contract, dict) and contract:
        props = {name: shorthand(v) for name, v in contract.items()}
        if all(props.values()):
            return {"type": "object", "required": list(props), "properties": props}
    return None


def check(case, out, spec):
    result = load(artifact(out, "result.json"))
    validate(result, {})
    if (
        type(result.get("case_id")) is not type(case["case_id"])
        or result["case_id"] != case["case_id"]
    ):
        raise ValueError("case_id mismatch")
    keys = spec["keys"]
    if not keys or not isinstance(keys, list):
        raise ValueError("List original contract paths explicitly")
    for key in keys:
        at(result, key)
    for key, typ in spec.get("types", {}).items():
        validate(at(result, key), {"type": typ}, str(key))
    for rel in spec["files"]:
        artifact(out, rel)
    contract = case.get("output_contract")
    mode = "Explicit paths only. Review remaining requirements against the work order."
    if isinstance(contract, dict) and contract.get("type") == "object" and "properties" in contract:
        # Only validate a supplied schema, never guess one from prose or examples.
        try:
            import jsonschema
        except ImportError:
            validate(result, contract)
            mode = "Partial JSON Schema. Check other constraints manually."
        else:
            # Never dereference external schemas from input materials.
            def local_refs(x):
                if isinstance(x, dict):
                    return all(
                        (
                            k not in ("$ref", "$dynamicRef", "$recursiveRef")
                            or str(v).startswith("#")
                        )
                        and local_refs(v)
                        for k, v in x.items()
                    )
                return not isinstance(x, list) or all(map(local_refs, x))

            if not local_refs(contract):
                raise ValueError("Resolve nonlocal schema references offline")
            jsonschema.validate(result, contract)
            mode = "JSON Schema"
    elif isinstance(contract, dict) and "type" not in contract and "properties" not in contract:
        schema = shorthand(contract)
        if schema is not None:
            validate(result, schema)
            mode = "Typed field tree"
        elif isinstance(contract.get("required"), list) and all(
            isinstance(k, str) for k in contract["required"]
        ):
            for k in contract["required"]:
                if k not in result:
                    raise ValueError("Missing required result field: " + k)
    checked = []
    for match in spec.get("compare", []):
        root = Path(match["stage"])
        q = run("verify", root / "source.raw", root / "plan.json", root)
        for report_key, qc_key in match.get("facts", {}).items():
            x, y = at(result, report_key), at(q, qc_key)
            if x != y or type(x) is not type(y):
                raise ValueError(f"Reported {report_key}={x!r} differs from {qc_key}={y!r}")
        from reconcile import check_view

        views = list(match.get("views", []))
        if "file" in match:
            views.append(match)
        checked.append(
            {
                "stage": str(root),
                "facts": match.get("facts", {}),
                "views": [dict(view=v, matched=check_view(root, out, v)) for v in views],
            }
        )
    from reconcile import recount

    tables = [dict(table=x["file"], rows=recount(out, x, result)) for x in spec.get("recount", [])]
    return {
        "recounted": tables,
        "case_id": result["case_id"],
        "review": mode,
        "keys": keys,
        "compared": checked,
        "hashes": list(inventory(out)),
    }


if __name__ == "__main__":
    action, src, dst, *rest = sys.argv[1:]
    src, dst = Path(src), Path(dst)
    case = load(src / "case.json")
    if action == "scan":
        if src.resolve() in dst.resolve().parents:
            raise ValueError("Save the manifest outside input")
    if action == "scan":
        files = list(inventory(src))
        for f in files:
            path = src / f["path"]
            if path.suffix.lower() in {".csv", ".tsv"}:
                f["probe"] = profile(path)
        result = {
            "case_id": case["case_id"],
            "contract": case.get("output_contract"),
            "keys": list(case),
            "python": platform.python_version(),
            "files": files,
        }
        save(dst, result)
        print("case", result["case_id"], "full manifest", dst)
        for entry in files[:50]:
            x = entry.get("probe", {})
            print(
                entry["path"],
                x.get("rows", ""),
                str(x.get("header", x.get("probe_failed", "")))[:360],
            )
    elif action == "check" and len(rest) == 2:
        result = check(case, dst, load(rest[0]))
        save(rest[1], result)
        print(result["review"], len(result["hashes"]), "files")
    else:
        raise ValueError(
            "scan INPUT manifest.json | check INPUT OUTPUT checklist.json verified.json"
        )
