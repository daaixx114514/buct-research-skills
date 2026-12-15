#!/usr/bin/env python3
"""Apply a shared literal SVG style and approved path masters to named elements.
Python 3.9+. Static presentation attributes only. No CSS, external painting
or layout inference. All files are working copies. Never overwrite a result.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from series_kit import Q, require, json_read, ids_in, svg_read, write_new, check_relocation
from guard import _path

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


def apply(config, mapping, source, out):
    cfg, plan = json_read(config), json_read(mapping)
    require(set(cfg) == {"roles","masters"} and all(isinstance(v,dict) for v in cfg.values()),
            "need roles and masters")
    require(set(plan) == {"figure","expected","instances"} and isinstance(plan["expected"],dict)
            and plan["expected"] and all(type(v) is int and v>0 for v in plan["expected"].values())
            and isinstance(plan["instances"],dict) and plan["instances"], "invalid instance plan")
    root = svg_read(source)
    check_relocation(root, source, out)
    ids = ids_in(root)
    require(root.get("id") == plan["figure"] and isinstance(plan["figure"],str), "wrong source panel")
    require(all(e.tag != Q("style") and "style" not in e.attrib and e.tag != Q("use")
                for e in root.iter()), "stylesheet, inline CSS or use: edit natively")
    counts, records = Counter(), []
    hidden = {e for parent in root.iter() if parent.tag in {Q(s) for s in
              ("defs","clipPath","mask","symbol","marker","pattern")} for e in parent.iter()}
    for target, row in plan["instances"].items():
        require(isinstance(row,dict) and set(row) == {"role","stage"} and
                all(isinstance(v,str) and v.strip() for v in row.values()), "need role and stage")
        role = row["role"]
        e = ids.get(target)
        require(e is not None and e is not root and e not in hidden, "invalid target " + target)
        rule = cfg["roles"].get(role)
        require(isinstance(rule,dict), "missing role " + role)
        record = dict(figure=plan["figure"], id=target, **row)
        if set(rule) == {"master"}:
            require(e.tag == Q("svg"), "icon must occupy a nested svg slot")
            key = rule["master"]
            m = cfg["masters"][key]
            replace_icon(e, m)
            record.update(master=key, source=m["source"], version=m["version"], sha256=digest(m))
        else:
            require(set(rule)=={"tag","set"} and rule["tag"] in
                    ("text","path","line","polyline","polygon","rect","circle","ellipse")
                    and e.tag == Q(rule["tag"]) and not len(e), "use a matching leaf " + target)
            check_style(rule["set"], rule["tag"])
            for prop, value in rule["set"].items():
                e.set(prop, str(value))
        counts[role] += 1
        records.append(record)
    require(dict(counts)==plan["expected"], "role counts differ: " + str(dict(counts)))
    write_new(out, ET.tostring(root, encoding="utf-8", xml_declaration=True))
    print(json.dumps({"config_sha256":digest(cfg), "counts":dict(counts),
                      "instances":records}, ensure_ascii=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "mapping", "source", "out"):
        p.add_argument(key, type=Path)
    try:
        apply(**vars(p.parse_args()))
    except (ValueError, KeyError, OSError, TypeError, ET.ParseError, OverflowError) as exc:
        p.exit(2, "svg_roles: %s\n" % exc)
