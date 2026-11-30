#!/usr/bin/env python3
"""Synchronize numeric citations by stable record ID and emit editable, auditable deliverables."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import unquote

import audit_citations


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def contract_fields(case: dict) -> list[str]:
    spec = case.get("output_contract", {})
    if isinstance(spec, list):
        return [x for x in spec if isinstance(x, str)]
    if not isinstance(spec, dict):
        return []
    if isinstance(spec.get("required_fields"), list):
        return spec["required_fields"]
    if isinstance(spec.get("properties"), dict):
        return list(spec["properties"])
    return [k for k in spec if k not in {"description", "artifacts", "files", "schema"}]


def schemas(case: dict) -> dict:
    spec = case.get("output_contract", {})
    return spec.get("properties", {}) if isinstance(spec, dict) and isinstance(spec.get("properties"), dict) else {}


def empty(key: str, schema: dict) -> Any:
    kind = schema.get("type") if isinstance(schema, dict) else None
    if isinstance(kind, list):
        kind = next((x for x in kind if x != "null"), None)
    if kind == "array" or key in {"evidence_map", "change_log", "preserved_facts"}:
        return []
    if kind == "object":
        return {}
    if kind in {"number", "integer"}:
        return 0
    if kind == "boolean":
        return False
    return ""


def fit(case: dict, key: str, value: Any) -> Any:
    kind = schemas(case).get(key, {}).get("type")
    if isinstance(kind, list):
        kind = next((x for x in kind if x != "null"), None)
    if kind == "string" and not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if kind == "object" and isinstance(value, list):
        return {"items": value}
    if kind == "array" and not isinstance(value, list):
        return [value]
    return value


def contract_errors(case: dict, result: dict) -> list[str]:
    errors = []
    type_map = {"array": list, "object": dict, "string": str, "boolean": bool,
                "integer": int, "number": (int, float)}
    for key in contract_fields(case):
        if key not in result or result[key] is None:
            errors.append(f"missing/null contract field: {key}")
            continue
        kind = schemas(case).get(key, {}).get("type")
        kinds = kind if isinstance(kind, list) else [kind]
        if kind and not any(k == "null" and result[key] is None or
                            k in type_map and isinstance(result[key], type_map[k]) and
                            not (k in {"integer", "number"} and isinstance(result[key], bool)) for k in kinds):
            errors.append(f"wrong contract type for {key}: expected {kind}")
    return errors


def inventory(root: Path) -> list[dict]:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        rows.append({"path": path.relative_to(root).as_posix(), "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    return rows


def scaffold(case: dict, root: Path) -> dict:
    result = {key: empty(key, schemas(case).get(key, {})) for key in contract_fields(case)}
    result.update({"case_id": case.get("case_id") or case.get("id", ""), "status": "partial",
                   "uncertainties": [{"kind": "work_in_progress", "detail": "Early result scaffold."}],
                   "sources": inventory(root), "change_records": [{"action": "scaffold"}]})
    return result


def body_text(data: dict, input_root: Path) -> str:
    if isinstance(data.get("body"), str):
        return data["body"]
    relative = data.get("body_path")
    if not relative:
        raise ValueError("manifest needs body or body_path")
    path = (input_root / relative).resolve()
    if not path.is_relative_to(input_root.resolve()):
        raise ValueError("body_path escapes input root")
    return path.read_text(encoding="utf-8-sig")



def keep_linked_files(text, data, input_root, output_root):
    targets = re.compile(r"\]\(\s*<?(\./[^>\s)]+)|^ {0,3}\[[^\]\n]+\]:\s*<?(\./[^>\s]+)", re.MULTILINE)
    owned = {"result.json", "manuscript-cited.md", "bibliography.md", "bibliography.json",
             "references.bib", "citation-map.json", "dedup-report.json"}
    base = (input_root / data["body_path"]).parent if not isinstance(data.get("body"), str) else input_root
    input_root, output_root = input_root.resolve(), output_root.resolve()
    copied, errors = [], []
    code = list(audit_citations.code_ranges(text))
    for match in targets.finditer(text):
        if any(start <= match.start() < end for start, end in code):
            continue
        raw_target = match[1] or match[2]
        name = unquote(re.split(r"[#?]", raw_target, maxsplit=1)[0])
        relative = Path(name)
        source = (base / relative).resolve()
        output = (output_root / relative).resolve()
        if ("\\" in name or ":" in name or relative.is_absolute() or ".." in relative.parts
                or not source.is_relative_to(input_root) or not output.is_relative_to(output_root)
                or relative.as_posix() in owned):
            errors.append(f"unsafe local manuscript link: {raw_target}")
        elif not source.is_file():
            errors.append(f"missing local manuscript link: {raw_target}")
        elif relative.as_posix() not in copied:
            contents = source.read_bytes()
            if output.exists() and (not output.is_file() or output.read_bytes() != contents):
                errors.append(f"linked file conflicts with existing output: {raw_target}")
                continue
            output.parent.mkdir(parents=True, exist_ok=True)
            if not output.exists():
                output.write_bytes(contents)
            copied.append(relative.as_posix())
    return copied, list(dict.fromkeys(errors))


def decision_map(records: list[dict], decisions: list[dict]) -> tuple[dict[str, str], list[dict], list[str]]:
    aliases = {str(row["id"]): str(row["id"]) for row in records}
    log, errors = [], []
    records_by_id = {str(record["id"]): record for record in records}
    record_ids = set(aliases)
    for row in decisions:
        ids = [str(x) for x in row.get("ids", [])]
        action = row.get("decision", row.get("action", "pending"))
        if len(ids) < 2 or any(x not in record_ids for x in ids):
            errors.append(f"invalid merge decision IDs: {ids}")
            continue
        if action == "merge":
            canonical = str(row.get("canonical_id", ""))
            if not canonical or canonical not in ids or not row.get("basis"):
                errors.append(f"merge {ids} needs canonical_id within IDs and a basis")
                continue
            conflicts = sorted({field for key in ids if key != canonical
                                for field in audit_citations.conflicting_identity(records_by_id[canonical], records_by_id[key])})
            if conflicts and not row.get("identity_evidence"):
                errors.append(f"merge {ids} has conflicting {', '.join(conflicts)}; cite verified identity evidence")
                continue
            for key in ids:
                aliases[key] = canonical
        elif action not in {"keep_separate", "pending"}:
            errors.append(f"unsupported decision {action} for {ids}")
        log.append({"action": action, "ids": ids, "canonical_id": row.get("canonical_id"),
                    "basis": row.get("basis", "requires review"),
                    **({"identity_evidence": row["identity_evidence"]} if row.get("identity_evidence") else {})})
    return aliases, log, errors


def rewrite_numeric(text: str, records: list[dict], aliases: dict[str, str]) -> tuple[str, list[dict], list[str], dict[str, int]]:
    old_to_ids: dict[int, list[str]] = {}
    errors = []
    for record in records:
        number = record.get("number")
        if not isinstance(number, int) or number < 1:
            errors.append(f"{record.get('id')}: positive integer number required")
        else:
            old_to_ids.setdefault(number, []).append(str(record["id"]))
    stable_to_new: dict[str, int] = {}
    events = []

    def replace(match: re.Match) -> str:
        numbers = []
        for component in re.split(r"[,;]", match.group(1)):
            bounds = list(map(int, re.split(r"\s*[-–—]\s*", component.strip())))
            if len(bounds) == 2 and (bounds[1] < bounds[0] or bounds[1] - bounds[0] > 200):
                errors.append(f"invalid citation range: {component}")
                return match.group(0)
            numbers.extend(range(bounds[0], bounds[-1] + 1))
        new_numbers = []
        pending = []
        for old in dict.fromkeys(numbers):
            record_ids = old_to_ids.get(old, [])
            canonical_ids = {aliases.get(record_id, record_id) for record_id in record_ids}
            if len(canonical_ids) != 1:
                reason = "ambiguous old citation" if record_ids else "unresolved citation"
                errors.append(f"{reason} number: {old}")
                pending.append(str(old))
                events.append({"offset": match.start(), "original_marker": match.group(0),
                               "old_number": old, "status": "needs_review", "reason": reason,
                               "candidate_record_ids": record_ids})
                continue
            record_id = record_ids[0]
            stable = next(iter(canonical_ids))
            if stable not in stable_to_new:
                stable_to_new[stable] = len(stable_to_new) + 1
            new = stable_to_new[stable]
            if new not in new_numbers:
                new_numbers.append(new)
            events.append({"offset": match.start(), "old_number": old, "record_id": record_id,
                           "stable_id": stable, "new_number": new, "status": "resolved"})
        parts = []
        if new_numbers:
            parts.append("[" + ", ".join(map(str, new_numbers)) + "]")
        if pending:
            parts.append("⟦待核原引用号 " + ", ".join(pending) + "⟧")
        return " ".join(parts) or match.group(0)

    parts = []
    cursor = 0
    for match in audit_citations.citation_matches(text):
        parts.extend((text[cursor:match.start()], replace(match)))
        cursor = match.end()
    parts.append(text[cursor:])
    rewritten = "".join(parts)
    return rewritten, events, list(dict.fromkeys(errors)), stable_to_new


def format_record(record: dict, number: int) -> str:
    if record.get("rendered_reference"):
        return f"{number}. {str(record['rendered_reference']).strip()}"
    authors = record.get("authors", [])
    if isinstance(authors, list):
        names = []
        for item in authors:
            if isinstance(item, dict):
                names.append(" ".join(str(item.get(k, "")) for k in ("given", "family")).strip() or str(item.get("literal", "")))
            else:
                names.append(str(item))
        author_text = ", ".join(x for x in names if x)
    else:
        author_text = str(authors)
    chunks = [x for x in (author_text, str(record.get("title", "")).strip(),
                           str(record.get("container_title", record.get("journal", ""))).strip(),
                           str(record.get("year", "")).strip()) if x]
    for key, label in (("volume", "vol."), ("issue", "no."), ("pages", "pp.")):
        if record.get(key) not in (None, ""):
            chunks.append(f"{label} {record[key]}")
    article = record.get("article_number") or record.get("article-number") or record.get("eid")
    if article is not None:
        chunks.append(f"article {article}")
    d = audit_citations.doi(record.get("doi", ""))
    if d:
        chunks.append(f"https://doi.org/{d}")
    return f"{number}. " + ". ".join(chunks).rstrip(".") + "."


def bibtex(records: list[dict]) -> str:
    rows = []
    for record in records:
        kind = {"journal-article": "article", "conference-paper": "inproceedings",
                "book-chapter": "incollection"}.get(str(record.get("type", "article")),
                                                      str(record.get("type", "article")).replace("-", "") or "article")
        author_rows = record.get("authors", [])
        if isinstance(author_rows, list):
            author_text = " and ".join((" ".join(str(x.get(k, "")) for k in ("given", "family")).strip()
                                        if isinstance(x, dict) else str(x)) for x in author_rows)
        else:
            author_text = str(author_rows or "")
        fields = {"title": record.get("title"), "author": author_text,
                  "year": record.get("year"), "journal": record.get("container_title", record.get("journal")),
                  "volume": record.get("volume"), "number": record.get("issue"),
                  "pages": record.get("pages"),
                  "eid": record.get("article_number") or record.get("article-number") or record.get("eid"),
                  "doi": audit_citations.doi(record.get("doi", ""))}
        key = re.sub(r"[^A-Za-z0-9_:+./-]", "_", str(record["id"]))
        lines = [f"@{kind}{{{key},"]
        lines.extend(f"  {key} = {{{value}}}," for key, value in fields.items() if value not in (None, "", []))
        lines.append("}")
        rows.append("\n".join(lines))
    return "\n\n".join(rows) + ("\n" if rows else "")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    start = sub.add_parser("scaffold")
    start.add_argument("case", type=Path)
    start.add_argument("--input-root", type=Path, default=Path("/input"))
    start.add_argument("--out", type=Path, default=Path("/app/output/result.json"))
    done = sub.add_parser("finalize")
    done.add_argument("case", type=Path)
    done.add_argument("manifest", type=Path)
    done.add_argument("--input-root", type=Path, default=Path("/input"))
    done.add_argument("--output-root", type=Path, default=Path("/app/output"))
    args = p.parse_args()
    case = load(args.case)
    if args.command == "scaffold":
        dump(args.out, scaffold(case, args.input_root))
        return 0
    args.output_root.mkdir(parents=True, exist_ok=True)
    result = scaffold(case, args.input_root)
    dump(args.output_root / "result.json", result)
    data = load(args.manifest)
    records = data.get("records", [])
    if not records or len({str(x.get("id")) for x in records}) != len(records):
        raise ValueError("records need unique stable IDs")
    aliases, decision_log, decision_errors = decision_map(records, data.get("merge_decisions", []))
    original = body_text(data, args.input_root)
    text, events, rewrite_errors, numbering = rewrite_numeric(original, records, aliases)
    linked_files, linked_errors = keep_linked_files(original, data, args.input_root, args.output_root)
    candidate_report = audit_citations.candidates(records)
    decided_pairs = {frozenset(map(str, x.get("ids", []))) for x in decision_log
                     if x["action"] in {"merge", "keep_separate"}}
    pending_pairs = [x for x in candidate_report["candidate_pairs"]
                     if frozenset(map(str, x["ids"])) not in decided_pairs]
    by_id = {str(x["id"]): x for x in records}
    numbered = []
    for stable, number in sorted(numbering.items(), key=lambda x: x[1]):
        source = dict(by_id[stable])
        source["number"] = number
        numbered.append(source)
    audit = audit_citations.audit_numeric(text, numbered)
    claims = data.get("claims", [])
    claim_errors = []
    if events and not claims:
        claim_errors.append("citation markers need claim-to-source mappings")
    metadata_errors = []
    for record in records:
        missing = [key for key in ("title", "authors", "year") if record.get(key) in (None, "", [])]
        if missing:
            metadata_errors.append(f"{record.get('id')}: missing metadata {', '.join(missing)}")
    for claim in claims:
        ids = [aliases.get(str(x), str(x)) for x in claim.get("citation_ids", [])]
        if (not claim.get("id") or not claim.get("statement") or not ids or not claim.get("locator")
                or not claim.get("support_note")):
            claim_errors.append(f"claim {claim.get('id', '?')} needs statement, locator, citation_ids and support_note")
        for key in ids:
            if key not in numbering:
                claim_errors.append(f"claim {claim.get('id', '?')} cites unresolved record {key}")
    normalized_claims = []
    for claim in claims:
        row = dict(claim)
        original_ids = [str(x) for x in claim.get("citation_ids", [])]
        stable_ids = [aliases.get(x, x) for x in original_ids]
        row["canonical_ids"] = list(dict.fromkeys(stable_ids))
        row["citation_numbers"] = [numbering[x] for x in row["canonical_ids"] if x in numbering]
        normalized_claims.append(row)
    errors = decision_errors + rewrite_errors + claim_errors + metadata_errors + linked_errors
    errors.extend(f"malformed identifier: {x}" for x in candidate_report["review"])
    if audit["unresolved"] or audit["duplicates"] or not audit["bibliography_contiguous"] or not audit["order_consistent"]:
        errors.append("numeric citation audit failed")
    bibliography = "\n".join(format_record(row, row["number"]) for row in numbered) + ("\n" if numbered else "")
    (args.output_root / "manuscript-cited.md").write_text(text.rstrip() + "\n", encoding="utf-8")
    (args.output_root / "bibliography.md").write_text(bibliography, encoding="utf-8")
    (args.output_root / "references.bib").write_text(bibtex(numbered), encoding="utf-8")
    dump(args.output_root / "bibliography.json", numbered)
    dump(args.output_root / "citation-map.json", {"events": events, "claims": normalized_claims, "numbering": numbering})
    dump(args.output_root / "dedup-report.json", {**candidate_report, "decisions": decision_log,
                                                   "pending_pairs": pending_pairs})
    source_unreferenced = sorted({aliases.get(str(x["id"]), str(x["id"])) for x in records} - set(numbering))
    deliverable = {"manuscript": "manuscript-cited.md", "bibliography": "bibliography.md",
                   "bibtex": "references.bib",
                   "structured_bibliography": "bibliography.json", "citation_map": "citation-map.json"}
    if linked_files:
        deliverable["linked_assets"] = linked_files
    preserved = [{"id": row["id"], **{k: row[k] for k in ("doi", "volume", "issue", "pages", "article_number", "article-number", "eid", "type") if k in row}}
                 for row in records]
    result.update({"status": "success" if not errors and not pending_pairs else "partial",
                   "deliverable": fit(case, "deliverable", deliverable),
                   "evidence_map": fit(case, "evidence_map", events + normalized_claims),
                   "change_log": fit(case, "change_log", decision_log + [{"action": "renumber", "events": len(events),
                                                                           "stable_order": numbering},
                                                                          {"action": "exclude_uncited_library_records",
                                                                           "record_ids": source_unreferenced}]),
                   "preserved_facts": fit(case, "preserved_facts", preserved),
                   "uncertainties": ([{"kind": "validation", "detail": x} for x in errors] +
                                     [{"kind": "duplicate_candidate", "detail": x} for x in pending_pairs]),
                   "change_records": [{"action": "citation_sync", "markers": audit["citation_markers"]},
                                      {"action": "dedup_review", "candidates": len(candidate_report["candidate_pairs"])}],
                   "citation_audit": {**audit, "source_unreferenced": source_unreferenced,
                                      "style": data.get("style", "numeric-generic")}})
    errors.extend(contract_errors(case, result))
    if errors:
        result["status"] = "partial"
        result["uncertainties"].extend({"kind": "contract", "detail": x} for x in errors
                                        if not any(x == row.get("detail") for row in result["uncertainties"]))
    dump(args.output_root / "result.json", result)
    print(json.dumps({"status": result["status"], "audit": audit, "errors": errors,
                      "pending_pairs": len(pending_pairs)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"citation workbench: {error}", file=sys.stderr)
        raise SystemExit(2)
