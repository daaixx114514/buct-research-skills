#!/usr/bin/env python3
"""Read-only case inventory for G01: contract, inputs and optional tool hints.

Usage: python3 scan.py [--input /input] [--out /app/work/scan.json]

Writes a JSON inventory and prints a short digest. Never modifies /input and
does not call any model or renderer. Standard library only; PNG size is read
from the IHDR header, SVG facts come from the XML tree when it parses.
"""
import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

SVG_NS = "{http://www.w3.org/2000/svg}"


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as data:
        for block in iter(lambda: data.read(262144), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    raw = path.read_text(encoding="utf-8-sig")
    return json.loads(raw)


def kind_of(path):
    ext = path.suffix.lower()
    return {".svg": "svg", ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg",
            ".json": "json", ".md": "markdown", ".txt": "text",
            ".csv": "csv", ".yaml": "yaml", ".yml": "yaml"}.get(ext, ext.lstrip(".") or "none")


def svg_info(path):
    info = {"kind": "svg"}
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, UnicodeError) as exc:
        info["parse_error"] = str(exc)[:160]
        return info
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    body = list(root.iter())
    counts = {}
    for e in body:
        counts[tag(e)] = counts.get(tag(e), 0) + 1
    texts = []
    for e in body:
        if tag(e) == "text":
            s = "".join(e.itertext()).strip()
            if s:
                texts.append(s)
    ids = [e.get("id") for e in body if e.get("id")]
    info.update({
        "root": tag(root),
        "viewBox": root.get("viewBox"),
        "width": root.get("width"),
        "height": root.get("height"),
        "elements": {k: v for k, v in sorted(counts.items()) if k in (
            "g", "rect", "circle", "ellipse", "line", "path", "polygon", "polyline",
            "text", "tspan", "image", "use", "symbol", "defs", "marker", "clipPath",
            "mask", "linearGradient", "radialGradient", "style", "filter", "foreignObject", "script")},
        "ids": ids[:80],
        "id_count": len(ids),
        "text_count": len(texts),
        "texts": texts[:60],
    })
    raw = path.read_text(encoding="utf-8", errors="replace")
    info["has_inline_style_attr"] = "style=" in raw
    info["has_external_ref"] = bool(re.search(r"(?:href|src)\s*=\s*[\"'](?:https?:|//|/)", raw))
    info["has_doctype_or_entity"] = bool(re.search(r"<!DOCTYPE|<!ENTITY", raw, re.I))
    return info


def png_info(path):
    info = {"kind": "png"}
    with path.open("rb") as f:
        head = f.read(33)
    if len(head) >= 24 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        w, h, depth, ctype = struct.unpack(">IIBB", head[16:26])
        info.update({"width": w, "height": h, "bit_depth": depth, "color_type": ctype})
    else:
        info["parse_error"] = "not a PNG header"
    return info


def jpeg_info(path):
    info = {"kind": "jpeg"}
    try:
        data = path.read_bytes()
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                info.update({"width": w, "height": h})
                break
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + seg
    except (OSError, struct.error):
        info["parse_error"] = "cannot read size"
    return info


def digest(scan):
    lines = []
    lines.append("case_id: %r (%s)" % (scan.get("case_id"), scan.get("case_id_type")))
    if scan.get("title"):
        lines.append("title: %s" % scan["title"])
    contract = scan.get("output_contract")
    if contract is not None:
        text = json.dumps(contract, ensure_ascii=False, indent=1)
        lines.append("output_contract:")
        lines += ["  " + row for row in text.splitlines()[:80]]
    lines.append("input files (%d):" % len(scan["files"]))
    for f in scan["files"]:
        extra = ""
        if f["kind"] == "svg":
            extra = " viewBox=%s texts=%s ids=%s images=%s" % (
                f.get("viewBox"), f.get("text_count"), f.get("id_count"), f.get("elements", {}).get("image", 0))
        elif f["kind"] in ("png", "jpeg"):
            extra = " %sx%s" % (f.get("width"), f.get("height"))
        lines.append("  %8d  %-46s %-6s%s" % (f["bytes"], f["path"], f["kind"], extra))
    for d in scan.get("json_files", []):
        lines.append("json %s keys: %s" % (d["path"], ", ".join(d.get("keys", []))))
    if scan.get("task_md"):
        lines.append("task.md: %d chars" % len(scan["task_md"]))
    if scan.get("resources"):
        lines.append("resources.yaml found: %s" % scan["resources"].get("path"))
    if scan.get("warnings"):
        lines += ["WARN: " + w for w in scan["warnings"]]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    root = args.input
    if not root.is_dir():
        print("scan: input directory not found: %s" % root, file=sys.stderr)
        return 2
    scan = {"input": str(root), "files": [], "warnings": []}
    files = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    if len(files) > 400:
        scan["warnings"].append("more than 400 files; listing first 400 only")
        files = files[:400]
    for p in files:
        rel = p.relative_to(root).as_posix()
        if "__pycache__" in p.parts:
            continue
        entry = {"path": rel, "bytes": p.stat().st_size, "sha256": sha256(p)[:16], "kind": kind_of(p)}
        try:
            if entry["kind"] == "svg":
                entry.update(svg_info(p))
            elif entry["kind"] == "png":
                entry.update(png_info(p))
            elif entry["kind"] == "jpeg":
                entry.update(jpeg_info(p))
        except OSError as exc:
            entry["parse_error"] = str(exc)[:120]
        scan["files"].append(entry)

    scan["json_files"] = []
    for p in files:
        if p.suffix.lower() != ".json" or p.name == "case.json":
            continue
        try:
            obj = read_json(p)
            rel = p.relative_to(root).as_posix()
            entry = {"path": rel, "keys": list(obj)[:30] if isinstance(obj, dict) else ["<%s>" % type(obj).__name__]}
            if len(json.dumps(obj, ensure_ascii=False)) <= 1500:
                entry["value"] = obj
            scan["json_files"].append(entry)
        except (ValueError, OSError, UnicodeError) as exc:
            scan["warnings"].append("cannot parse %s: %s" % (p.name, str(exc)[:80]))

    case_path = root / "case.json"
    if case_path.is_file():
        try:
            case = read_json(case_path)
            scan["case_id"] = case.get("case_id")
            scan["case_id_type"] = type(case.get("case_id")).__name__
            scan["title"] = case.get("title")
            scan["case_keys"] = list(case)
            scan["output_contract"] = case.get("output_contract")
        except (ValueError, OSError, UnicodeError) as exc:
            scan["warnings"].append("cannot parse case.json: %s" % str(exc)[:120])
    else:
        scan["warnings"].append("case.json not found in input directory")

    task = root / "task.md"
    if task.is_file():
        scan["task_md"] = task.read_text(encoding="utf-8-sig", errors="replace")

    for cand in (root / "environment" / "resources.yaml", root / "resources.yaml",
                 root.parent / "environment" / "resources.yaml", Path("/app/environment/resources.yaml")):
        if cand.is_file():
            try:
                scan["resources"] = {"path": str(cand), "text": cand.read_text(encoding="utf-8-sig", errors="replace")[:6000]}
            except OSError as exc:
                scan["warnings"].append("cannot read %s: %s" % (cand, exc))
            break

    out = args.out
    if out is None:
        print(digest(scan))
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(scan, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(digest(scan))
    print("scan written: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
