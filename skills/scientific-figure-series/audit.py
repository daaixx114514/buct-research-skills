#!/usr/bin/env python3
"""Audit the actual files produced by render.py against a reviewed G01 plan.

This is deliberately a strict SVG subset, not a general validator or a judge of
the transcription. The review step must still compare the source and all panels.
"""
import argparse
from collections import Counter, defaultdict
import io
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
from xml.etree import ElementTree as ET

if __package__:
    from . import guard, fonts
else:
    import guard, fonts


SVG = "http://www.w3.org/2000/svg"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def check(ok, kind, where, why):
    if not ok:
        raise ValueError(f"{kind}: {where}: {why}")


def element(e, tag, n, where):
    check(e.tag == f"{{{SVG}}}{tag}" and len(e) == n, "structure", where,
          f"expected {tag} with {n} children, got {e.tag} with {len(e)}")
    check(not (e.tail or "").strip() and (tag == "text" or not (e.text or "").strip()),
          "structure", where, "unexpected text")


def attrs(e, where, kind, expected):
    # A whitelist matters: e.g. a matching fill hidden by style/opacity isn't a match.
    check(e.attrib.keys() == expected.keys(), kind, where, "missing or extra attributes")
    for key, val in expected.items():
        literal = val if isinstance(val, str) else format(val, ".15g")
        check(e.get(key) == literal, kind, where, "wrong " + key)


def inside(rect, outer, eps=1e-6):
    x, y, w, h = rect
    a, b, u, v = outer
    return a-eps <= x and b-eps <= y and x+w <= a+u+eps and y+h <= b+v+eps


def overlap(a, b):
    return all(min(a[i]+a[i+2], b[i]+b[i+2]) - max(a[i], b[i]) > 0.5
               for i in (0, 1))


def crosses(segment, box, margin):
    """Segment vs expanded axis-aligned rectangle, not just box-vs-box."""
    lo, hi = 0., 1.
    for i in (0, 1):
        start = segment[i]
        delta = segment[i+2] - start
        left, right = box[i] - margin, box[i] + box[i+2] + margin
        if delta == 0:
            if not left <= start <= right:
                return False
        else:
            a, b = (left - start) / delta, (right - start) / delta
            lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
    return lo <= hi


def head_meets_label(segment, width, box):
    """Separate the actual 4x4 stroke-unit tip and the measured label rectangle."""
    x, y, X, Y = segment
    scale = width / math.hypot(X-x, Y-y)
    u, v = (X-x)*scale, (Y-y)*scale
    tip = ((X, Y), (X-4*u+2*v, Y-4*v-2*u), (X-4*u-2*v, Y-4*v+2*u))
    l, t, w, h = box
    # Test both rectangle axes and all triangle edge normals. Bounding boxes
    # alone would also flag labels in the empty corners beside a sloping head.
    axes = [(1, 0), (0, 1)]
    for (a, b), (c, d) in zip(tip, tip[1:] + tip[:1]):
        axes.append((b-d, c-a))
    for dx, dy in axes:
        center = (l+w/2)*dx + (t+h/2)*dy
        radius = (abs(w*dx) + abs(h*dy))/2
        projections = [a*dx + b*dy for a, b in tip]
        if max(projections) < center-radius or min(projections) > center+radius:
            return False
    return True


def contrast(foreground, background):
    def luma(color):
        rgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
        linear = [c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4 for c in rgb]
        return sum(c*k for c, k in zip(linear, (0.2126, 0.7152, 0.0722)))
    dark, light = sorted((luma(foreground), luma(background)))
    return (light + 0.05) / (dark + 0.05)


def ambiguous_connections(a, ends_a, b, ends_b):
    """Actual shaft crossing, non-junction contact, or collinear overlap."""
    def sub(p, q):
        return p[0]-q[0], p[1]-q[1]

    def cross(p, q):
        return p[0]*q[1]-p[1]*q[0]

    eps = 1e-6
    p, q = a[:2], b[:2]
    u, v = sub(a[2:], p), sub(b[2:], q)
    nu, nv = math.hypot(*u), math.hypot(*v)
    diff = sub(q, p)
    denom = cross(u, v)
    if abs(denom) <= eps * max(nu, nv):
        if abs(cross(diff, u)) > eps * nu:
            return False
        axis = max(range(2), key=lambda i: abs(u[i]))
        av, bv = sorted((a[axis], a[axis+2])), sorted((b[axis], b[axis+2]))
        delta = min(av[1], bv[1]) - max(av[0], bv[0])
        if delta > eps:
            return True
        if delta < -eps:
            return False
        return not any(ends_a[i] == ends_b[j] and
                       math.dist(a[2*i:2*i+2], b[2*j:2*j+2]) <= eps
                       for i in (0, 1) for j in (0, 1))
    t, z = cross(diff, v)/denom, cross(diff, u)/denom
    if not (-eps/nu <= t <= 1+eps/nu and -eps/nv <= z <= 1+eps/nv):
        return False
    return not any(ends_a[i] == ends_b[j] and
                   abs(t-i)*nu <= eps and abs(z-j)*nv <= eps
                   for i in (0, 1) for j in (0, 1))


def arrow(e, spec, boxes, direction, style, page, where):
    element(e, "polyline", 0, where)
    src, dst = spec["source"], spec["target"]
    width = style["edge_width"]
    raw = e.get("points", "")
    attrs(e, where, "arrow", {"data-edge": spec["id"], "data-from": src,
          "data-to": dst, "fill": "none", "stroke": style["edge_color"],
          "stroke-width": width, "marker-end": "url(#tip)", "points": raw})
    number = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
    check(re.fullmatch(f"{number},{number} {number},{number}", raw),
          "arrow", where, "expected exactly two finite coordinates")
    segment = tuple(map(float, raw.replace(",", " ").split()))
    x, y, X, Y = segment
    # Use the measured boxes, not data-from/data-to alone. The shaft must leave
    # the source's facing midpoint, and the marker tip must meet the target.
    ux, uy = {"LR": (1, 0), "RL": (-1, 0), "TB": (0, 1), "BT": (0, -1)}[direction]
    for a, b, box, sign in ((x, y, boxes[src], 1), (X, Y, boxes[dst], -1)):
        l, t, w, h = box
        check(abs(a - (l + w*(1+sign*ux)/2)) < 1e-6 and
              abs(b - (t + h*(1+sign*uy)/2)) < 1e-6,
              "arrow", where, "connector endpoint off the correct side")
    dx, dy = X-x, Y-y
    check(dx*ux + dy*uy >= 4*width-1e-6 and math.hypot(dx, dy) > 0,
          "arrow", where, "wrong direction or insufficient marker clearance")
    scale = width / math.hypot(dx, dy)
    u, v = dx*scale, dy*scale
    for side in (-1, 1):
        for a, b in ((x-side*v/2, y+side*u/2), (X-side*v/2, Y+side*u/2),
                     (X-4*u-side*2*v, Y-4*v+side*2*u)):
            check(inside((a, b, 0, 0), page), "geometry", where, "arrow clips at page")
    return segment


def ink_boxes(root, groups):
    """Measure visible ink when possible. Only pass checked markup to Inkscape."""
    if not shutil.which("inkscape"):
        return {}
    for group in groups:
        group[0].set("id", "ink-" + group.get("data-node"))
    ET.register_namespace("", SVG)
    try:
        out = subprocess.run(["inkscape", "--pipe", "--query-all"],
                             input=ET.tostring(root, encoding="utf-8"),
                             capture_output=True, timeout=25, check=True)
        boxes = {}
        for row in out.stdout.decode().splitlines():
            if row.startswith(("ink-", "label-")):
                key, *parts = row.split(",")
                if len(parts) == 4 and all(math.isfinite(float(n)) for n in parts):
                    boxes[key] = tuple(map(float, parts))
        return boxes
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def layout(root, groups, boxes, segments, page, style, regions):
    ink = ink_boxes(root, groups)
    warnings, labels = [], {}
    for used, key, minimum in (
            (any("".join(g[1].itertext()) for g in groups), "text_color", 4.5),
            (bool(segments), "edge_color", 3.0)):
        if used:
            ratio = contrast(style[key], style["background"])
            if ratio < minimum:
                warnings.append(f"low contrast {key}: {ratio:.3f}:1; need {minimum:g}:1")
    for group in groups:
        key = group.get("data-node")
        regions["node " + key] = boxes[key]
        bounds = ink.get("ink-" + key)
        if bounds is None:
            warnings.append(f"{key}: no measured asset ink; inspect paths and stroke clipping")
        elif not inside(bounds, boxes[key], 0.5):
            warnings.append(f"{key}: asset ink extends beyond its own viewport")
        text = group[1]
        content = "".join(text.itertext())
        if not content:
            continue
        box = ink.get(text.get("id"))
        if box is not None:
            check(inside(box, page, 0.5) and box[2] > 0 and box[3] > 0, "geometry",
                  key, "empty or clipped label ink")
            regions["label " + key] = box
        else:
            size = style["font_size"]
            length = sum(1 if unicodedata.east_asian_width(c) in "WF" else 0.6
                         for c in content) * size
            x = float(text.get("x")) - (length/2 if text.get("text-anchor") == "middle" else 0)
            box = (x, float(text.get("y")) - size, length, 1.25*size)
            warnings.append(f"{key}: estimated label bounds only; inspect glyphs")
            if not inside(box, page):
                warnings.append(f"{key}: possible label clipping")
        for other, rect in list(boxes.items()) + list(labels.items()):
            if overlap(box, rect):
                warnings.append(f"{key}: possible label overlap with {other}")
        labels[key] = box
    for index, (edge, segment, ends) in enumerate(segments):
        for other_edge, other_seg, other_ends in segments[:index]:
            if ambiguous_connections(segment, ends, other_seg, other_ends):
                warnings.append(f"{edge}: ambiguous shaft crossing or overlap with {other_edge}")
        for key, box in boxes.items():
            if key not in ends and crosses(segment, box, style["edge_width"]/2):
                warnings.append(f"{edge}: shaft crosses unrelated node box {key}")
        for key, box in labels.items():
            if crosses(segment, box, style["edge_width"]/2):
                warnings.append(f"{edge}: shaft crosses label box {key}")
            elif head_meets_label(segment, style["edge_width"], box):
                warnings.append(f"{edge}: arrowhead overlaps label box {key}")
    return warnings


def inspect_svg(raw, fig, assets, style, regions=None):
    fid, direction = fig["id"], fig["orientation"]
    width, height = fig["width"], fig["height"]
    page = (0, 0, width, height)
    nodes, edges = fig["nodes"], fig["edges"]
    xml = raw.decode("utf-8")
    check("<!" not in xml and "<?" not in re.sub(r"^<\?xml\s[^?]*\?>", "", xml)
          and "\x00" not in xml, "svg", fid, "unsupported declaration or stylesheet")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError(f"svg: {fid}: {exc}") from exc
    element(root, "svg", len(nodes) + len(edges) + 2, fid)
    attrs(root, fid, "geometry", {"width": width, "height": height,
          "viewBox": f"0 0 {width} {height}", "data-panel": fid, "data-orientation": direction})
    element(root[0], "rect", 0, fid)
    attrs(root[0], fid, "style", {"x": 0, "y": 0, "width": width, "height": height,
          "fill": style["background"]})
    defs = root[1]
    element(defs, "defs", 1, fid)
    attrs(defs, fid, "structure", {})
    element(defs[0], "marker", 1, fid)
    attrs(defs[0], fid, "arrow", {"id": "tip", "markerWidth": 4, "markerHeight": 4,
          "refX": 4, "refY": 2, "orient": "auto", "markerUnits": "strokeWidth"})
    element(defs[0][0], "path", 0, fid)
    attrs(defs[0][0], fid, "arrow", {"d": "M0 0 L4 2 L0 4 Z", "fill": style["edge_color"]})

    boxes, counts, stages = {}, Counter(), defaultdict(Counter)
    groups = root[2 + len(edges):]
    for group, node in zip(groups, nodes):
        key, asset = node["id"], assets[node["asset"]]
        where = fid + "/" + key
        element(group, "g", 2, where)
        ids = {"data-node": key, "data-asset": node["asset"]}
        if "stage" in node:
            ids["data-stage"] = node["stage"]
        attrs(group, where, "asset", ids)
        icon, label = group
        element(icon, "svg", len(asset["paths"]), where)
        attrs(icon, where, "geometry", {"x": node["x"], "y": node["y"],
              "width": node["w"], "height": node["h"], "preserveAspectRatio": "xMidYMid meet",
              "viewBox": " ".join(format(n, ".15g") for n in asset["view_box"])})
        boxes[key] = tuple(float(icon.get(k)) for k in ("x", "y", "width", "height"))
        check(inside(boxes[key], page), "geometry", where, "node clipped at page")
        for path, original in zip(icon, asset["paths"]):
            element(path, "path", 0, where)
            attrs(path, where, "asset", {"d": original["d"], "fill": original["fill"],
                  "stroke": original.get("stroke", "none"),
                  "stroke-width": original.get("stroke_width", 1)})
        # Count only after the visible master, not just the asset ID, has matched.
        counts[group.get("data-asset")] += 1
        if "data-stage" in group.attrib:
            stages[group.get("data-stage")][group.get("data-asset")] += 1
        runs = fonts.runs(node["label"], style)
        element(label, "text", len(runs), where)
        check("".join(label.itertext()) == node["label"], "label", where, "visible text differs")
        if runs:
            check(label.text is None, "label", where, "unplanned text outside font runs")
            for span, (family, contents) in zip(label, runs):
                check(span.tag == f"{{{SVG}}}tspan" and not len(span) and span.tail is None and
                      span.text == contents, "label", where, "wrong or nested font run")
                attrs(span, where, "style", {"font-family": family})
        x, y, w, h = (node[k] for k in ("x", "y", "w", "h"))
        size = style["font_size"]
        if direction in ("LR", "RL"):
            a, b, anchor = x + w/2, y + h + 1.2*size, "middle"
        else:
            a, b, anchor = x + 0.5*size + w, y + h/2 + 0.35*size, "start"
        attrs(label, where, "style", {"id": "label-" + key, SPACE: "preserve",
              "x": a, "y": b, "text-anchor": anchor, "font-family": style["font_family"],
              "font-size": size, "fill": style["text_color"]})
    if "expected_counts" in fig:
        check(counts == +Counter(fig["expected_counts"]), "asset", fid, "wrong counts")
    for stage, wanted in fig.get("stage_counts", {}).items():
        check(stages[stage] == +Counter(wanted), "asset", fid, "wrong counts at " + stage)
    segments = []
    for e, edge in zip(root[2:2+len(edges)], edges):
        line = arrow(e, edge, boxes, direction, style, page, fid + "/" + edge["id"])
        segments.append((edge["id"], line, (edge["source"], edge["target"])))
    warnings = layout(root, groups, boxes, segments, page, style,
                      regions if regions is not None else {})
    if any(n["label"] for n in nodes):
        diag = fonts.advisory({"style": style, "figures": [fig]})
        warnings.extend(diag["fallback_errors"])
        if diag["unsupported_sample"]:
            warnings.append("complex or unsupported glyph cluster; inspect native text: " +
                            ", ".join(diag["unsupported_sample"]))
        if diag["missing_count"] != 0:
            warnings.append("unresolved or unverified text coverage: " + ", ".join(diag["missing_sample"]))
    return {"id": fid, "nodes": len(groups), "edges": len(segments),
            "counts": counts, "stages": stages,
            "warnings": warnings}


def fill_expectations(fig, assets, background):
    expected = []
    for n in fig["nodes"]:
        ident = n["id"]
        asset = assets[n["asset"]]
        solid = {p["fill"].lower() for p in asset["paths"]
                 if p["fill"].lower() not in ("none", background.lower())}
        if solid:
            expected.append((ident, ident, tuple(n[k] for k in ("x","y","w","h")), solid, None))
        _, _, a, b = asset["view_box"]
        scale = min(n["w"] / a, n["h"] / b)
        ox = n["x"] + (n["w"] - a*scale)/2
        oy = n["y"] + (n["h"] - b*scale)/2
        for witness in asset.get("visibility_checks", []):
            x, y, w, h = witness["box"]
            expected.append((ident, ident + "/" + witness["id"],
                             (ox + x*scale, oy + y*scale, w*scale, h*scale),
                             {witness["color"].lower()}, witness))
    return expected


def paint_blend(pixel, foreground, background):
    """Check native RGB about a line segment between approved opaque paints."""
    def decode(c):
        return tuple(int(c[i:i+2], 16) for i in (1,3,5))
    p, f, b = map(decode, (pixel, foreground, background))
    df = [v-w for v,w in zip(f,b)]
    dp = [v-w for v,w in zip(p,b)]
    energy = sum(v*v for v in df)
    if not energy:
        return False
    t = sum(v*w for v,w in zip(df,dp)) / energy
    return .25 <= t <= 1.02 and max(abs(v-t*w) for v,w in zip(dp,df)) <= 2


def visible_fill_warnings(pixels, expectations):
    """Read the realized raster; a color tally is not a shape proof.

    Source-reviewed, inset witness regions can distinguish same-colored internal
    details. Permission to check antialias mixtures is tied to one witness and
    its approved backdrop, never a global color tolerance.
    """
    image = pixels.convert("RGB")
    width, height = image.size
    warnings, whole_node_missing, witnesses_seen = [], [], set()
    for node_id, ident, (x, y, w, h), wanted, witness in expectations:
        rect = (max(0, math.ceil(x)), max(0, math.ceil(y)),
                min(width, math.floor(x+w)), min(height, math.floor(y+h)))
        if rect[2] <= rect[0] or rect[3] <= rect[1]:
            warnings.append(f"{ident}: asset has no interior native pixels to verify")
            continue
        crop = image.crop(rect)
        colors = crop.getcolors(maxcolors=min(crop.width * crop.height, 65536))
        if colors is None:
            warnings.append(f"{ident}: too many colors for solid fill visibility proof; inspect native art")
            continue
        actual = {"#%02x%02x%02x" % c: count for count, c in colors}
        if witness is None:
            whole_node_missing.extend((node_id, c) for c in sorted(wanted - set(actual)))
            continue
        target = next(iter(wanted))
        backdrop = witness.get("against")
        cutoff = witness.get("min_contrast", 3)
        if backdrop and contrast(target, backdrop) < cutoff:
            warnings.append(f"{ident}: critical feature lacks requested contrast {cutoff:g}:1")
            continue
        exact = actual.get(target, 0)
        blended = sum(count for c, count in actual.items()
                      if c != target and backdrop and witness.get("allow_antialias")
                      and paint_blend(c,target,backdrop) and contrast(c,backdrop) >= cutoff)
        coverage = (exact + blended)/(crop.width*crop.height)
        if not exact and not blended:
            warnings.append(f"{ident}: no solid interior pixels for expected fill(s): {target}")
        elif coverage < witness.get("min_coverage", 0):
            warnings.append(f"{ident}: critical feature coverage {coverage:.1%} below {witness['min_coverage']:.1%}")
        elif blended and not exact:
            witnesses_seen.add((node_id,target))
    for node_id, color in whole_node_missing:
        if (node_id,color) not in witnesses_seen:
            warnings.append(f"{node_id}: no solid interior pixels for expected fill(s): {color}")
    return warnings


def inkscape_raster(raw):
    return subprocess.run(["inkscape", "--pipe", "--export-area-page",
                           "--export-type=png", "--export-filename=-"],
                          input=raw, capture_output=True, timeout=30, check=True).stdout


def inspect_png(file, raw, size, compare, regions=None, background=None, expectations=None):
    try:
        from PIL import Image, ImageChops
    except ImportError as exc:
        raise ValueError("png: install Pillow for --png") from exc
    check(max(size) <= 4096, "png", file.name, "preview limit: 4096 px per side")
    try:
        with Image.open(file) as img:
            check(img.format == "PNG" and img.size == size and img.n_frames == 1,
                  "png", file.name, "format, dimensions or frame count")
            img.verify()
        with Image.open(file) as img:
            pixels = img.convert("RGBA")
        bands = pixels.getextrema()
        check(bands[3][0] == 255 and any(low != high for low, high in bands[:3]),
              "png", file.name, "transparent or blank preview")
        # This can catch an omitted object even on a nonempty page. Other ink
        # in a box can mask an omission, so it is not an identity test.
        for name, (x, y, w, h) in (regions or {}).items():
            rect = (max(0, math.floor(x)), max(0, math.floor(y)),
                    min(size[0], math.ceil(x + w)), min(size[1], math.ceil(y + h)))
            crop = pixels.crop(rect).convert("RGB")
            blank = Image.new("RGB", crop.size, background)
            check(ImageChops.difference(crop, blank).getbbox(), "png", file.name,
                  "blank region: " + name)
        if compare:
            with Image.open(io.BytesIO(inkscape_raster(raw))) as fresh:
                check(fresh.size == size and not any(hi for lo, hi in ImageChops.difference(
                      pixels, fresh.convert("RGBA")).getextrema()),
                      "png", file.name, "pixels differ from same-host Inkscape export")
        return visible_fill_warnings(pixels, expectations or [])
    except (OSError, SyntaxError, subprocess.SubprocessError, Image.DecompressionBombError) as exc:
        raise ValueError(f"png: {file.name}: {exc}") from exc


def audit(plan, output, png=False, compare_pixels=False):
    guard.validate(plan)
    output = Path(output)
    png = png or compare_pixels
    panels = []
    expected = {"figure-" + fig["id"] for fig in plan["figures"]}
    for ext in ([".svg", ".png"] if png else [".svg"]):
        names = {p.stem for p in output.glob("*" + ext) if p.is_file() and not p.is_symlink()}
        check(expected == names, ext[1:], str(output), f"missing or extra panels: {sorted(expected ^ names)}")
    for fig in plan["figures"]:
        stem = "figure-" + fig["id"]
        if png:
            check(max(fig["width"], fig["height"]) <= 4096, "png", stem,
                  "preview limit: 4096 px per side")
        raw = (output / (stem + ".svg")).read_bytes()
        regions = {}
        panel = inspect_svg(raw, fig, plan["assets"], plan["style"], regions)
        panels.append(panel)
        size = (fig["width"], fig["height"])
        needed = fill_expectations(fig, plan["assets"], plan["style"]["background"])
        if png:
            if fig["edges"] and plan["style"]["edge_width"] < 1:
                panel["warnings"].append("subpixel arrow (<1 px at PNG native scale); may disappear or fade")
            panel["warnings"].extend(inspect_png(output / (stem + ".png"), raw, size,
                                     compare_pixels, regions, plan["style"]["background"], needed))
        elif needed:
            if max(size) > 4096:
                panel["warnings"].append("solid fill proof requires native render no larger than 4096 px per side")
                continue
            try:
                from PIL import Image
                with Image.open(io.BytesIO(inkscape_raster(raw))) as proof:
                    check(proof.size == size, "render", stem, "wrong native proof dimensions")
                    panel["warnings"].extend(visible_fill_warnings(proof, needed))
            except (ImportError, OSError, subprocess.SubprocessError) as exc:
                panel["warnings"].append("cannot verify solid fill visibility; requires Inkscape and Pillow")
    return {"panels": panels, "png_decoded": png, "same_host_pixels": compare_pixels}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="dedicated figure directory")
    parser.add_argument("--png", action="store_true", help="decode and check native PNGs with Pillow")
    parser.add_argument("--compare-pixels", action="store_true",
                        help="also require an exact match to a new same-host Inkscape export")
    args = parser.parse_args()
    try:
        report = audit(guard.load(args.plan), args.output, args.png, args.compare_pixels)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"audit: {exc}\n")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
