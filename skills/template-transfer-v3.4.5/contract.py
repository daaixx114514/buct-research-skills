"""Read a case, inventory source files, check a finished result. No external dependencies."""

import hashlib
import json
import math
import os
import platform
import sys
from pathlib import Path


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
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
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
        yield dict(
            path=p.relative_to(root).as_posix(),
            bytes=p.stat().st_size,
            sha256=h.hexdigest(),
        )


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


def check(case, out, spec):
    r = load(out / "result.json")
    if (
        type(r.get("case_id")) != type(case["case_id"])
        or r.get("case_id") != case["case_id"]
    ):
        raise ValueError("case_id mismatch")
    required = spec["keys"]
    if not required or not isinstance(required, list):
        raise ValueError("List original contract keys explicitly")
    for field in required:
        v = r
        for part in field.split("."):
            v = v[int(part)] if isinstance(v, list) else v[part]
    for rel in spec["files"]:
        p = (out / rel).resolve()
        p.relative_to(out.resolve())
        if not p.is_file() or not p.stat().st_size:
            raise ValueError("Missing or empty " + rel)
    validate(r, {})
    schema = case.get("output_contract", {})
    mode = "check semantic contract manually"
    if (
        isinstance(schema, dict)
        and schema.get("type") == "object"
        and "properties" in schema
    ):
        try:
            import jsonschema
        except ImportError:
            validate(r, schema)
            mode = "partial JSON Schema, review other constraints"
        else:

            def local(x):
                if isinstance(x, dict):
                    return all(
                        (
                            k not in ("$ref", "$recursiveRef", "$dynamicRef")
                            or str(v).startswith("#")
                        )
                        and local(v)
                        for k, v in x.items()
                    )
                return not isinstance(x, list) or all(map(local, x))

            if not local(schema):
                raise ValueError("resolve schema references offline")
            jsonschema.validate(r, schema)
            mode = "JSON Schema"
    return dict(
        case_id=r["case_id"], review=mode, keys=required, hashes=list(inventory(out))
    )


if __name__ == "__main__":
    action, src, dst, *rest = sys.argv[1:]
    src, dst = Path(src), Path(dst)
    if not src.is_dir():
        raise SystemExit(f"Missing input directory: {src}")
    provided = (src / "case.json").is_file()
    c = load(src / "case.json") if provided else {}
    if not isinstance(c, dict):
        raise SystemExit("case.json must be a JSON object")
    if action == "scan":
        result = dict(
            case_id=c.get("case_id"),
            mode="case"
            if provided
            else "inventory only: no case.json; check the task brief",
            contract=c.get("output_contract"),
            keys=list(c),
            python=platform.python_version(),
            files=list(inventory(src)),
        )
        save(dst, result)
        print(json.dumps(result, ensure_ascii=False)[:4500])
    elif action == "check":
        if not provided or "case_id" not in c:
            raise SystemExit(
                "Official contract unavailable. Use the brief and review.py. Do not invent case_id."
            )
        result = check(c, dst, load(rest[0]))
        save(rest[1], result)
        print(result["review"], len(result["hashes"]), "files")
    else:
        raise ValueError(
            "scan INPUT manifest.json | check INPUT OUTPUT checklist.json verified.json"
        )
