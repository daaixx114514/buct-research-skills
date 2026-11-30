#!/usr/bin/env python3
"""Validate directed evidence graphs in native or benchmark contract shape."""
from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from graph_queries import audit_locations, execute


def row_id(row, kind):
    return row.get("id") or row.get(f"{kind}_id")


def evidence_key(row):
    return (str(row.get("source_id") or row.get("source") or ""),
            str(row.get("paragraph_id") or row.get("locator") or ""),
            str(row.get("excerpt") or row.get("quote") or ""))


def evidence_refs(row, evidence, known_evidence, prefix):
    refs = list(row.get("evidence_ids") or [])
    inline = row.get("evidence", [])
    if not isinstance(inline, list):
        return refs
    for index, item in enumerate(inline, 1):
        if isinstance(item, str):
            refs.append(item)
        elif isinstance(item, dict):
            key = evidence_key(item)
            eid = known_evidence.get(key)
            if not eid:
                eid = f"ev-inline-{prefix}-{index}"
                evidence.append({**item, "id": eid})
                known_evidence[key] = eid
            refs.append(eid)
    return list(dict.fromkeys(refs))


def normalize(data):
    nodes, edges = [], []
    evidence = [dict(x) for x in data.get("evidence", [])]
    known_evidence = {evidence_key(x): row_id(x, "evidence") for x in evidence}
    for index, row in enumerate(data.get("nodes", data.get("entities", [])), 1):
        item = dict(row)
        item["id"] = row_id(item, "node") or f"node-{index:04d}"
        item["evidence_ids"] = evidence_refs(row, evidence, known_evidence, f"node-{index}")
        item["label"] = item.get("label") or item.get("name") or item["id"]
        if item.get("quote"):
            ev_id = f"ev-node-{item['id']}"
            evidence.append({"id": ev_id, "source": item.get("source_id", "inline"),
                             "source_id": item.get("source_id"), "paragraph_id": item.get("paragraph_id"),
                             "locator": item.get("paragraph_id") or item.get("locator") or "inline",
                             "excerpt": item["quote"]})
            item.setdefault("evidence_ids", []).append(ev_id)
        nodes.append(item)
    for index, row in enumerate(data.get("edges", []), 1):
        item = dict(row)
        item["id"] = row_id(item, "edge") or f"edge-{index:04d}"
        item["evidence_ids"] = evidence_refs(row, evidence, known_evidence, f"edge-{index}")
        if item.get("quote"):
            ev_id = f"ev-edge-{item['id']}"
            evidence.append({"id": ev_id, "source": item.get("source_id", "inline"),
                             "source_id": item.get("source_id"), "paragraph_id": item.get("paragraph_id"),
                             "locator": item.get("paragraph_id") or item.get("locator") or "inline",
                             "excerpt": item["quote"]})
            item.setdefault("evidence_ids", []).append(ev_id)
        edges.append(item)
    for index, item in enumerate(evidence, 1):
        item.setdefault("id", item.get("evidence_id") or f"evidence-{index:04d}")
        item.setdefault("source", item.get("source_id"))
        item.setdefault("locator", item.get("paragraph_id"))
        item.setdefault("excerpt", item.get("quote"))
    aliases = []
    for row in data.get("aliases", []):
        item = dict(row)
        if item.get("decision") == "reject_merge":
            item["decision"] = "do_not_merge"
        aliases.append(item)
    return {"nodes": nodes, "edges": edges, "evidence": evidence,
            "aliases": aliases, "queries": data.get("queries", [])}


def audit(raw):
    data = normalize(raw)
    errors, warnings = [], []
    nodes, edges, evidence = {}, {}, {}

    def collect(rows, target, label):
        for row in rows:
            key = row.get("id")
            if not key:
                errors.append(f"missing {label} ID")
            elif key in target:
                errors.append(f"duplicate {label} ID: {key}")
            else:
                target[key] = row

    collect(data["nodes"], nodes, "node")
    collect(data["edges"], edges, "edge")
    collect(data["evidence"], evidence, "evidence")
    for key, row in evidence.items():
        if any(not row.get(field) for field in ("source", "locator", "excerpt")):
            errors.append(f"incomplete evidence: {key}")
    for row in [*nodes.values(), *edges.values()]:
        refs = list(dict.fromkeys(row.get("evidence_ids", [])))
        if not refs:
            errors.append(f"missing evidence: {row['id']}")
        for ref in refs:
            if ref not in evidence:
                errors.append(f"unknown evidence: {row['id']} -> {ref}")
    for key, row in edges.items():
        if row.get("source") not in nodes or row.get("target") not in nodes:
            errors.append(f"dangling edge: {key}")
        if not row.get("relation"):
            errors.append(f"missing relation: {key}")
        if row.get("direction") not in (None, "directed", "source_to_target"):
            warnings.append(f"{key}: clarify direction={row.get('direction')}")
        if row.get("source") == row.get("target") and not row.get("self_relation_reason"):
            warnings.append(f"{key}: self-loop needs an explicit reason")
        if not row.get("conditions"):
            warnings.append(f"{key}: no conditions/applicability recorded")
    alias_seen = {}
    for index, row in enumerate(data["aliases"], 1):
        alias, canonical, decision = row.get("alias"), row.get("canonical"), row.get("decision")
        if not alias or not canonical or not decision or not row.get("basis"):
            errors.append(f"alias record {index} needs alias, canonical, decision and basis")
            continue
        if decision not in {"merge", "keep_separate", "do_not_merge", "unresolved"}:
            errors.append(f"alias record {index}: unsupported decision {decision}")
        if decision == "merge" and canonical not in nodes:
            errors.append(f"alias record {index}: canonical node missing")
        if alias in alias_seen and alias_seen[alias] != canonical:
            warnings.append(f"alias collision: {alias}")
        alias_seen[alias] = canonical
    if len(data["queries"]) < 3:
        errors.append("at least three reproducible graph queries are required")
    for index, query in enumerate(data["queries"], 1):
        if not query.get("question") or not (query.get("result") or query.get("answer")):
            warnings.append(f"query {index}: needs question and result/answer")
        for edge_id in query.get("edge_ids", []):
            if edge_id not in edges:
                errors.append(f"query {index}: unknown edge {edge_id}")
    return {"ok": not errors, "nodes": len(nodes), "edges": len(edges),
            "evidence": len(evidence), "aliases": len(data["aliases"]),
            "queries": len(data["queries"]), "errors": errors,
            "warnings": list(dict.fromkeys(warnings)), "normalized": data}


def paths(data, source, target, hops, relation=None):
    nodes = {node["id"] for node in data["nodes"]}
    if source not in nodes or target not in nodes:
        raise ValueError("query endpoints must be existing node IDs")
    outgoing = defaultdict(list)
    for row in data["edges"]:
        if relation is None or relation == row["relation"]:
            outgoing[row["source"]].append(row)
    queue = deque([(source, [], {source})])
    answer, budget = [], 50000
    while queue and len(answer) < 100 and budget:
        budget -= 1
        node, chain, visited = queue.popleft()
        if node == target and chain:
            answer.append(chain)
            continue
        if len(chain) < hops:
            for row in outgoing[node]:
                if row["target"] not in visited:
                    queue.append((row["target"], chain + [row], visited | {row["target"]}))
    return {"paths": answer, "truncated": bool(queue)}


def graphml(data, out):
    root = ET.Element("graphml", xmlns="http://graphml.graphdrawing.org/xmlns")
    for key, kind in (("label", "node"), ("type", "node"), ("relation", "edge"), ("metadata", "all")):
        ET.SubElement(root, "key", id=key, attrib={"for": kind, "attr.name": key, "attr.type": "string"})
    graph = ET.SubElement(root, "graph", id="literature", edgedefault="directed")
    ids = {row["id"]: f"n{i}" for i, row in enumerate(data["nodes"])}
    refs = {row["id"]: row for row in data["evidence"]}
    for row in data["nodes"]:
        child = ET.SubElement(graph, "node", id=ids[row["id"]])
        for key in ("label", "type"):
            ET.SubElement(child, "data", key=key).text = str(row.get(key, ""))
        metadata = {**row, "evidence": [refs[k] for k in row.get("evidence_ids", []) if k in refs]}
        ET.SubElement(child, "data", key="metadata").text = json.dumps(metadata, ensure_ascii=False)
    for index, row in enumerate(data["edges"]):
        child = ET.SubElement(graph, "edge", id=f"e{index}", source=ids[row["source"]], target=ids[row["target"]])
        ET.SubElement(child, "data", key="relation").text = str(row.get("relation", ""))
        metadata = {**row, "evidence": [refs[k] for k in row.get("evidence_ids", []) if k in refs]}
        ET.SubElement(child, "data", key="metadata").text = json.dumps(metadata, ensure_ascii=False)
    ET.indent(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("graph", type=Path)
    p.add_argument("--graphml", type=Path)
    p.add_argument("--report", type=Path)
    p.add_argument("--path", nargs=2, metavar=("SOURCE", "TARGET"))
    p.add_argument("--relation")
    p.add_argument("--queries", type=Path, help="JSON list of at least three exact-filter query plans")
    p.add_argument("--query-report", type=Path)
    p.add_argument("--out-result", type=Path, help="write the graph JSON with executed queries")
    p.add_argument("--input-root", type=Path, help="verify quoted text against manifest-bound sources")
    p.add_argument("--hops", type=int, choices=range(1, 7), default=2)
    args = p.parse_args()
    raw = json.loads(args.graph.read_text(encoding="utf-8-sig"))
    if (args.query_report or args.out_result) and not args.queries:
        p.error("--query-report and --out-result require --queries")
    if args.queries:
        plans = json.loads(args.queries.read_text(encoding="utf-8-sig"))
        prepared = normalize(raw)
        raw["queries"] = execute(prepared, plans)
        raw["aliases"] = prepared["aliases"]
    result = audit(raw)
    normalized = result.pop("normalized")
    if args.input_root:
        result["errors"].extend(audit_locations(normalized, args.input_root))
        result["ok"] = not result["errors"]
    if result["ok"]:
        if args.graphml:
            graphml(normalized, args.graphml)
        if args.path:
            result["query"] = paths(normalized, *args.path, args.hops, args.relation)
        if args.query_report:
            args.query_report.parent.mkdir(parents=True, exist_ok=True)
            args.query_report.write_text(json.dumps(raw["queries"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if args.out_result:
            changes = raw.setdefault("change_records", [])
            if isinstance(changes, list):
                event = {"action": "execute_graph_queries",
                         "query_ids": [row["id"] for row in raw["queries"]],
                         "matches_per_query": [len(row["edge_ids"]) for row in raw["queries"]]}
                if event not in changes:
                    changes.append(event)
            args.out_result.parent.mkdir(parents=True, exist_ok=True)
            args.out_result.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"graph audit: {error}", file=sys.stderr)
        raise SystemExit(2)
