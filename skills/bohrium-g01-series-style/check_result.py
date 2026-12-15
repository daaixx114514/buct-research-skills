#!/usr/bin/env python3
"""Optional G01 local result preflight, not a general contract interpreter.

Usage: python3 check_result.py CASE.json OUTPUT --inventory REVIEWED.json
REVIEWED.json lives outside OUTPUT. It is a nonempty object mapping every
reviewed file-reference JSON Pointer in result.json to its independently
expected relative POSIX path, e.g. {"/panels/0/svg":"figures/A.svg",
"/panels/0/png":"figures/A.png","/mapping":"map.json","/style":"style.json"}.
Do not copy paths from the candidate result to manufacture the inventory.

Exit 0 means only these local checks passed. Exit 1: mismatch / invalid file.
Exit 2: unsupported profile or missing validation capability; never a pass.
This does not run the image model, validate scientific content, approve a
draft, certify a schema's completeness or infer file references omitted from
the reviewer's inventory. Review actual rendered files against the sources.
"""
import argparse
import json
import math
from decimal import Decimal
from pathlib import Path
import re
import stat
import sys
import unicodedata
from xml.etree import ElementTree as ET


class Incomplete(Exception):
    """An unsupported case requires independent review instead of a guess."""


def expect(condition, why):
    if not condition:
        raise ValueError(why)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        expect(key not in obj, f"duplicate JSON key: {key!r}")
        obj[key] = value
    return obj


def finite(token):
    n = float(token)
    expect(math.isfinite(n), f"non-finite JSON number: {token}")
    return n


def load(file):
    try:
        obj = json.loads(file.read_text(encoding="utf-8"), object_pairs_hook=unique,
                         parse_constant=finite, parse_float=finite)
        # Reject lone surrogates even when escaped in ASCII JSON strings.
        json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return obj
    except ValueError as exc:
        raise ValueError(f"{file.name}: {exc}") from exc


def exact_case_id(file):
    # The ordinary validation load has already rejected nonfinite values and
    # duplicate keys. Reparse decimal IDs without IEEE-754 precision loss.
    return json.loads(file.read_text(encoding="utf-8"), parse_float=Decimal)["case_id"]


def same_id(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same_id(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same_id(x, y) for x, y in zip(a, b))
    return a == b


def pointer(obj, ptr):
    expect(isinstance(ptr, str) and ptr.startswith("/") and not re.search(r"~(?![01])", ptr),
           f"invalid JSON Pointer: {ptr!r}")
    for part in ptr[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(obj, list):
            expect(re.fullmatch(r"0|[1-9][0-9]*", part) and int(part) < len(obj),
                   f"invalid array index at {ptr!r}")
            obj = obj[int(part)]
        else:
            expect(isinstance(obj, dict) and part in obj, f"missing reference at {ptr!r}")
            obj = obj[part]
    return obj


def safe_path(name):
    expect(isinstance(name, str) and name and not re.search(r"[\\:\x00-\x1f\x7f]", name)
           and all(p not in ("", ".", "..") for p in name.split("/")),
           f"expected a literal contained relative POSIX filename, got {name!r}")
    return name


def all_files(root):
    expect(not root.is_symlink() and root.is_dir(), "OUTPUT must be a real directory")
    found, seen = set(), set()
    def walk(d):
        for p in d.iterdir():
            rel = safe_path(p.relative_to(root).as_posix())
            key = unicodedata.normalize("NFC", rel).casefold()
            expect(key not in seen, f"ambiguous path spelling: {rel}")
            seen.add(key)
            mode = p.lstat().st_mode
            expect(not stat.S_ISLNK(mode), f"symlink is not a delivery artifact: {rel}")
            if stat.S_ISDIR(mode):
                walk(p)
            else:
                expect(stat.S_ISREG(mode) and p.stat().st_size > 0, f"empty or special file: {rel}")
                found.add(rel)
    walk(root)
    return found


def open_artifact(file):
    ext = file.suffix.lower()
    if ext == ".json":
        value = load(file)
        expect(isinstance(value, (list, dict)) and value, f"{file.name}: empty or non-structured JSON")
        return "json"
    if ext == ".svg":
        raw = file.read_text(encoding="utf-8")
        if re.search(r"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet", raw, re.I):
            raise Incomplete(f"{file.name}: SVG declarations require native review")
        svg = ET.fromstring(raw)
        ns = "{http://www.w3.org/2000/svg}"
        expect(svg.tag == ns+"svg", f"{file.name}: not a namespaced SVG")
        if any(e.tag in (ns+"script", ns+"foreignObject") or
               any(k.rsplit("}", 1)[-1] == "href" and not v.startswith("#")
                   for k, v in e.attrib.items()) for e in svg.iter()):
            raise Incomplete(f"{file.name}: embedded or linked resources require native review")
        marks = {ns+k for k in "path rect circle ellipse line polyline polygon text use".split()}
        expect(any(e.tag in marks for e in svg.iter()), f"{file.name}: no SVG graphical elements")
        return "svg"
    if ext == ".png":
        try:
            from PIL import Image
        except ImportError as exc:
            raise Incomplete("Pillow required to verify PNGs") from exc
        try:
            with Image.open(file) as img:
                expect(img.format == "PNG" and img.n_frames == 1, f"{file.name}: expected static PNG")
                img.verify()
            with Image.open(file) as img:
                img.load()
                ranges = img.convert("RGBA").getextrema()
                expect(ranges[-1][1] > 0, f"{file.name}: fully transparent PNG")
                expect(any(lo != hi for lo, hi in ranges), f"{file.name}: uniform PNG")
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError(f"{file.name}: invalid PNG: {exc}") from exc
        return "png"
    raise Incomplete(f"{file.name}: unsupported file type; use the native validator")


def known_keywords(schema, draft, root=False):
    # Deliberately small profile: do not run resolvers or accept unknown
    # vocabulary as if it were already validated. Never resolve even local refs.
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise Incomplete("expected a schema object, not prose or a list")
    simple = set(("title description $comment default examples readOnly writeOnly "
                  "type const enum minimum maximum multipleOf exclusiveMaximum exclusiveMinimum "
                  "minLength maxLength pattern minItems maxItems uniqueItems minProperties "
                  "maxProperties required").split())
    if root:
        simple.add("$schema")
    single = {"additionalProperties", "propertyNames", "not", "if", "then", "else", "items", "contains"}
    many = {"allOf", "anyOf", "oneOf"}
    maps = {"properties", "patternProperties"}
    if draft == 2020:
        single.update(("unevaluatedItems", "unevaluatedProperties"))
        many.add("prefixItems")
        maps.update(("$defs", "dependentSchemas"))
        simple.update(("dependentRequired", "maxContains", "minContains", "deprecated"))
    else:
        maps.add("definitions")
        single.add("additionalItems")
    for k, v in schema.items():
        if k in simple:
            continue
        if k in maps and isinstance(v, dict):
            children = v.values()
        elif k in many or (k == "items" and draft == 7 and isinstance(v, list)):
            if not isinstance(v, list):
                raise Incomplete(f"{k}: expected schema array")
            children = v
        elif k in single:
            children = [v]
        else:
            raise Incomplete(f"unsupported schema keyword: {k!r}; no references/remote retrieval")
        for child in children:
            known_keywords(child, draft)


def contract(case, result):
    schema = case.get("output_contract")
    if not isinstance(schema, dict) or schema.get("type") != "object" or not schema.get("properties"):
        raise Incomplete("output_contract is not an explicit object schema with properties")
    uri = schema.get("$schema")
    drafts = {"https://json-schema.org/draft/2020-12/schema": 2020,
              "http://json-schema.org/draft-07/schema#": 7,
              "https://json-schema.org/draft-07/schema#": 7}
    if not isinstance(uri, str) or uri not in drafts:
        raise Incomplete("unknown or undeclared JSON Schema dialect")
    draft = drafts[uri]
    known_keywords(schema, draft, root=True)
    try:
        import jsonschema
        cls = jsonschema.Draft202012Validator if draft == 2020 else jsonschema.Draft7Validator
    except (ImportError, AttributeError) as exc:
        raise Incomplete(f"missing jsonschema validator for Draft {draft}") from exc
    try:
        cls.check_schema(schema)
        cls(schema).validate(result)
    except jsonschema.exceptions.SchemaError as exc:
        raise Incomplete(f"invalid input schema: {exc.message}") from exc
    except jsonschema.exceptions.ValidationError as exc:
        raise ValueError(f"result.json at {list(exc.absolute_path)}: {exc.message}") from exc
    return draft


def extra_path_pointers(obj, inventory, ptr=""):
    """Other file-like values cannot safely be classified as inputs or outputs."""
    if isinstance(obj, (dict, list)):
        items = obj.items() if isinstance(obj, dict) else enumerate(obj)
        for k, value in items:
            token = str(k).replace("~", "~0").replace("/", "~1")
            yield from extra_path_pointers(value, inventory, ptr + "/" + token)
    elif (isinstance(obj, str) and ptr not in inventory and ptr != "/case_id"
          and obj.lower().endswith((".png", ".svg", ".json"))):
        yield ptr


def audit(case_file, out, inventory_file):
    case, inventory = load(case_file), load(inventory_file)
    expect(isinstance(case, dict) and "case_id" in case, "no case_id in case")
    expect(isinstance(inventory, dict) and inventory, "empty reviewed pointer inventory")
    found = all_files(out)
    expect("result.json" in found, "missing result.json")
    result = load(out/"result.json")
    expect(isinstance(result, dict) and "case_id" in result and
           same_id(exact_case_id(case_file), exact_case_id(out/"result.json")),
           "case_id differs in type or value")
    gate = result.get("release_gate")
    if (result.get("intermediate_only") is True or result.get("status") == "draft-only" or
            (isinstance(gate, dict) and gate.get("status") == "draft-only")):
        raise Incomplete("draft/intermediate marker: not a final result")
    expected = set()
    for ptr, name in inventory.items():
        safe_path(name)
        expect(name != "result.json", "result must not reference itself as an artifact")
        expect(pointer(result, ptr) == name, f"expected {name!r} at {ptr!r}")
        expected.add(name)
    expect(found == expected | {"result.json"},
           f"file inventory differs: {sorted(found ^ (expected | {'result.json'}))}")
    types = {name: open_artifact(out/name) for name in sorted(expected)}
    expect(any(t in ("svg", "png") for t in types.values()), "no figure in inventory")
    draft = contract(case, result)
    unreviewed = list(extra_path_pointers(result, inventory))
    if unreviewed:
        raise Incomplete(f"unreviewed file-like strings at {unreviewed!r}; check source vs delivery paths")
    return {"status": "local-profile-checked", "schema_draft": draft, "files": types,
            "reference_count": len(inventory),
            "scope": "Case ID, supported schema constraints, exact reviewed path inventory, basic file decoding only. Not release approval."}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--inventory", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.case, args.output, args.inventory)
    except (ValueError, OSError, ET.ParseError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 1
    except (Incomplete, RuntimeError, OverflowError, re.error) as exc:
        print(json.dumps({"status": "incomplete", "reason": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
