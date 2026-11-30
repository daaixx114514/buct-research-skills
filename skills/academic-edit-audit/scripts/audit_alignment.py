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
TYPED_REF = re.compile(
    r"(?:\b(fig(?:ure)?s?\.?|tables?|equations?|eq\.?|scheme)\s*|([图表式])\s*)"
    r"([A-Z]?\d+(?:[.\-]\d+)*[a-z]?)", re.I
)
NAMED_GROUP = r"(?:film|group|sample|sensor|channel|arm|batch|reactor)\s+[A-Z0-9][A-Z0-9_\-]*"
MEASUREMENT = (r"(?P<value>[+\-]?(?:\d+(?:\.\d+)?|\.\d+))\s*"
               r"(?P<unit>mV|V|kPa|Pa|bar|mM|nM|μM|mg|μg|g|%|nm|μm|cm|°C|K|mL|L|ms|min|s|h)(?![\w.])")
VALUE_FIRST = re.compile(rf"{MEASUREMENT}\s+(?:for|in)\s+(?:the\s+)?(?P<entity>{NAMED_GROUP})\b", re.I)
ENTITY_FIRST = re.compile(
    rf"\b(?P<entity>{NAMED_GROUP})\s*(?:=|:|(?:was|were|had|yielded|reached)\s+)\s*{MEASUREMENT}",
    re.I,
)
TEX_COMMAND = re.compile(r"\\(?:[A-Za-z@]+\*?|[^\w\s])")
NEGATION = re.compile(r"\b(?:no|not|neither|never|without|fail(?:ed|s|ing)?\s+to|unlikely)\b|"
                      r"(?:未|无|不|没有|不能|无法)", re.I)
WEAK = re.compile(r"\b(?:may|might|could|suggest(?:s|ed)?|indicat(?:e|es|ed)|appears?|"
                  r"associated\s+with|correlat(?:e|es|ed|ion)\s+with|potentially)\b|"
                  r"(?:可能|或许|提示|表明|相关)", re.I)
STRONG = re.compile(r"\b(?:will|always|proves?|demonstrates?|confirms?|establishes?|causes?)\b|"
                    r"(?:必然|始终|证明|证实|导致)", re.I)
UP = re.compile(r"\b(?:increase[ds]?|increasing|higher|improve[ds]?|enhanc(?:e[ds]?|ing)|upregulat\w*)\b|"
                r"(?:升高|增加|增强|改善|上调)", re.I)
DOWN = re.compile(r"\b(?:decrease[ds]?|decreasing|lower|reduce[ds]?|reduction|worsen\w*|downregulat\w*)\b|"
                  r"(?:降低|减少|减弱|恶化|下调)", re.I)
NEGATED_SUBJECT = re.compile(r"(?:^|[.;,]\s*|\bbut\s+)(?:the\s+)?"
                             r"([A-Za-z][A-Za-z0-9_-]*(?:\s+[A-Za-z][A-Za-z0-9_-]*){0,3})\s+"
                             r"(?:did|does|do|is|are|was|were|has|have|had|can|could|will|would)\s+not\b", re.I)
COMPARISON = re.compile(r"(?:^|[.;,]\s*)(?:the\s+)?"
                        r"([A-Za-z][A-Za-z0-9_-]*(?:\s+[A-Za-z][A-Za-z0-9_-]*){0,3})\s+"
                        r"(?:was|were|is|are)\s+[^;,]{0,40}?\b"
                        r"(higher|lower|greater|less|more|fewer)\s+than\s+(?:the\s+)?"
                        r"([A-Za-z][A-Za-z0-9_-]*(?:\s+[A-Za-z][A-Za-z0-9_-]*){0,3})", re.I)


def normalize(text):
    return unicodedata.normalize("NFKC", text).replace("−", "-").replace("µ", "μ")


def counts(pattern, text):
    return Counter(re.sub(r"\s+", "", match[0] if isinstance(match, tuple) else match)
                   for match in pattern.findall(normalize(text)))


def spans(term, text):
    t = normalize(term).casefold()
    pattern = re.escape(t)
    if re.fullmatch(r"[a-z0-9][a-z0-9 \-]*", t):
        pattern = rf"(?<![A-Za-z0-9]){pattern}(?![A-Za-z0-9])"
    return len(re.findall(pattern, normalize(text).casefold()))


def relation_signatures(pattern, text):
    return [tuple(normalize(x).strip(" .,").casefold() for x in match.groups())
            for match in pattern.finditer(text)]


def cross_references(text):
    keys = []
    for en, zh, number in TYPED_REF.findall(normalize(text)):
        label = (en or zh).casefold().rstrip(".")
        if label.startswith("fig") or label == "图":
            label = "figure"
        elif label.startswith("table") or label == "表":
            label = "table"
        elif label.startswith("eq") or label == "式":
            label = "equation"
        keys.append((label, number.casefold()))
    return Counter(keys)


def measurement_links(text):
    return {
        (match["entity"].casefold(), match["value"], match["unit"])
        for pattern in (VALUE_FIRST, ENTITY_FIRST)
        for match in pattern.finditer(normalize(text))
    }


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
                               ("formula", MATH), ("tex_command", TEX_COMMAND)):
            a, b = counts(pattern, original), counts(pattern, revised)
            if a != b:
                issues.append({"kind": label, "id": segment, "source_only": dict(a-b),
                               "target_only": dict(b-a)})
        if cross_references(original) != cross_references(revised):
            issues.append({"kind": "figure_table_equation", "id": segment})
        links_before, links_after = measurement_links(original), measurement_links(revised)
        entities_before = {entity for entity, _, _ in links_before}
        entities_after = {entity for entity, _, _ in links_after}
        if len(entities_before) >= 2 and entities_before == entities_after and links_before != links_after:
            issues.append({"kind": "entity_value", "id": segment,
                           "source": sorted(links_before), "target": sorted(links_after)})
        source_negated = relation_signatures(NEGATED_SUBJECT, original)
        target_negated = relation_signatures(NEGATED_SUBJECT, revised)
        if (bool(NEGATION.search(original)) != bool(NEGATION.search(revised)) or
                source_negated and target_negated and source_negated != target_negated):
            issues.append({"kind": "negation_scope", "id": segment})
        if WEAK.search(original) and not WEAK.search(revised):
            issues.append({"kind": "claim_strength", "id": segment,
                           "detail": "bounded wording was removed or strengthened"})
        source_direction = (bool(UP.search(original)), bool(DOWN.search(original)))
        target_direction = (bool(UP.search(revised)), bool(DOWN.search(revised)))
        if source_direction in {(True, False), (False, True)} and target_direction in {(True, False), (False, True)} \
                and source_direction != target_direction:
            issues.append({"kind": "direction_reversal", "id": segment})
        if relation_signatures(COMPARISON, original) != relation_signatures(COMPARISON, revised) and \
                relation_signatures(COMPARISON, original) and relation_signatures(COMPARISON, revised):
            issues.append({"kind": "direction_reversal", "id": segment,
                           "detail": "comparison subject/object or direction changed"})
        for term in glossary:
            src, tgt = term["source"], term["target"]
            if not src.strip() or not tgt.strip():
                continue
            src_count = spans(src, original)
            if not src_count:
                continue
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
