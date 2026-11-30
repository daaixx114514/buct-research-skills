#!/usr/bin/env python3
"""Audit a manifest of source/target segments for alignment and factual-token drift."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import unicodedata

NUMBER = re.compile(r"(?<![\d.])[+\-−]?(?:\d+(?:[.,]\d+)*|\.\d+)(?:[eE][+\-−]?\d+)?(?!\d)")
CITE = re.compile(r"\[\s*\d+[a-z]?(?:\s*[,;–—−-]\s*\d+[a-z]?)*\s*\]|"
                  r"\\(?:cite[a-z]*|eqref|ref)\{[^}]+\}", re.I)
MATH = re.compile(r"(?<!\\)\${1,2}[^$\n]+\${1,2}|\\\([^)]*\\\)|\\\[[\s\S]*?\\\]")
UNITS = re.compile(r"(?<=[\d%])\s*((?:mM|μM|µM|nM|mol|mmol|μmol|µmol|nmol|"
                   r"mg|μg|µg|kg|g|ppm|ppb|mL|μL|µL|L|nm|μm|µm|mm|cm|m|ms|s|min|h|"
                   r"°C|K|Pa|kPa|MPa|bar|mV|V|Hz|kHz|rpm|%)(?=$|[^\w]|[\u3400-\u9fff])"
                   r"(?:\s*(?:/|[·⋅])\s*[A-Za-zμµ]+(?:[-−]?\d+)?)?)")
REF = re.compile(r"(?<![a-z])(?P<kind>fig(?:ure)?s?\.?|tables?|equations?|eq\.?|schemes?|图式|图|表|式)"
                 r"\s*[（(]?\s*(?P<number>[A-Z]?\d+(?:[.\-]\d+)*[a-z]?)", re.I)
REF_KINDS = {"图": "figure", "表": "table", "式": "equation", "图式": "scheme",
             "fig": "figure", "figure": "figure", "table": "table",
             "eq": "equation", "equation": "equation", "scheme": "scheme"}


QUANTITY = re.compile(rf"(?P<value>{NUMBER.pattern}){UNITS.pattern}")
LABEL = r"[A-Z][A-Z0-9_-]{0,11}"
PAIR = re.compile(rf"(?<![A-Za-z0-9_])({LABEL})\s*(?:\band\b|和|与|及|、)\s*({LABEL})(?![A-Za-z0-9_])")
TABLE_LABEL = re.compile(rf"^\s*\|\s*({LABEL})\s*\|(.+)\|\s*$", re.MULTILINE)


def quantities(text):
    return [(match["value"], re.sub(r"\s+", "", match[2])) for match in QUANTITY.finditer(normalize(text))]


def entity_quantities(text):
    normalized = normalize(text)
    table = [(row[1], tuple(quantities(row[2]))) for row in TABLE_LABEL.finditer(normalized)
             if quantities(row[2])]
    ordered = []
    pair = PAIR.search(normalized)
    if pair and re.search(r"\brespectively\b|分别", normalized, re.I):
        values = quantities(normalized[pair.end():])
        if len(values) == 2:
            ordered = [(label, (value,)) for label, value in zip(pair.groups(), values)]
    return set(table + ordered)


def normalize(text):
    return unicodedata.normalize("NFKC", text).replace("−", "-").replace("µ", "μ")


def counts(pattern, text):
    return Counter(re.sub(r"\s+", "", match[0] if isinstance(match, tuple) else match)
                   for match in pattern.findall(normalize(text)))


def typed_references(text):
    """Pair the element kind with its number; matching numbers alone are ambiguous."""
    result = Counter()
    for match in REF.finditer(normalize(text)):
        alias = match["kind"].casefold().rstrip(".").removesuffix("s")
        canonical = REF_KINDS[alias]
        result[f'{canonical}:{match["number"].casefold()}'] += 1
    return result


def term_hits(term, text):
    t = normalize(term).casefold()
    pattern = re.escape(t)
    if re.fullmatch(r"[a-z0-9][a-z0-9 \-]*", t):
        pattern = rf"(?<![A-Za-z0-9]){pattern}(?![A-Za-z0-9])"
    return [match.span() for match in re.finditer(pattern, normalize(text).casefold())]


def spans(term, text):
    return len(term_hits(term, text))


def applicable_terms(glossary, original):
    hits = [(index, left, right) for index, term in enumerate(glossary)
            if term["source"].strip() and term["target"].strip()
            for left, right in term_hits(term["source"], original)]
    selected = set()
    for index, left, right in hits:
        covered = any(other_left <= left and right <= other_right and other_right - other_left > right - left
                      for _, other_left, other_right in hits)
        if not covered and index not in selected:
            selected.add(index)
            yield glossary[index]


def audit(manifest):
    source = manifest["source"]
    targets = manifest["target"]
    glossary = manifest.get("glossary", [])
    issues = []
    source_ids = [item["id"] for item in source]
    target_ids = [item["id"] for item in targets]
    for label, ids in (("source", source_ids), ("target", target_ids)):
        issues.extend({"kind": "duplicate_id", "side": label, "id": key}
                      for key, n in Counter(ids).items() if n > 1)
    mapped = {entry["id"]: entry for entry in targets}
    source_set = set(source_ids)
    if [i for i in target_ids if i in source_set] != [i for i in source_ids if i in mapped]:
        issues.append({"kind": "order_drift"})
    issues.extend({"kind": "extra_id", "id": key} for key in target_ids if key not in source_set)
    comparable = 0
    for item in source:
        segment = item["id"]
        if segment not in mapped or not mapped[segment].get("text", "").strip():
            issues.append({"kind": "missing_target", "id": segment})
            continue
        original, revised = item["text"], mapped[segment]["text"]
        comparable += 1
        for label, pattern in (("number", NUMBER), ("citation", CITE), ("unit", UNITS),
                               ("formula", MATH)):
            a, b = counts(pattern, original), counts(pattern, revised)
            if a != b:
                issues.append({"kind": label, "id": segment, "source_only": dict(a-b),
                               "target_only": dict(b-a)})
        source_quantities, target_quantities = Counter(quantities(original)), Counter(quantities(revised))
        if source_quantities != target_quantities:
            issues.append({"kind": "quantity_unit_pair", "id": segment,
                           "source_only": list((source_quantities - target_quantities).elements()),
                           "target_only": list((target_quantities - source_quantities).elements())})
        source_links, target_links = entity_quantities(original), entity_quantities(revised)
        labels_before = {label for label, _ in source_links}
        labels_after = {label for label, _ in target_links}
        if labels_before and labels_before == labels_after and source_links != target_links:
            issues.append({"kind": "entity_quantity_pair", "id": segment,
                           "source_only": sorted(source_links - target_links),
                           "target_only": sorted(target_links - source_links)})
        source_refs, target_refs = typed_references(original), typed_references(revised)
        if source_refs != target_refs:
            issues.append({"kind": "figure_table_equation", "id": segment,
                           "source_only": dict(source_refs - target_refs),
                           "target_only": dict(target_refs - source_refs)})
        for term in applicable_terms(glossary, original):
            src, tgt = term["source"], term["target"]
            expected = spans(tgt, revised)
            if expected == 0:
                issues.append({"kind": "glossary_missing", "id": segment,
                               "source": src, "expected": tgt})
            for variant in term.get("disallowed", []):
                if variant and spans(variant, revised):
                    issues.append({"kind": "glossary_variant", "id": segment,
                                   "expected": tgt, "variant": variant})
    return {"source_segments": len(source), "target_segments": len(targets),
            "compared_segments": comparable, "issues": issues,
            "issue_counts": dict(Counter(issue["kind"] for issue in issues))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = audit(json.loads(args.manifest.read_text(encoding="utf-8-sig")))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return int(bool(report["issues"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"alignment audit: {error}", file=sys.stderr)
        sys.exit(2)
