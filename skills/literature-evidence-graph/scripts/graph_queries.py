
"""Execute local directed graph queries with exact edge and condition filters."""
import json
import re
import xml.etree.ElementTree as ET

EXACT = {"source", "target", "relation", "polarity", "conditions", "source_id"}


def folded(text):
    return re.sub(r"\s+", " ", text).strip()


def jats_paragraphs(path):
    root = ET.parse(path).getroot()
    paragraphs = {}
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] != "p":
            continue
        key = node.get("id") or node.get("{http://www.w3.org/XML/1998/namespace}id")
        if key:
            paragraphs.setdefault(key, []).append(folded("".join(node.itertext())))
    return paragraphs


def audit_locations(data, input_root):
    """Check quotes against original sources registered in the local corpus."""
    root = input_root.resolve()
    manifest = root / "corpus-manifest.json"
    if not manifest.is_file():
        return []
    raw = json.loads(manifest.read_text(encoding="utf-8-sig"))
    sources = raw.get("sources", []) if isinstance(raw, dict) else raw
    if not isinstance(sources, list):
        return []
    source_by_id = {row["source_id"]: row for row in sources
                    if isinstance(row, dict) and isinstance(row.get("source_id"), str)}
    errors = []
    resolved = {}
    for item in data.get("evidence", []):
        identity = item.get("source_id") or item.get("source")
        source = source_by_id.get(identity, {})
        tag = item.get("id", "?")
        if not source and item.get("source_id") and source_by_id:
            errors.append(f"{tag}: source_id not registered in corpus")
            continue
        path = source.get("path")
        if not isinstance(path, str):
            continue
        candidate = (root / path).resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            errors.append(f"{tag}: named source is unavailable within the corpus")
            continue
        paragraph = item.get("paragraph_id")
        if source.get("paragraph_id") and source["paragraph_id"] != paragraph:
            errors.append(f"{tag}: paragraph not in the declared source location")
            continue
        try:
            suffix = candidate.suffix.lower()
            if suffix in {".xml", ".jats"} and paragraph:
                if candidate not in resolved:
                    resolved[candidate] = jats_paragraphs(candidate)
                matches = resolved[candidate].get(paragraph, [])
                if len(matches) != 1:
                    errors.append(f"{tag}: unknown or ambiguous JATS paragraph {paragraph}")
                    continue
                content = matches[0]
            elif suffix in {".txt", ".md", ".csv", ".tsv"}:
                if candidate not in resolved:
                    resolved[candidate] = folded(candidate.read_text(encoding="utf-8-sig"))
                content = resolved[candidate]
            else:
                continue
        except (OSError, UnicodeError, ET.ParseError) as error:
            errors.append(f"{tag}: could not read named source: {error}")
            continue
        excerpt = item.get("excerpt")
        if isinstance(excerpt, str) and folded(excerpt) not in content:
            errors.append(f"{tag}: quotation not found in the named source location")
    return errors


def execute(graph, queries):
    if not isinstance(queries, list) or len(queries) < 3:
        raise ValueError("provide at least three query definitions")
    results, used = [], set()
    nodes = {row["id"] for row in graph["nodes"]}
    evidence = {row["id"]: row for row in graph["evidence"]}
    for query in queries:
        if not isinstance(query, dict):
            raise ValueError("query definitions must be objects")
        qid, question, filters = query.get("id"), query.get("question"), query.get("filters")
        if not isinstance(qid, str) or not qid.strip() or qid in used:
            raise ValueError("each query needs a unique nonempty id")
        if not isinstance(question, str) or not question.strip() or not isinstance(filters, dict) or not filters:
            raise ValueError(f"{qid}: question and nonempty exact filters required")
        used.add(qid)
        missing = set(filters) - EXACT
        if missing:
            raise ValueError(f"{qid}: unsupported filters {sorted(missing)}")
        for endpoint in {"source", "target"} & set(filters):
            if filters[endpoint] not in nodes:
                raise ValueError(f"{qid}: unknown endpoint {filters[endpoint]}")
        conditions = filters.get("conditions", {})
        if not isinstance(conditions, dict) or any(type(v) not in (str, int, float, bool) for v in conditions.values()):
            raise ValueError(f"{qid}: conditions must map names to explicit scalar values")
        hits = []
        for edge in graph["edges"]:
            if any(edge.get(k) != filters[k] for k in set(filters) & {"source", "target", "relation", "polarity"}):
                continue
            actual = edge.get("conditions", {})
            if conditions and (not isinstance(actual, dict) or any(
                    k not in actual or type(actual[k]) is not type(v) or actual[k] != v for k, v in conditions.items())):
                continue
            refs = [evidence.get(key, {}) for key in edge.get("evidence_ids", [])]
            if "source_id" in filters:
                refs = [item for item in refs if item.get("source_id") == filters["source_id"]]
                if not refs:
                    continue
            hits.append({"id": edge["id"], "source": edge["source"], "target": edge["target"],
                         "relation": edge.get("relation"), "conditions": actual, "evidence": refs})
        results.append({"id": qid, "question": question, "filters": filters, "status": "executed",
                        "answer": (f"{len(hits)} directed matches in the graph" if hits else
                                   "No matching edge in the supplied graph under these filters"),
                        "edge_ids": [edge["id"] for edge in hits],
                        "node_ids": sorted({edge[key] for edge in hits for key in ("source", "target")}),
                        "result": hits})
    return results

