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
REF = re.compile(r"(?:fig(?:ure)?s?\.?|tables?|equations?|eq\.?|scheme|图|表|式)\s*"
                 r"([A-Z]?\d+(?:[.\-]\d+)*[a-z]?)", re.I)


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
                               ("formula", MATH), ("figure_table_equation", REF)):
            a, b = counts(pattern, original), counts(pattern, revised)
            if a != b:
                issues.append({"kind": label, "id": segment, "source_only": dict(a-b),
                               "target_only": dict(b-a)})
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
