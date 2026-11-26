#!/usr/bin/env python3
"""Validate directed, evidence-backed literature graphs; export GraphML and trace paths."""
import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def audit(data):
    errors = []
    nodes = {}
    edges = {}
    evidence = {}

    def collect(rows, target, label):
        for row in rows:
            key = row["id"]
            if key in target:
                errors.append(f"duplicate {label} ID: {key}")
            target[key] = row

    collect(data["nodes"], nodes, "node")
    collect(data["edges"], edges, "edge")
    collect(data["evidence"], evidence, "evidence")
    for key, row in evidence.items():
        if any(not row.get(field) for field in ("source", "locator", "excerpt")):
            errors.append(f"incomplete evidence: {key}")
    for row in [*nodes.values(), *edges.values()]:
        refs = row.get("evidence_ids", [])
        if not refs:
            errors.append(f"missing evidence: {row['id']}")
        for ref in refs:
            if ref not in evidence:
                errors.append(f"unknown evidence: {row['id']} → {ref}")
    for key, row in edges.items():
        if row.get("source") not in nodes or row.get("target") not in nodes:
            errors.append(f"dangling edge: {key}")
        if not row.get("relation"):
            errors.append(f"missing relation: {key}")
    return {"nodes":len(nodes), "edges":len(edges), "evidence":len(evidence), "errors":errors}


def paths(data, source, target, hops, relation=None):
    nodes = {node["id"] for node in data["nodes"]}
    if source not in nodes or target not in nodes:
        raise ValueError("query endpoints must be existing node IDs")
    outgoing = defaultdict(list)
    for row in data["edges"]:
        if relation is None or relation == row["relation"]:
            outgoing[row["source"]].append(row)
    queue = deque([(source, [], {source})])
    answer = []
    budget = 50000
    while queue and len(answer) < 100 and budget:
        budget -= 1
        node, chain, visited = queue.popleft()
        if node == target and chain:
            answer.append(chain)
            continue
        if len(chain) < hops:
            for row in outgoing[node]:
                if row["target"] not in visited:
                    queue.append((row["target"], chain+[row], visited|{row["target"]}))
    return {"paths": answer, "truncated": bool(queue)}


def graphml(data, out):
    ns = "http://graphml.graphdrawing.org/xmlns"
    root = ET.Element("graphml", xmlns=ns)
    for key, kind in [("label", "node"), ("type", "node"), ("relation", "edge"), ("metadata", "all")]:
        ET.SubElement(root, "key", id=key, attrib={"for":kind, "attr.name":key, "attr.type":"string"})
    g = ET.SubElement(root, "graph", id="literature", edgedefault="directed")
    ids = {row["id"]: f"n{i}" for i, row in enumerate(data["nodes"])}
    refs = {row["id"]: row for row in data["evidence"]}
    groups = [("node", data["nodes"], ("label","type")), ("edge", data["edges"], ("relation",))]
    for kind, rows, keys in groups:
        for i, row in enumerate(rows):
            attrs = ({"id":ids[row["id"]]} if kind == "node" else
                     {"id":f"e{i}", "source":ids[row["source"]], "target":ids[row["target"]]})
            child = ET.SubElement(g, kind, attrib=attrs)
            for key in keys:
                ET.SubElement(child, "data", key=key).text = row.get(key, "")
            metadata = {**row, "evidence": [refs[k] for k in row["evidence_ids"]]}
            ET.SubElement(child, "data", key="metadata").text = json.dumps(metadata, ensure_ascii=False)
    ET.indent(root)
    ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("graph", type=Path)
    p.add_argument("--graphml", type=Path)
    p.add_argument("--path", nargs=2, metavar=("SOURCE", "TARGET"))
    p.add_argument("--relation")
    p.add_argument("--hops", type=int, choices=range(1, 7), default=2)
    args = p.parse_args()
    data = json.loads(args.graph.read_text(encoding="utf-8-sig"))
    result = audit(data)
    if not result["errors"]:
        if args.graphml:
            graphml(data, args.graphml)
        if args.path:
            result["query"] = paths(data, *args.path, args.hops, args.relation)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["errors"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"graph audit: {error}", file=sys.stderr)
        sys.exit(2)
