#!/usr/bin/env python3
"""Optional G01 local result preflight, not a general contract interpreter.

Usage: python3 check_result.py CASE.json OUTPUT --inventory REVIEWED.json
REVIEWED.json lives outside OUTPUT. It is a nonempty object mapping every
reviewed file-reference JSON Pointer in result.json to its independently
expected relative POSIX path, e.g. {"/panels/0/svg":"figures/A.svg",
"/panels/0/png":"figures/A.png","/mapping":"map.json","/style":"style.json"}.
Do not copy paths from the candidate result to manufacture the inventory.
Optional --input-inventory INPUTS.json uses the same mapping for independently
reviewed source references relative to CASE.json's directory. Do not put
these in the output inventory; path checks do not establish provenance.
Optional --render-pairs PAIRS.json independently lists same-panel SVG/PNG
pairs that were exported with the same Inkscape build, fonts and settings:
[{"svg":"/panels/0/svg","png":"/panels/0/png","width":1600,"height":400}].
Use full-page exports at the independently reviewed dimensions.
The checker reports pixel disagreement; inspect differences before changing
scientific content. Cross-renderer exports or other profiles need manual
comparison, not forced re-export. Keep PAIRS.json outside OUTPUT.
Prose contracts, unresolved input paths and unknown profiles need manual
review. Do not remove required sources or change the contract to pass.

Exit 0 means only these local checks passed. Exit 1: mismatch / invalid file.
Exit 2: unsupported profile or missing validation capability; never a pass.
This does not run the image model, validate scientific content, approve a
draft, certify a schema's completeness or infer file references omitted from
the reviewer's inventory. Review actual rendered files against the sources.
"""
import argparse
import base64
import binascii
import io
import json
import math
from decimal import Decimal
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time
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


def check_png(source, name, remaining=None):
    """Path for a delivered PNG, bytes and a pixel budget for an SVG part."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise Incomplete("Pillow required to verify PNGs") from exc
    def opened():
        return Image.open(io.BytesIO(source) if remaining is not None else source)
    try:
        with opened() as img:
            expect(img.format == "PNG" and img.n_frames == 1, f"{name}: expected static PNG")
            pixels = img.width * img.height
            if remaining is not None and pixels > min(4096**2, remaining):
                raise Incomplete(f"{name}: embedded PNG pixel budget exceeded")
            img.verify()
        with opened() as img:
            img.load()
            ranges = img.convert("RGBA").getextrema()
            expect(ranges[-1][1] > 0, f"{name}: fully transparent PNG")
            if remaining is None:  # Single-color component artwork can be legitimate.
                expect(any(lo != hi for lo, hi in ranges), f"{name}: uniform PNG")
        return pixels
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"{name}: invalid PNG: {exc}") from exc


def svg_resources(svg, ns, name):
    """Check static <image> PNGs; never resolve URLs or open linked files."""
    prefix = "data:image/png;base64,"
    pixels, count = 4 * 4096**2, 0
    active = {ns+k for k in "script foreignObject animate animateMotion animateTransform set".split()}
    for e in svg.iter():
        if e.tag in active or "{http://www.w3.org/XML/1998/namespace}base" in e.attrib:
            raise Incomplete(f"{name}: active content or xml:base requires native review")
        css = ["".join(e.itertext())] if e.tag == ns+"style" else []
        links = []
        for k, v in e.attrib.items():
            local = k.rsplit("}", 1)[-1]
            if local == "href":
                links.append((k, v))
            elif local.lower().startswith("on"):
                raise Incomplete(f"{name}: event attributes require native review")
            else:
                css.append(v)
        for s in css:
            rest = re.sub(r"""url\(\s*(['"]?)#[\w.:-]+\1\s*\)""", "", s, flags=re.I)
            if re.search(r"url\s*\(|@import|\\|/\*", rest, re.I):
                raise Incomplete(f"{name}: linked or complex CSS requires native review")
        if not links:
            expect(e.tag != ns+"image", f"{name}: missing image source")
            continue
        if len(links) != 1:
            raise Incomplete(f"{name}: ambiguous hrefs require native review")
        k, v = links[0]
        if v.startswith("#") and e.tag != ns+"image":
            continue
        if (e.tag != ns+"image" or k not in ("href", "{http://www.w3.org/1999/xlink}href")
                or not v.startswith(prefix)):
            raise Incomplete(f"{name}: linked or unsupported image resource requires native review")
        count += 1
        if count > 256 or len(v)-len(prefix) > 16*1024**2:
            raise Incomplete(f"{name}: embedded PNG byte or count budget exceeded")
        try:
            data = base64.b64decode(v[len(prefix):], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"{name}: invalid PNG base64") from exc
        expect(data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"), f"{name}: invalid PNG ending")
        pixels -= check_png(data, f"{name} image {count}", pixels)


def open_artifact(file):
    ext = file.suffix.lower()
    if ext == ".md":
        if file.stat().st_size > 1024**2:
            raise Incomplete(f"{file.name}: Markdown exceeds 1 MiB local profile")
        value = file.read_text(encoding="utf-8-sig")
        expect(value.strip() and "\0" not in value, f"{file.name}: empty or binary Markdown")
        return "md"
    if ext == ".json":
        value = load(file)
        expect(isinstance(value, (list, dict)) and value, f"{file.name}: empty or non-structured JSON")
        return "json"
    if ext == ".svg":
        if file.stat().st_size > 32*1024**2:
            raise Incomplete(f"{file.name}: SVG exceeds 32 MiB local profile")
        raw = file.read_text(encoding="utf-8")
        if re.search(r"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet", raw, re.I):
            raise Incomplete(f"{file.name}: SVG declarations require native review")
        svg = ET.fromstring(raw)
        ns = "{http://www.w3.org/2000/svg}"
        expect(svg.tag == ns+"svg", f"{file.name}: not a namespaced SVG")
        svg_resources(svg, ns, file.name)
        marks = {ns+k for k in "path rect circle ellipse line polyline polygon text use".split()}
        expect(any(e.tag in marks for e in svg.iter()), f"{file.name}: no SVG graphical elements")
        return "svg"
    if ext == ".png":
        check_png(file, file.name)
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
          and obj.lower().endswith((".png", ".svg", ".json", ".md"))):
        yield ptr


def rendered_pairs(path, out, inventory, types):
    plan = load(path)
    expect(isinstance(plan, list) and plan, "render pair plan must be a nonempty array")
    if len(plan) > 24:
        raise Incomplete("render pair plan exceeds local limit of 24")
    verified, seen, pixels = [], set(), 0
    for entry in plan:
        expect(isinstance(entry, dict) and entry.keys() == {"svg", "png", "width", "height"},
               "each render pair requires svg, png, width, height")
        svg_ptr, png_ptr, w, h = (entry[k] for k in ("svg", "png", "width", "height"))
        expect(isinstance(svg_ptr, str) and isinstance(png_ptr, str), "pair references must be pointers")
        svg, png = inventory.get(svg_ptr), inventory.get(png_ptr)
        expect(types.get(svg) == "svg" and types.get(png) == "png",
               "render pair must reference an inventoried SVG and PNG")
        expect(png not in seen, f"{png}: duplicate PNG in render pair plan")
        seen.add(png)
        expect(type(w) is int and type(h) is int and 0 < w and 0 < h, "invalid pair dimensions")
        if max(w, h) > 8192:
            raise Incomplete("render pair dimension exceeds local limit")
        pixels += w*h
        if w*h > 16*1024**2 or pixels > 48*1024**2:
            raise Incomplete("render pair pixel budget exceeded")
        verified.append((svg, png, w, h))
    from PIL import Image, ImageChops
    inkscape = shutil.which("inkscape")
    if inkscape is None:
        raise Incomplete("Inkscape missing for same-renderer comparison")
    deadline = time.monotonic() + 60
    with tempfile.TemporaryDirectory(prefix="series-proof-") as folder:
        tmp = Path(folder)/"independent.png"
        for svg, png, w, h in verified:
            with Image.open(out/png) as delivered:
                expect(delivered.size == (w, h), f"{png}: expected {w}x{h}, got {delivered.size}")
                a = delivered.convert("RGBA")
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise Incomplete("render pair deadline exceeded")
            try:
                proc = subprocess.run([inkscape, str((out/svg).resolve()), "--export-area-page",
                                       "--export-width", str(w), "--export-height", str(h),
                                       "--export-filename", str(tmp)],
                                      capture_output=True, timeout=min(15, remaining), cwd=folder)
            except subprocess.TimeoutExpired as exc:
                raise Incomplete(f"{svg}: comparison timed out") from exc
            if proc.returncode or not tmp.is_file():
                raise Incomplete(f"{svg}: comparison renderer failed; verify native export")
            with Image.open(tmp) as remade:
                if remade.size != (w, h):
                    raise Incomplete(f"{svg}: renderer produced a different output size")
                b = remade.convert("RGBA")
            tmp.unlink()
            # Ignore RGB beneath pixels fully transparent in both files.
            # Keep alpha differences and RGB of partially/fully visible pixels.
            dr, dg, db, da = ImageChops.difference(a,b).split()
            visible = ImageChops.lighter(a.getchannel("A"), b.getchannel("A")).point(
                [0] + [255] * 255)
            color = ImageChops.lighter(ImageChops.lighter(dr,dg),db)
            changed = ImageChops.lighter(ImageChops.multiply(color, visible), da)
            area = changed.getbbox()
            if area:
                n = w*h-changed.histogram()[0]
                raise ValueError(f"{png}: differs from {svg} at {n:,} pixels, bbox={area}; "
                                 "check stale/wrong-panel export or renderer settings")
    return [{"svg": svg, "png": png, "width": w, "height": h} for svg, png, w, h in verified]


def audit(case_file, out, inventory_file, input_inventory_file=None, pair_plan=None):
    case, inventory = load(case_file), load(inventory_file)
    expect(isinstance(case, dict) and "case_id" in case, "no case_id in case")
    expect(isinstance(inventory, dict) and inventory, "empty reviewed pointer inventory")
    inputs = load(input_inventory_file) if input_inventory_file is not None else {}
    expect(isinstance(inputs, dict) and not (inputs.keys() & inventory.keys()),
           "input inventory must be an object with disjoint source pointers")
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
    if inputs:
        root, output_root = case_file.parent.resolve(strict=True), out.resolve(strict=True)
        for ptr, name in inputs.items():
            safe_path(name)
            expect(pointer(result, ptr) == name, f"expected input {name!r} at {ptr!r}")
            file = root
            for part in name.split("/"):
                file = file / part
                expect(not file.is_symlink(), f"symlink in source path: {name}")
            expect(file.is_file() and file.stat().st_size > 0 and output_root not in file.parents,
                   f"missing, empty or output-only input: {name}")
    types = {name: open_artifact(out/name) for name in sorted(expected)}
    expect(any(t in ("svg", "png") for t in types.values()), "no figure in inventory")
    unreviewed = list(extra_path_pointers(result, inventory.keys() | inputs.keys()))
    if unreviewed:
        raise Incomplete(f"unreviewed file-like strings at {unreviewed!r}; check source vs delivery paths")
    pairs = rendered_pairs(pair_plan, out, inventory, types) if pair_plan is not None else []
    try:
        draft = contract(case, result)
    except Incomplete as exc:
        raise Incomplete(f"{exc}. Reviewed inventory and basic decoding completed for "
                         f"{len(types)} files, {len(pairs)} render pairs matched. "
                         "Check required fields and types against the original contract.") from exc
    return {"status": "local-profile-checked", "schema_draft": draft, "files": types,
            "matched_render_pairs": pairs,
            "reference_count": len(inventory), "input_reference_count": len(inputs),
            "scope": "Case ID, supported schema constraints, exact reviewed path inventory, basic file decoding and any explicitly selected same-renderer pairs only. Not release approval."}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--input-inventory", type=Path)
    parser.add_argument("--render-pairs", type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.case, args.output, args.inventory, args.input_inventory, args.render_pairs)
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
