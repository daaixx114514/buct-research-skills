"""Check a reviewed series plan and optional append baseline without drawing.

No scientific facts are inferred. A valid plan still needs a source review.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re


def require(ok, why):
    if not ok:
        raise ValueError(why)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      object_pairs_hook=_unique_object)


def _text(value, key):
    require(isinstance(value, str) and value.strip() and
            not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value),
            f"{key}: expected nonempty text valid in SVG")


def _number(value, key, positive=False):
    require(type(value) in (int, float) and -1e9 <= value <= 1e9 and
            math.isfinite(value) and (not positive or value > 0),
            f"{key}: expected a finite {'positive ' if positive else ''}number")


def _fields(obj, key, required, optional=""):
    require(isinstance(obj, dict), f"{key}: expected an object")
    fields = set(required.split())
    missing = fields - obj.keys()
    extra = obj.keys() - fields - set(optional.split())
    require(not missing and not extra, f"{key}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def _ident(value, key):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,119}", value),
            f"{key}: expected a safe id (letters, digits, _, -; no leading -)")


def _line(value, key):
    _text(value, key)
    require(len(value) <= 4096 and value == value.strip() and
            not re.search(r"[\r\n\t\u0085\u2028\u2029]", value),
            f"{key}: expected one trimmed line up to 4096 characters")


def _color(value, key):
    require(isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
            f"{key}: expected #rrggbb")


# The vector profile accepts simple numeric path data, not SVG/XML or CSS.
# Check path grammar and endpoints. Curves, strokes and final visibility still
# need inspection on the generated figure, not just on this representation.
TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")
ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _path(path, key, width, height):
    _fields(path, key, "d fill", "stroke stroke_width")
    for color in ("fill", "stroke"):
        if path.get(color, "none") != "none":
            _color(path[color], f"{key}.{color}")
    _number(path.get("stroke_width", 1), f"{key}.stroke_width", True)
    require(path["fill"] != "none" or path.get("stroke", "none") != "none",
            f"{key}: invisible path")
    d = path["d"]
    _text(d, f"{key}.d")
    require(len(d) <= 32768, f"{key}: path exceeds 32768 characters")
    require(re.fullmatch(r"[ \t\r\n,0-9eE.+\-MmLlHhVvCcSsQqTtAaZz]+", d) and
            not re.search(r"(^|[a-zA-Z,])\s*,|,\s*([a-zA-Z]|$)", d) and
            not TOKEN.sub("", d).replace(",", "").strip(), f"{key}: invalid SVG path token")
    tokens = TOKEN.findall(d)
    require(tokens and tokens[0] in ("M", "m"), f"{key}: path must start with moveto")
    x = y = sx = sy = 0
    drawn = False
    can_fill = False
    first_direction = None
    cmd = None
    i = 0
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        require(cmd and cmd.upper() in ARITY, f"{key}: invalid path command")
        op = cmd.upper()
        if op == "Z":
            x, y, cmd = sx, sy, None
            continue
        n = ARITY[op]
        args = tokens[i:i+n]
        require(len(args) == n and not any(s.isalpha() for s in args),
                f"{key}: incomplete command {cmd}")
        a = [float(s) for s in args]
        i += n
        require(all(abs(v) <= 1e9 for v in a), f"{key}: nonfinite or oversized coordinate")
        if op == "A":
            require(min(a[:2]) >= 0 and all(v in ("0", "1") for v in args[3:5]),
                    f"{key}: invalid arc radius or flag")
        last = (x, y)
        dx, dy = last if cmd.islower() else (0, 0)
        if op == "H":
            x = dx + a[0]
        elif op == "V":
            y = dy + a[0]
        else:
            x, y = dx + a[-2], dy + a[-1]
        require(-1e-8 <= x <= width+1e-8 and -1e-8 <= y <= height+1e-8,
                f"{key}: endpoint outside view_box")
        if op == "M":
            sx, sy, cmd = x, y, ("l" if cmd.islower() else "L")
            first_direction = None
        else:
            # A filled line with no stroke has no visible area. Reject this
            # common transcription mistake; curved ink is assessed on render.
            if op in "CQST" or (op == "A" and min(a[:2]) > 0 and last != (x, y)):
                drawn = can_fill = True
            if last != (x, y):
                drawn = True
                if first_direction is None:
                    first_direction = x-sx, y-sy
                elif (x-sx)*first_direction[1] != (y-sy)*first_direction[0]:
                    can_fill = True
    require(drawn, f"{key}: empty path")
    require(can_fill or path.get("stroke", "none") != "none", f"{key}: unpainted line, supply stroke")


def _inventory(expected, nodes, assets, key):
    require(isinstance(expected, dict), f"{key}: expected object mapping asset id to count")
    for asset, count in expected.items():
        require(asset in assets and type(count) is int and count >= 0,
                f"{key}: invalid asset/count {asset!r}={count!r}")
    actual = dict(Counter(node["asset"] for node in nodes))
    require(actual == {k: n for k, n in expected.items() if n},
            f"{key}: expected {expected}, placed {actual}")


def _disjoint(a, b):
    return any(p[c]+p[size] <= q[c] for c, size in (("x", "w"), ("y", "h"))
               for p, q in ((a, b), (b, a)))


def _intersects(start, end, node, margin):
    """Clip the finite connector segment against an expanded rectangle."""
    lo, hi = 0, 1
    for i, (c, size) in enumerate((("x", "w"), ("y", "h"))):
        left, right = node[c]-margin, node[c]+node[size]+margin
        d = end[i]-start[i]
        if not d:
            if not left <= start[i] <= right:
                return False
        else:
            u, v = (left-start[i])/d, (right-start[i])/d
            lo, hi = max(lo, min(u, v)), min(hi, max(u, v))
    return lo <= hi


def _figure(fig, assets, style):
    _fields(fig, "figure", "id width height orientation nodes edges", "expected_counts stage_counts")
    key = fig["id"]
    _ident(key, "figure.id")
    for dim in ("width", "height"):
        require(type(fig[dim]) is int and 0 < fig[dim] <= 32768, f"{key}.{dim}: expected integer 1..32768")
    orient = fig["orientation"]
    require(orient in ("LR", "RL", "TB", "BT"), f"{key}: expected LR, RL, TB or BT")
    require(isinstance(fig["nodes"], list) and fig["nodes"], f"{key}: expected nonempty nodes")
    require(isinstance(fig["edges"], list), f"{key}: expected edges array")
    require(len(fig["nodes"]) <= 256 and len(fig["edges"]) <= 512,
            f"{key}: profile supports at most 256 nodes and 512 edges")
    nodes = {}
    for node in fig["nodes"]:
        _fields(node, f"{key}.node", "id asset label x y w h", "stage")
        node_id = node["id"]
        _ident(node_id, f"{key}.node.id")
        name = f"{key}.{node_id}"
        require(node_id not in nodes, f"{name}: duplicate node")
        require(isinstance(node["asset"], str) and node["asset"] in assets,
                f"{name}: unknown asset {node['asset']!r}")
        if node["label"] != "":
            _line(node["label"], f"{name}.label")
        if "stage" in node:
            _line(node["stage"], f"{name}.stage")
        for c, size, dim in (("x", "w", "width"), ("y", "h", "height")):
            _number(node[c], f"{name}.{c}")
            _number(node[size], f"{name}.{size}", True)
            require(0 <= node[c] and node[c]+node[size] <= fig[dim], f"{name}: outside canvas")
        for other in nodes.values():
            require(_disjoint(node, other), f"{name}: overlaps {other['id']}")
        nodes[node_id] = node

    if "expected_counts" in fig:
        _inventory(fig["expected_counts"], nodes.values(), assets, f"{key}.expected_counts")
    if "stage_counts" in fig:
        by_stage = fig["stage_counts"]
        require(isinstance(by_stage, dict) and set(by_stage) == {n.get("stage") for n in nodes.values()},
                f"{key}: every node needs a stage and each stage a stage_counts entry")
        for stage, counts in by_stage.items():
            _inventory(counts, (n for n in nodes.values() if n["stage"] == stage),
                       assets, f"{key}.stage_counts.{stage}")

    edge_ids, pairs = set(), set()
    stroke = style["edge_width"]
    for edge in fig["edges"]:
        _fields(edge, f"{key}.edge", "id source target")
        eid, src, dst = edge["id"], edge["source"], edge["target"]
        _ident(eid, f"{key}.edge.id")
        name = f"{key}.{eid}"
        require(eid not in edge_ids, f"{name}: duplicate edge id")
        require(all(isinstance(v, str) and v in nodes for v in (src, dst)) and src != dst,
                f"{name}: invalid source or target")
        require((src, dst) not in pairs, f"{name}: duplicate straight edge")
        edge_ids.add(eid)
        pairs.add((src, dst))
        a, b = nodes[src], nodes[dst]
        if orient in ("RL", "BT"):
            a, b = b, a
        if orient in ("LR", "RL"):
            p = (a["x"]+a["w"], a["y"]+a["h"]/2)
            q = (b["x"], b["y"]+b["h"]/2)
            gap = q[0]-p[0]
        else:
            p = (a["x"]+a["w"]/2, a["y"]+a["h"])
            q = (b["x"]+b["w"]/2, b["y"])
            gap = q[1]-p[1]
        require(gap >= 4*stroke,
                f"{name}: cannot draw {src} -> {dst} in {orient}; review route, never reverse facts")
        # Check the 4-by-4 stroke-unit head as well as the line itself.
        tail, tip = (q, p) if orient in ("RL", "BT") else (p, q)
        dist = math.hypot(tip[0]-tail[0], tip[1]-tail[1])
        back = tuple(t + (s-t)*(4*stroke/dist) for t, s in zip(tip, tail))
        for other, node in nodes.items():
            if other not in (src, dst):
                require(not (_intersects(p, q, node, stroke/2) or _intersects(back, tip, node, 2*stroke)),
                        f"{name}: connector or arrowhead clearance intersects node {other}")


def validate(plan, baseline=None):
    """Validate without modifying the plan. Baseline mode permits appends only."""
    _fields(plan, "plan", "style assets figures")
    style, assets = plan["style"], plan["assets"]
    _fields(style, "style", "font_family font_size text_color edge_color edge_width background",
            "font_fallbacks")
    backups = style.get("font_fallbacks", [])
    require(type(backups) is list and len(backups) <= 8,
            "font_fallbacks: expected an ordered list of at most 8 explicitly approved concrete names")
    families = [style["font_family"], *backups]
    for name in families:
        _line(name, "font family")
        require(len(name) <= 160 and re.fullmatch(r"[\w][\w -]*", name) and "  " not in name,
                "font family: use one concrete name, not CSS, aliases or a comma-separated stack")
    require(len({name.casefold() for name in families}) == len(families),
            "font_fallbacks: duplicate family")
    for name in ("font_size", "edge_width"):
        _number(style[name], f"style.{name}", True)
    for name in ("text_color", "edge_color", "background"):
        _color(style[name], f"style.{name}")
    require(isinstance(assets, dict) and 1 <= len(assets) <= 128, "expected 1..128 catalog assets")
    weights, painted = {}, set()
    for aid, asset in assets.items():
        _ident(aid, "asset id")
        _fields(asset, aid, "view_box paths", "visibility_checks")
        box = asset["view_box"]
        require(isinstance(box, list) and len(box) == 4 and box[:2] == [0, 0],
                f"{aid}: expected view_box [0,0,width,height]")
        for i, v in enumerate(box):
            _number(v, f"{aid}.view_box", i > 1)
        require(isinstance(asset["paths"], list) and 1 <= len(asset["paths"]) <= 512,
                f"{aid}: expected 1..512 paths")
        for i, path in enumerate(asset["paths"]):
            _path(path, f"{aid}.paths[{i}]", *box[2:])
            if any(path.get(c, "none").lower() not in ("none", style["background"].lower())
                   for c in ("fill", "stroke")):
                painted.add(aid)
        witness = asset.get("visibility_checks", [])
        require(isinstance(witness, list) and len(witness) <= 24,
                f"{aid}: visibility_checks requires a list with at most 24 entries")
        if witness:
            palette = {path.get(key, "none").lower() for path in asset["paths"] for key in ("fill", "stroke")}
            seen_checks = set()
            for check in witness:
                _fields(check, aid + ".visibility_checks", "id box color", "against min_contrast allow_antialias min_coverage")
                _ident(check["id"], aid + ".visibility_checks.id")
                require(check["id"] not in seen_checks, f"{aid}: duplicate visibility check ID")
                seen_checks.add(check["id"])
                _color(check["color"], aid + ".visibility_checks.color")
                color = check["color"].lower()
                require(color != style["background"].lower() and color in palette,
                        f"{aid}: a visibility check needs an expected non-background painted color")
                if "against" in check:
                    _color(check["against"], aid + ".visibility_checks.against")
                    require(check["against"].lower() != color and
                            check["against"].lower() in palette | {style["background"].lower()},
                            f"{aid}: visibility background must be a different approved palette color")
                    minimum = check.get("min_contrast", 3)
                    _number(minimum, aid + ".visibility_checks.min_contrast", True)
                    require(1 < minimum <= 21, f"{aid}: minimum contrast must be >1 and <=21")
                else:
                    require("min_contrast" not in check and "allow_antialias" not in check,
                            f"{aid}: min_contrast and allow_antialias require an approved against color")
                require("allow_antialias" not in check or type(check["allow_antialias"]) is bool,
                        f"{aid}: allow_antialias must be a boolean")
                coverage = check.get("min_coverage")
                if "min_coverage" in check:
                    _number(coverage, aid + ".visibility_checks.min_coverage", True)
                    require(coverage <= 1, f"{aid}: minimum coverage must be a fraction in (0,1]")
                region = check["box"]
                require(isinstance(region, list) and len(region) == 4,
                        f"{aid}: visibility check needs [x,y,w,h] in master-local coordinates")
                for j, v in enumerate(region):
                    _number(v, aid + ".visibility_checks.box", j >= 2)
                x, y, w, h = region
                require(0 <= x and 0 <= y and x + w <= box[2] and y + h <= box[3],
                        f"{aid}: visibility check extends outside the master")
        weights[aid] = sum(len(p["d"])+96 for p in asset["paths"])
    require(isinstance(plan["figures"], list) and 1 <= len(plan["figures"]) <= 64,
            "expected 1..64 figures")
    seen = set()
    expanded = 0
    for fig in plan["figures"]:
        _figure(fig, assets, style)
        invisible = {n["asset"] for n in fig["nodes"]} - painted
        require(not invisible, f"asset paint matches background: {sorted(invisible)}")
        expanded += sum(weights[node["asset"]] for node in fig["nodes"])
        require(expanded <= 16*1024**2, "expanded vector payload exceeds 16 MiB profile")
        fid = fig["id"].casefold()
        require(fid not in seen, f"{fid}: duplicate figure id (case insensitive)")
        seen.add(fid)
        if fig["edges"]:
            require(style["edge_color"].lower() != style["background"].lower(), f"{fid}: invisible edges")
        if any(n["label"] for n in fig["nodes"]):
            require(style["text_color"].lower() != style["background"].lower(), f"{fid}: invisible text")
    if baseline is not None:
        validate(baseline)
        require(style == baseline["style"], "baseline: changed series style")
        for aid, obj in baseline["assets"].items():
            require(assets.get(aid) == obj, f"baseline: changed or missing asset {aid}")
        old = baseline["figures"]
        require(plan["figures"][:len(old)] == old, "baseline: changed, removed or reordered prior figure")
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        plan = validate(load(args.plan), load(args.baseline) if args.baseline else None)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"guard: {exc}\n")
    print(f"Plan valid: {len(plan['figures'])} figure(s), {len(plan['assets'])} catalog asset(s)")

