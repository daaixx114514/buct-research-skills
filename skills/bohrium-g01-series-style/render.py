#!/usr/bin/env python3
"""Lay out approved vector masters as editable SVGs. Optional PNGs are previews,
not model edits. Read only the explicit plan; never infer assets or graph topology.
"""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from xml.etree import ElementTree as ET

if __package__:
    from . import guard, fonts
else:
    import guard, fonts


def number(x):
    return format(x, ".15g")


def connector(src, dst, direction):
    """Use facing sides, not centres, so no line or tip is hidden by the icon."""
    def side(n, sign):
        x, y, w, h = (n[k] for k in ("x", "y", "w", "h"))
        if direction in ("RL", "BT"):
            sign = -sign
        if direction in ("LR", "RL"):
            return x + (w if sign > 0 else 0), y + h / 2
        return x + w / 2, y + (h if sign > 0 else 0)

    return " ".join(number(x) + "," + number(y)
                    for x, y in (side(src, 1), side(dst, -1)))


def node_layer(parent, node, master, style, direction):
    attrs = {"data-node": node["id"], "data-asset": node["asset"]}
    if "stage" in node:
        attrs["data-stage"] = node["stage"]
    group = ET.SubElement(parent, "g", attrs)
    x, y, w, h = (node[k] for k in ("x", "y", "w", "h"))
    icon = ET.SubElement(group, "svg", {
        "x": number(x), "y": number(y), "width": number(w), "height": number(h),
        "viewBox": " ".join(map(number, master["view_box"])),
        "preserveAspectRatio": "xMidYMid meet",
    })
    for path in master["paths"]:
        ET.SubElement(icon, "path", {
            "d": path["d"], "fill": path["fill"],
            "stroke": path.get("stroke", "none"),
            "stroke-width": number(path.get("stroke_width", 1)),
        })
    size = style["font_size"]
    if direction in ("LR", "RL"):
        tx, ty, anchor = x + w / 2, y + h + 1.2 * size, "middle"
    else:
        tx, ty, anchor = x + 0.5 * size + w, y + h / 2 + 0.35 * size, "start"
    ET.SubElement(group, "text", {
        "id": "label-" + node["id"], "x": number(tx), "y": number(ty),
        "xml:space": "preserve",
        "text-anchor": anchor, "font-family": style["font_family"],
        "font-size": number(size), "fill": style["text_color"],
    }).text = node["label"]


def svg_bytes(fig, assets, style):
    """Serialize a validated panel. Every layer is literal XML, never raw markup."""
    width, height = str(fig["width"]), str(fig["height"])
    direction = fig["orientation"]
    root = ET.Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg",
        "width": width, "height": height, "viewBox": f"0 0 {width} {height}",
        "data-panel": fig["id"], "data-orientation": direction,
    })
    ET.SubElement(root, "rect", x="0", y="0", width=width, height=height,
                  fill=style["background"])
    marker = ET.SubElement(ET.SubElement(root, "defs"), "marker",
                           id="tip", markerWidth="4", markerHeight="4",
                           refX="4", refY="2", orient="auto", markerUnits="strokeWidth")
    ET.SubElement(marker, "path", d="M0 0 L4 2 L0 4 Z", fill=style["edge_color"])
    nodes = {n["id"]: n for n in fig["nodes"]}
    for edge in fig["edges"]:
        source, target = edge["source"], edge["target"]
        ET.SubElement(root, "polyline", {
            "data-edge": edge["id"], "data-from": source, "data-to": target,
            "points": connector(nodes[source], nodes[target], direction),
            "fill": "none", "stroke": style["edge_color"],
            "stroke-width": number(style["edge_width"]), "marker-end": "url(#tip)",
        })
    for node in fig["nodes"]:
        node_layer(root, node, assets[node["asset"]], style, direction)
    ET.indent(root, space="  ")
    # Install spans after indentation to avoid synthetic whitespace in xml:space=preserve.
    for label in root.iter("text"):
        blocks = fonts.runs(label.text or "", style)
        if blocks:
            label.text = None
            for family, block in blocks:
                ET.SubElement(label, "tspan", {"font-family": family}).text = block
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def preview(svg, png, width, height):
    """Only rasterize freshly serialized, validated SVG. Keep the native page."""
    if shutil.which("inkscape"):
        engine = "inkscape"
        cmd = [engine, str(svg), "--export-area-page", "--export-type=png",
               "--export-filename=" + str(png)]
    elif shutil.which("rsvg-convert"):
        engine = "rsvg-convert"
        cmd = [engine, "-o", str(png), str(svg)]
    else:
        try:
            import cairosvg
        except (ImportError, OSError) as exc:
            raise RuntimeError("PNG preview needs Inkscape, rsvg-convert or CairoSVG; "
                               "omit --png for editable SVG only") from exc
        engine = "cairosvg"
        cairosvg.svg2png(bytestring=svg.read_bytes(), write_to=str(png))
        cmd = None
    if cmd:
        job = subprocess.run(cmd, capture_output=True, timeout=30)
        if job.returncode:
            raise RuntimeError(f"{engine}: " + job.stderr.decode("utf-8", "replace")[-600:])
    with png.open("rb") as stream:
        header = stream.read(24)
    if header != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", width, height):
        raise RuntimeError(f"Unexpected PNG format or dimensions: {png.name}")
    return engine


def font_advisory(plan):
    return fonts.advisory(plan)


def render(plan, out, png=False):
    guard.validate(plan)
    if png and any(max(f["width"], f["height"]) > 4096 for f in plan["figures"]):
        raise ValueError("PNG preview limit is 4096 px per side; omit --png for SVG only")
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = []
    engine = None
    with tempfile.TemporaryDirectory(dir=out) as work:
        stage = Path(work)
        for fig in plan["figures"]:
            stem = "figure-" + fig["id"]
            vector = stage / (stem + ".svg")
            vector.write_bytes(svg_bytes(fig, plan["assets"], plan["style"]))
            names.append(vector.name)
            if png:
                raster = stage / (stem + ".png")
                engine = preview(vector, raster, fig["width"], fig["height"])
                names.append(raster.name)
        # No prior output is touched until every requested panel renders.
        for name in names:
            if (out / name).is_symlink() or (out / name).is_dir():
                raise ValueError(f"Unsafe render destination: {name}")
        for name in names:
            (stage / name).replace(out / name)
    return {"files": names, "preview_engine": engine, "font_advisory": font_advisory(plan)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="dedicated working directory")
    parser.add_argument("--png", action="store_true", help="also export native-size PNG previews")
    args = parser.parse_args()
    try:
        report = render(guard.load(args.plan), args.out, args.png)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"render: {exc}\n")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
