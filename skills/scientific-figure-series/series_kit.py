#!/usr/bin/env python3
"""Pack and replay self-contained, explicitly selected SVG arrow markers."""
import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
Q = lambda name: "{" + SVG + "}" + name
ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*\Z")
SLOTS = {"start", "mid", "end"}
GRAPHICS = {"path", "line", "polyline", "polygon"}
PROPS = set("id fill stroke fill-rule stroke-width stroke-linecap stroke-linejoin stroke-miterlimit stroke-dasharray stroke-dashoffset fill-opacity stroke-opacity opacity transform".split())
ATTRS = {
    "marker": set("viewBox refX refY markerWidth markerHeight markerUnits orient preserveAspectRatio overflow".split()),
    "g": set(), "path": {"d"}, "polygon": {"points"}, "polyline": {"points"},
    "line": {"x1", "x2", "y1", "y2"}, "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"}, "rect": {"x", "y", "width", "height", "rx", "ry"},
}
VALUE = re.compile(r"[A-Za-z0-9_# .,+%()\t\n\r-]+\Z")
UNSAFE = re.compile(r"url\s*\(|https?[:/]|javascript|data:|file:", re.I)
IMG = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".gif", ".bmp"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def obj(data):
    require(isinstance(data, dict), "expected JSON object")
    return data


def id_ok(value):
    return isinstance(value, str) and ID.fullmatch(value)


def path_ok(value):
    require(isinstance(value, str) and value and "\\" not in value and
            re.fullmatch(r"[A-Za-z0-9_./ -]+", value) and
            all(p not in ("", ".", "..") for p in value.split("/")),
            "expected a safe relative path")
    return PurePosixPath(value)


def local_path(base, value):
    path = base.joinpath(*path_ok(value).parts)
    require(path.resolve().is_relative_to(base.resolve()), "path escapes its base")
    return path


def output_path(value):
    # Output anchored to the caller's working directory, never to a kit value.
    return local_path(Path.cwd(), value)


def write_new(path, data):
    with path.open("xb") as f:
        f.write(data)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON field: " + key)
        result[key] = value
    return result


def json_read(path):
    return obj(json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=unique_pairs,
                          parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s))))


def svg_parse(raw, expected):
    # UTF-8 only; reject all declarations that could define/expand entities.
    s = raw.decode("utf-8-sig")
    require(not re.search(r"<!\s*(DOCTYPE|ENTITY)", s, re.I),
            "DTD/entity declarations are not allowed")
    require(not re.search(r"<\?(?!xml\s)", s, re.I), "processing instructions are not allowed")
    root = ET.fromstring(s, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    require(root.tag == Q(expected), "unexpected SVG root element")
    return root


def svg_read(path):
    return svg_parse(Path(path).read_bytes(), "svg")


def ids_in(root):
    index = {}
    for e in root.iter():
        if "id" in e.attrib:
            i = e.get("id")
            require(i not in index, "duplicate SVG ID: " + i)
            index[i] = e
    return index


# The kit stores a standalone marker, not its original author's stylesheet.
# Hold that paint tree independent of broad rules in the receiving figure.
PAINT = {
    "fill": "black", "stroke": "none", "fill-rule": "nonzero", "stroke-width": "1",
    "stroke-linecap": "butt", "stroke-linejoin": "miter", "stroke-miterlimit": "4",
    "stroke-dasharray": "none", "stroke-dashoffset": "0",
    "fill-opacity": "1", "stroke-opacity": "1",
}


def pinned_paint(e, root):
    props = {k: e.get(k, v if e is root else "inherit") for k, v in PAINT.items()}
    props["opacity"] = e.get("opacity", "1")  # not inherited
    props["marker"] = "none"
    props["display"] = "inline"
    return ";".join(k + ":" + v + " !important" for k, v in props.items()) + ";"


def marker_check(root):
    require(root.tag == Q("marker") and len(root), "expected nonempty SVG marker")
    for e in root.iter():
        tag = e.tag.split("}")[-1] if isinstance(e.tag, str) else ""
        require(tag in ATTRS and e.tag == Q(tag) and (tag != "marker" or e is root),
                "marker contains unsupported element")
        require(not (e.text or "").strip() and (e is root or not (e.tail or "").strip()),
                "marker contains non-whitespace text")
        for k, v in e.attrib.items():
            require(k in (PROPS | ATTRS[tag]) and VALUE.fullmatch(v) and not UNSAFE.search(v),
                    "unsupported marker attribute: " + k)
            if k == "id":
                require(id_ok(v), "invalid SVG ID in marker")
    ids_in(root)


def assets_check(assets):
    for alias, row in obj(assets).items():
        require(id_ok(alias) and set(obj(row)) == {"path", "sha256"}, "invalid asset descriptor")
        path = path_ok(row["path"])
        require(path.suffix.lower() in IMG, "asset must be a raster file")
        require(isinstance(row["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", row["sha256"]),
                "invalid asset SHA-256")


def kit_check(kit):
    require(set(kit) == {"schema", "markers", "roles", "tokens", "assets"} and
            kit["schema"] == "svg-series-kit-v1", "invalid kit schema")
    for k, v in obj(kit["tokens"]).items():
        require(id_ok(k) and isinstance(v, str) and VALUE.fullmatch(v) and not UNSAFE.search(v),
                "invalid style token")
    for name, role in obj(kit["roles"]).items():
        require(id_ok(name) and set(obj(role)) <= SLOTS, "invalid role/slot")
        for alias in role.values():
            require(alias is None or (id_ok(alias) and alias in obj(kit["markers"])),
                    "unknown marker alias")
    for key, data in obj(kit["markers"]).items():
        require(id_ok(key) and isinstance(data, str), "invalid marker alias or markup")
        marker_check(svg_parse(data.encode(), "marker"))
    assets_check(kit["assets"])


def hash_asset(base, rel):
    path = local_path(base, rel)
    require(path.is_file(), "asset not found: " + rel)
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def pack(example, spec_path, result):
    spec = json_read(spec_path)
    require(set(spec) <= {"markers", "tokens", "roles", "assets"}, "unknown spec field")
    root = svg_read(example)
    index = ids_in(root)
    out = output_path(result)
    markers = {}
    for alias, source_id in obj(spec.get("markers", {})).items():
        require(id_ok(source_id) and source_id in index, "source marker not found")
        source = index[source_id]
        # Restore the attribute-only representation when re-packing. Keep
        # arbitrary inline CSS unsupported, including any edits to the pins.
        if source.tag == Q("marker"):
            for part in source.iter():
                if "style" in part.attrib and part.get("style") == pinned_paint(part, source):
                    del part.attrib["style"]
        marker_check(source)
        source.tail = None
        markers[alias] = ET.tostring(source, encoding="unicode")
    assets = {}
    for alias, rel in obj(spec.get("assets", {})).items():
        require(path_ok(rel).suffix.lower() in IMG, "asset must be a raster file")
        assets[alias] = {"path": rel, "sha256": hash_asset(out.parent, rel)}
    kit = dict(schema="svg-series-kit-v1", markers=markers, tokens=spec.get("tokens", {}),
               roles=spec.get("roles", {}), assets=assets)
    kit_check(kit)
    write_new(out, (json.dumps(kit, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode())


def check_relocation(root, destination, out):
    """Only allow simple, directory-independent references when moving an SVG."""
    if Path(destination).absolute().parent.resolve() == out.parent.resolve():
        return

    def stop(what):
        raise ValueError("cross-directory apply: " + what +
                         "; embed approved assets or write beside the input SVG")

    def local(value):
        return value.strip().lower().startswith(("#", "data:"))

    def css(value):
        # Deliberately a small profile, not a general CSS or URL resolver.
        if "\\" in value:
            stop("CSS escapes require native review")
        value = re.sub(r"/\*.*?\*/", "", value, flags=re.S)
        if re.search(r"@import\b", value, re.I):
            stop("CSS @import requires native review")
        for start in re.finditer(r"url\s*\(\s*", value, re.I):
            match = re.match(r"""(?:"([^"]*)"|'([^']*)'|([^()'"\s]+))\s*\)""",
                             value[start.end():])
            if not match or not local(next(v for v in match.groups() if v is not None)):
                stop("external or ambiguous CSS url()")

    for element in root.iter():
        if element.tag == Q("style"):
            css("".join(element.itertext()))
        for key, value in element.attrib.items():
            if key == "{http://www.w3.org/XML/1998/namespace}base":
                stop("xml:base requires native review")
            if key.rsplit("}", 1)[-1] == "href":
                if not local(value):
                    stop("external href")
            else:
                css(value)


def apply(kit_path, destination, mapping_path, result):
    kit = json_read(kit_path)
    kit_check(kit)
    root = svg_read(destination)
    out = output_path(result)
    check_relocation(root, destination, out)
    index = ids_in(root)
    mapping = json_read(mapping_path)
    used = {}
    changes = []
    # Also avoid binding an already-present but unresolved local reference.
    occupied = set(index)
    for element in root.iter():
        for s in [*element.attrib.values(), element.text or ""]:
            occupied.update(re.findall(r"#([A-Za-z_][A-Za-z0-9_.-]*)", s))
    for target, role in sorted(mapping.items()):
        require(id_ok(target) and target in index and
                index[target].tag in {Q(g) for g in GRAPHICS}, "unknown or unsupported target: " + target)
        require(id_ok(role) and role in kit["roles"], "unknown role")
        element = index[target]
        for slot, alias in sorted(kit["roles"][role].items()):
            changes.append((element, "marker-" + slot, alias))
            if alias is not None:
                used[alias] = None
    # A new top-level defs avoids modifying or relying on existing resources.
    if used:
        # No pinning is needed in ordinary attribute-only drawings; preserve
        # their compact definitions. Inline styles on other groups cannot
        # reach this separate top-level defs.
        pin = ("style" in root.attrib or bool(PAINT.keys() & root.attrib.keys()) or
               root.find(".//" + Q("style")) is not None)
        defs = ET.Element(Q("defs"))
        root.insert(0, defs)
        for alias in sorted(used):
            marker = svg_parse(kit["markers"][alias].encode(), "marker")
            stem = "series-kit-" + alias
            n = 1
            new = stem
            while new in occupied:
                n += 1
                new = "%s-%d" % (stem, n)
            occupied.add(new)
            marker.set("id", new)
            # Marker subtree has no href/url references; descendant IDs are
            # dropped to avoid collisions with unrelated destination resources.
            for child in list(marker.iter())[1:]:
                child.attrib.pop("id", None)
            if pin:
                for part in marker.iter():
                    part.set("style", pinned_paint(part, marker))
            defs.append(marker)
            used[alias] = new
    for element, attr, alias in changes:
        value = "none" if alias is None else "url(#%s)" % used[alias]
        element.set(attr, value)
        # A graphical element's own inline CSS would otherwise override
        # presentation attributes. Set only the explicitly mapped property.
        old_style = element.get("style", "")
        sep = "" if not old_style or old_style.rstrip().endswith(";") else ";"
        element.set("style", old_style + sep + attr + ":" + value + " !important;")
    write_new(out, ET.tostring(root, encoding="utf-8", xml_declaration=True))


def audit(kit_path):
    kit = json_read(kit_path)
    kit_check(kit)
    for row in kit["assets"].values():
        require(hash_asset(Path(kit_path).parent, row["path"]) == row["sha256"],
                "asset hash mismatch: " + row["path"])
    print("kit valid; %d asset(s) verified" % len(kit["assets"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for fn, args in [(pack, ("example", "spec_path", "result")),
                     (apply, ("kit_path", "destination", "mapping_path", "result")),
                     (audit, ("kit_path",))]:
        s = sub.add_parser(fn.__name__)
        for a in args:
            s.add_argument(a)
        s.set_defaults(fn=fn)
    args = vars(parser.parse_args())
    fn = args.pop("fn")
    del args["cmd"]
    try:
        fn(**args)
    except (OSError, ValueError, TypeError, ET.ParseError) as e:
        print("series-kit: " + str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
