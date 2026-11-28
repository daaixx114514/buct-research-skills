#!/usr/bin/env python3
"""Prepare or finalize an auditable, segment-aligned scientific translation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

import audit_alignment
import contract_tools


def protected(text: str) -> list[str]:
    patterns = (audit_alignment.NUMBER, audit_alignment.CITE, audit_alignment.MATH,
                audit_alignment.UNITS, audit_alignment.REF)
    values = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            token = match.group(0).strip()
            if token and token not in values:
                values.append(token)
    return values


def prepare(source: Path, out: Path) -> None:
    if source.suffix.lower() == ".json":
        raw = contract_tools.load(source)
        rows = raw if isinstance(raw, list) else raw.get("segments", raw.get("source", []))
    else:
        from source_segments import source_rows
        rows = source_rows(source)
    segments = []
    for index, row in enumerate(rows, 1):
        text = row["text"] if isinstance(row, dict) else str(row)
        segment_id = (row.get("id") if isinstance(row, dict) else None) or f"S{index:04d}"
        segments.append({"id": segment_id, "text": text,
                         "source_file": (row.get("source_file") or row.get("source_locator", {}).get("source") or source.name) if isinstance(row, dict) else source.name,
                         "source_locator": row.get("source_locator", {}) if isinstance(row, dict) else {},
                         "protected_tokens": protected(text)})
    contract_tools.dump(out, {"source": segments,
                              "target": [{"id": s["id"], "text": "", "basis": "direct_translation"} for s in segments],
                              "glossary": [], "language": {"source": "auto", "target": "zh-CN"}})


def finalize(args) -> int:
    case = contract_tools.load(args.case)
    result = contract_tools.scaffold(case, args.input_root)
    contract_tools.dump(args.output_root / "result.json", result)
    manifest = contract_tools.load(args.manifest)
    audit = audit_alignment.audit(manifest)
    by_target = {x["id"]: x for x in manifest.get("target", [])}
    translated = []
    evidence = []
    for item in manifest.get("source", []):
        target = by_target.get(item["id"], {})
        translated.append({"segment_id": item["id"], "source": item.get("text", ""),
                           "translation": target.get("text", ""),
                           "status": "translated" if target.get("text", "").strip() else "missing",
                           "protected_tokens": item.get("protected_tokens") or protected(item.get("text", "")),
                           "glossary_terms": [g["source"] for g in manifest.get("glossary", [])
                                              if g.get("source") and g["source"] in item.get("text", "")],
                           "basis": target.get("basis", "direct_translation"),
                           "source_locator": item.get("source_locator", {})})
        evidence.append({"evidence_id": f"src-{item['id']}",
                         "source": item.get("source_file") or item.get("source_locator", {}).get("source") or "source",
                         "locator": item.get("source_locator", {"segment_id": item["id"]}),
                         "quote": item.get("text", "")})
    values = {
        "case_identifiers": {"case_id": result.get("case_id")},
        "translation_result": {"text": "\n\n".join(x["translation"] for x in translated),
                               "source_language": manifest.get("language", {}).get("source", "auto"),
                               "target_language": manifest.get("language", {}).get("target", "zh-CN")},
        "translated_segments": translated, "glossary": manifest.get("glossary", []),
        "findings": audit["issues"], "evidence": evidence,
        "coverage": {"source_segments": audit["source_segments"],
                     "translated_segments": audit["compared_segments"],
                     "ratio": (audit["compared_segments"] / audit["source_segments"]
                               if audit["source_segments"] else 0.0)},
    }
    for key, value in values.items():
        if key in result or key in contract_tools.field_names(contract_tools.contract_spec(case)):
            result[key] = value
    gaps = manifest.get("unresolved", [])
    result["status"] = "complete" if translated and not audit["issues"] and not gaps else "partial"
    result["uncertainties"] = ([{"kind": issue["kind"], "detail": issue} for issue in audit["issues"]]
                               or [{"kind": "semantic_review", "detail": "Read negation, comparison scope and terminology in context."}])
    if gaps:
        result["uncertainties"] = gaps + [item for item in result["uncertainties"] if item.get("kind") != "semantic_review"]
    result["change_records"] = [{"action": "align", "segments": len(translated)},
                                {"action": "audit", "issue_counts": audit["issue_counts"]}]
    contract_tools.dump(args.output_root / "translation-audit.json", audit)
    contract_tools.dump(args.output_root / "result.json", result)
    markdown = []
    for segment in translated:
        markdown.extend((f"## {segment['segment_id']}", "", segment["source"], "",
                         segment["translation"], "",
                         str(segment["source_locator"]), ""))
    (args.output_root / "translation.md").write_text("\n".join(markdown).rstrip() + "\n", encoding="utf-8")
    report = contract_tools.verify(case, result, args.input_root, args.output_root)
    contract_tools.dump(args.output_root / "validation.json", report)
    print(json.dumps({"alignment": audit, "contract": report}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] and not audit["issues"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("source", type=Path)
    prep.add_argument("out", type=Path)
    done = sub.add_parser("finalize")
    done.add_argument("case", type=Path)
    done.add_argument("manifest", type=Path)
    done.add_argument("--input-root", type=Path, default=Path("/input"))
    done.add_argument("--output-root", type=Path, default=Path("/app/output"))
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.source, args.out)
        print(args.out)
        return 0
    return finalize(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"translation workbench: {error}", file=sys.stderr)
        raise SystemExit(2)
