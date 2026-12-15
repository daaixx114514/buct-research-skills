#!/usr/bin/env python3
"""Apply a shared literal SVG style and approved path masters to named elements.
Python 3.9+. Literal attributes and simple inline styles only. No computed CSS cascade
or layout inference. All files are working copies. Never overwrite a result.
"""
import argparse
import base64
import io
import sys
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from series_kit import Q, require, json_read, ids_in, svg_read, write_new, check_relocation
from guard import _path
from series_kit import local_path, svg_parse, ATTRS, PROPS, VALUE, UNSAFE

def check_style(style, tag):
    common = {"fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin"}
    if tag == "text":
        common.update(("font-family", "font-weight", "font-size"))
    require(isinstance(style, dict) and style and style.keys() <= common, "unsupported style keys")
    for k, v in style.items():
        if k in ("stroke", "fill"):
            valid = isinstance(v, str) and re.fullmatch(r"none|#[0-9a-fA-F]{6}", v)
        elif k == "font-family":
            valid = isinstance(v, str) and re.fullmatch(r"[\w][\w -]{0,127}", v)
        elif k == "font-weight":
            valid = type(v) is int and v in range(100, 1000, 100)
        elif k == "stroke-linecap":
            valid = v in ("round", "square", "butt")
        elif k == "stroke-linejoin":
            valid = v in ("round", "bevel", "miter")
        else:
            valid = type(v) in (float, int) and 0 < v <= 4096
        require(valid, "invalid " + k)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def replace_icon(element, master):
    require(set(master) == {"source", "version", "view_box", "paths"}
            and all(isinstance(master[k], str) and master[k].strip() for k in ("source","version")),
            "master needs source, version, view_box and paths")
    vb = master["view_box"]
    require(isinstance(vb, list) and len(vb) == 4 and vb[:2] == [0,0]
            and all(type(n) is int and n > 0 for n in vb[2:]), "master needs [0,0,width,height]")
    require(element.get("viewBox", "").split() == list(map(str, vb))
            and element.get("preserveAspectRatio", "xMidYMid meet") == "xMidYMid meet",
            "slot viewBox or aspect ratio mismatch")
    require(set(element.attrib) <= {"id","viewBox","x","y","width","height","preserveAspectRatio"}
            and not (element.text or "").strip(), "use a plain nested svg slot")
    for child in list(element):
        require(child.tag == Q("path") and not len(child) and not (child.text or "").strip()
                and not (child.tail or "").strip() and set(child.attrib) <=
                {"d","fill","stroke","stroke-width"}, "slot must contain only anonymous icon paths")
        element.remove(child)
    paths = master["paths"]
    require(isinstance(paths,list) and 1 <= len(paths) <= 512, "empty or oversized path master")
    for j, path in enumerate(paths):
        _path(path, "path %d" % j, *vb[2:])
        ET.SubElement(element, Q("path"), {"d":path["d"], "fill":path["fill"],
            "stroke":path.get("stroke","none"), "stroke-width":str(path.get("stroke_width",1))})


TAGS = {"text","path","line","polyline","polygon","rect","circle","ellipse"}
NON_ART = {Q(t) for t in ("defs","clipPath","mask","symbol","marker","pattern","metadata")}


def context(root, targets):
    ids = ids_in(root)
    parents = {child:parent for parent in root.iter() for child in parent}
    affected = set()
    for key in targets:
        e = ids[key]
        affected.update(e.iter())
        while e is not None:
            affected.add(e)
            e = parents.get(e)
    classes = {token for e in affected for token in e.get("class","").split()}
    for e in root.iter():
        require(e.tag not in {Q("script"), Q("animate"), Q("animateTransform"),
                              Q("animateMotion"), Q("set")}, "dynamic content: edit natively")
        if e.tag == Q("use"):
            links = [v for k,v in e.attrib.items() if k.split("}")[-1] == "href"]
            require(len(links)==1 and links[0].startswith("#") and links[0][1:] in ids and
                    ids[links[0][1:]] not in affected, "shared target or external use: edit natively")
        if e.tag == Q("style"):
            # Permit only unrelated .class rules. Do not attempt the CSS cascade.
            css = "".join(e.itertext()).strip()
            while css:
                match = re.match(r"\.([A-Za-z_][\w-]*)\s*\{([^{}@/\\]*)\}",css)
                require(match and match[1] not in classes,
                        "stylesheet may affect target: edit natively")
                css = css[match.end():].lstrip()
    return ids, parents


def declarations(e):
    raw = e.get("style", "")
    require(not re.search(r"[/\\{}!@]|var\s*\(|--", raw, re.I), "complex inline CSS: edit natively")
    values = {}
    for pair in raw.split(";"):
        if not pair.strip():
            continue
        prop, sep, value = pair.partition(":")
        prop = prop.strip().lower()
        require(sep and re.fullmatch("[a-z-]+",prop) and prop not in values and value.strip()
                and prop not in {"all","font","animation","transition"},
                "ambiguous inline declaration: edit natively")
        values[prop] = value.strip()
    return values


def visible_chain(e, parents):
    chain = []
    while e is not None:
        require(e.tag not in NON_ART, "target in a non-rendering definition")
        v = {**e.attrib, **declarations(e)}
        require(v.get("display","inline").strip().lower() != "none" and
                v.get("visibility","visible").strip().lower() not in ("hidden","collapse") and
                float(v.get("opacity","1").rstrip("%")) > 0, "hidden target or ancestor")
        if e.tag in (Q("svg"),Q("image"),Q("rect"),Q("circle"),Q("ellipse")):
            dims = {Q("circle"):("r",),Q("ellipse"):("rx","ry")}.get(e.tag,("width","height"))
            for k in dims:
                if k in v:
                    m = re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(?:%|px|pt|mm|cm|in|em)?",v[k].strip())
                    require(m and 0 < float(m[1]) < 1e12, "invisible or invalid dimension: "+k)
        for fn, arg in re.findall(r"(scale|matrix)\s*\(([^()]*)\)",v.get("transform","")):
            vals = [float(x) for x in re.split(r"[,\s]+",arg.strip())]
            if fn == "scale":
                require(len(vals) in (1,2) and all(vals), "invisible zero scale")
            else:
                require(len(vals)==6 and vals[0]*vals[3]!=vals[1]*vals[2],"invisible singular matrix")
        chain.append(v)
        e = parents.get(e)
    return chain


def restyle(e, rule):
    tag, fields = rule["tag"], rule["set"]
    require(tag in TAGS and e.tag == Q(tag), "target tag mismatch")
    check_style(fields,tag)
    if len(e):
        require(tag == "text", "not a leaf")
        for sub in list(e.iter())[1:]:
            require(sub.tag == Q("tspan"), "complex label: edit natively")
            own = {**sub.attrib, **declarations(sub)}
            for k in fields.keys() & own.keys():
                require(own[k] == "inherit" or k == "font-size" and
                        re.fullmatch(r"(?:\d+\.?\d*|\.\d+)(?:%|em)",own[k]),
                        "span has an independent style: preserve with native editing")
    inline = declarations(e)
    for k,v in fields.items():
        e.set(k,str(v))
        if k in inline:
            inline[k] = str(v)
    if inline:
        e.set("style",";".join(k+":"+v for k,v in inline.items()))


def place_png(slot, master, folder):
    require(set(master) == {"source","version","png","sha256"} and
            all(isinstance(v,str) and v.strip() for v in master.values()), "need versioned PNG reference")
    require(slot.tag == Q("image") and not len(slot) and
            slot.get("preserveAspectRatio","xMidYMid meet") == "xMidYMid meet" and
            all(0 < float(slot.get(k,"0")) < 1e7 for k in ("width","height")),
            "PNG needs a positive, aspect-preserving image slot")
    file = local_path(folder,master["png"])
    require(file.stat().st_size <= 12 * 1024**2, "oversized PNG")
    raw = file.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == master["sha256"], "PNG hash mismatch")
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("PNG placement needs Pillow") from exc
    with Image.open(io.BytesIO(raw),formats=["PNG"]) as im:
        require(im.n_frames == 1 and im.width*im.height <= 4096**2, "unsupported PNG")
        im.verify()
    with Image.open(io.BytesIO(raw)) as im:
        require(im.convert("RGBA").getchannel("A").getbbox(), "blank transparent PNG")
    slot.attrib.pop("{http://www.w3.org/1999/xlink}href",None)
    slot.set("href","data:image/png;base64,"+base64.b64encode(raw).decode("ascii"))


def simple_shapes(root):
    for part in list(root.iter())[1:]:
        name = part.tag.split("}")[-1] if isinstance(part.tag,str) else ""
        require(name in ATTRS and name != "marker" and part.tag == Q(name)
                and not (part.text or "").strip() and not (part.tail or "").strip(),
                "complex group: use native editing")
        for key,value in part.attrib.items():
            require(key != "id" and key in (ATTRS[name] | PROPS) and VALUE.fullmatch(value)
                    and not UNSAFE.search(value), "group has dependent or named geometry")
    require(not (root.text or "").strip(), "group includes label content")


def place_group(slot, master, folder, chain):
    require(set(master)=={"source","version","svg","sha256","view_box"} and
            all(isinstance(master[k],str) and master[k].strip()
                for k in ("source","version","svg","sha256")), "invalid SVG master")
    require(slot.tag==Q("g") and set(slot.attrib)<={"id","transform"} and
            all(not (set(props) & (PROPS-{"id","transform"})) for props in chain),
            "group expects a neutral, dedicated slot")
    transform = slot.get("transform","")
    require(not transform or re.fullmatch(r"translate\(\s*[-+0-9.eE]+(?:[,\s]+[-+0-9.eE]+)?\s*\)",transform),
            "group slot requires translation only")
    simple_shapes(slot)
    asset = local_path(folder, master["svg"])
    require(asset.stat().st_size<=2*1024**2, "oversized SVG master")
    raw = asset.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==master["sha256"], "SVG hash mismatch")
    root = svg_parse(raw, "svg")
    vb = master["view_box"]
    require(isinstance(vb,list) and len(vb)==4 and vb[:2]==[0,0] and
            all(type(n) is int and n>0 for n in vb[2:]) and len(root) and
            set(root.attrib)<={"viewBox","width","height"} and
            list(map(float,root.get("viewBox","").replace(","," ").split()))==vb and
            all(float(root.get(k,str(n)))==n for k,n in zip(("width","height"),vb[2:])),
            "need a matching 1:1 viewBox in a plain SVG")
    simple_shapes(root)
    require(any(e.tag!=Q("g") for e in list(root.iter())[1:]), "empty master")
    slot[:] = list(root)


def sample(source, selection, out):
    """Read explicitly requested literal or inherited role properties."""
    root = svg_read(source)
    selected = json_read(selection)
    targets = [i for spec in selected.values() if isinstance(spec,dict) for i in spec.get("ids",[])]
    ids, parents = context(root, targets)
    roles = {}
    for role, spec in selected.items():
        require(isinstance(spec,dict) and set(spec)=={"ids","properties"} and
                all(isinstance(v,list) and v and all(isinstance(x,str) and x for x in v)
                    and len(v)==len(set(v)) for v in spec.values()), "need ids and properties")
        for name in spec["ids"]:
            e = ids[name]
            tag = e.tag.split("}")[-1]
            require(tag in TAGS and e.tag == Q(tag), "select a simple visible element")
            chain = visible_chain(e,parents)
            require(not any("transform" in item or "vector-effect" in item for item in chain),
                    "transformed reference: measure on the final page")
            fields = {}
            for k in spec["properties"]:
                v = next((item[k] for item in chain if k in item and item[k]!="inherit"),None)
                require(v is not None, "missing reference property: "+k)
                if k in ("font-size","stroke-width"):
                    v = float(v.removesuffix("px"))
                elif k == "font-weight":
                    v = int({"normal":"400","bold":"700"}.get(v,v))
                elif k in ("fill","stroke"):
                    v = v.lower()
                    if re.fullmatch(r"#[a-f0-9]{3}",v):
                        v = "#"+"".join(c*2 for c in v[1:])
                fields[k] = v
            check_style(fields,tag)
            rule = {"tag":tag,"set":fields}
            require(roles.setdefault(role,rule) == rule, "reference conflict: "+role+" at "+name)
    require(roles,"empty selection")
    write_new(out,(json.dumps({"roles":roles,"masters":{}},indent=2,ensure_ascii=False)+"\n").encode())
    print(json.dumps({"source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"roles":list(roles)}))


def apply(config, mapping, source, out):
    cfg, plan = json_read(config), json_read(mapping)
    require(set(cfg) == {"roles","masters"} and all(isinstance(v,dict) for v in cfg.values()),
            "need roles and masters")
    require(set(plan)-{"source_sha256"} == {"figure","expected","instances"} and isinstance(plan["expected"],dict)
            and plan["expected"] and all(type(v) is int and v>0 for v in plan["expected"].values())
            and isinstance(plan["instances"],dict) and plan["instances"], "invalid instance plan")
    root = svg_read(source)
    check_relocation(root, source, out)
    ids, parents = context(root,plan["instances"])
    if "source_sha256" in plan:
        require(plan["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest(),
                "wrong source panel digest")
    require(isinstance(plan["figure"],str) and plan["figure"].strip() and
            (root.get("id")==plan["figure"] or (root.get("id") is None and "source_sha256" in plan)),
            "wrong source panel")
    counts, records = Counter(), []
    embedded_size = 0
    for target, row in plan["instances"].items():
        require(isinstance(row,dict) and set(row) == {"role","stage"} and
                all(isinstance(v,str) and v.strip() for v in row.values()), "need role and stage")
        role = row["role"]
        e = ids.get(target)
        require(e is not None and e is not root, "invalid target " + target)
        chain = visible_chain(e, parents)
        rule = cfg["roles"].get(role)
        require(isinstance(rule,dict), "missing role " + role)
        record = dict(figure=plan["figure"], id=target, **row)
        if set(rule) == {"master"}:
            key = rule["master"]
            m = cfg["masters"][key]
            if "svg" in m:
                place_group(e,m,config.parent,chain)
                record["asset_sha256"] = m["sha256"]
            elif "png" in m:
                place_png(e,m,config.parent)
                embedded_size += len(e.get("href"))
                require(embedded_size <= 32*1024**2, "large PNG set: package natively")
                record["asset_sha256"] = m["sha256"]
            else:
                require(e.tag == Q("svg"), "icon must occupy a nested svg slot")
                replace_icon(e, m)
            record.update(master=key, source=m["source"], version=m["version"], sha256=digest(m))
        else:
            require(set(rule)=={"tag","set"}, "invalid role definition")
            restyle(e,rule)
        counts[role] += 1
        records.append(record)
    require(dict(counts)==plan["expected"], "role counts differ: " + str(dict(counts)))
    serialized = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    require(len(serialized) <= 32*1024**2, "large SVG: package assets natively")
    write_new(out, serialized)
    print(json.dumps({"config_sha256":digest(cfg), "counts":dict(counts),
                      "instances":records}, ensure_ascii=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sample", action="store_true", help="read styles: --sample reference.svg selection.json new-style.json")
    p.add_argument("paths", nargs="+", type=Path)
    args = p.parse_args()
    if len(args.paths) != (3 if args.sample else 4):
        p.error("need --sample REF SELECTION OUT or CONFIG MAP SOURCE OUT")
    try:
        (sample if args.sample else apply)(*args.paths)
    except (ValueError, KeyError, OSError, TypeError, ET.ParseError, OverflowError, SyntaxError) as exc:
        p.exit(2, "svg_roles: %s\n" % exc)
