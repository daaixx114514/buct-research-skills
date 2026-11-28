"""Replay exact edge selectors against exported directed graph data."""
MISSING = object()


def get_field(row, field):
    value = row
    for name in field.split("."):
        if not isinstance(value, dict) or name not in value:
            return MISSING
        value = value[name]
    return value


def matches(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and matches(actual[key], value) for key, value in expected.items())
    return type(actual) is type(expected) and actual == expected


def replay(graph):
    records, errors = [], []
    for index, query in enumerate(graph["queries"], 1):
        fields = query.get("selector")
        if fields is None:
            continue
        if not isinstance(fields, dict) or not fields or not all(
                isinstance(key, str) and key and all(key.split(".")) for key in fields):
            errors.append(f"query {index}: use a nonempty selector of edge fields")
            continue
        allowed = {"source", "target", "relation", "conditions", "polarity", "certainty",
                   "direction", "source_id", "evidence_ids"}
        allowed.update(key for edge in graph["edges"] for key in edge)
        unknown = sorted(key for key in fields if key.split(".")[0] not in allowed)
        if unknown:
            errors.append(f"query {index}: unknown edge fields {unknown}")
            continue
        found = [edge for edge in graph["edges"] if all(
            matches(get_field(edge, key), expected) for key, expected in fields.items())]
        ids = [edge["id"] for edge in found]
        record = {"query_index": index, "question": query.get("question"), "selector": fields,
                  "edge_ids": ids, "node_ids": sorted({edge[k] for edge in found for k in ("source", "target")}),
                  "evidence_ids": sorted({key for edge in found for key in edge.get("evidence_ids", [])}),
                  "matched": len(ids)}
        records.append(record)
        if "edge_ids" in query and set(ids) != set(query["edge_ids"]):
            errors.append(f"query {index}: claimed edge IDs differ from actual matches")
    if len(records) < 3:
        errors.append("at least three queries need executable selectors")
    return {"ok": not errors, "queries": records, "errors": errors}
