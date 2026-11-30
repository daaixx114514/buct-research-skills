#!/usr/bin/env python3
"""Validate atomic evidence records and emit one TriG nanopublication per record."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

PREFIXES = """@prefix np: <http://www.nanopub.org/nschema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix ev: <https://w3id.org/biolink/vocab/> .
"""
# Local data predicates are URNs: the exporter does not claim external ontology mappings.
PREFIXES = PREFIXES.replace("@prefix ev: <https://w3id.org/biolink/vocab/> .",
                            "@prefix ev: <urn:paper-evidence:terms:> .")


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing text: {field}")
    return value.strip()


def lit(value):
    s = json.dumps(str(value), ensure_ascii=False)
    return re.sub(r"\\(?:/|b|f)", lambda m: {r"\/":"/", r"\b":r"\u0008", r"\f":r"\u000c"}[m[0]], s)


def iri(value):
    value = require_text(value, "IRI")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*:[^\x00-\x20<>\"{}|^\\\x60]+", value):
        raise ValueError(f"invalid absolute IRI: {value}")
    return f"<{value}>"


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def publication_iri(record):
    content = [require_text(record.get(key), key)
               for key in ("subject", "predicate", "object", "statement")]
    content.extend([record.get("conditions", {}), record["evidence"]])
    return "urn:paper-evidence:np:" + digest(content)


def emit(data):
    result = [PREFIXES]
    ids = set()
    for record in data["records"]:
        subject, relation, obj, statement = [require_text(record.get(k), k)
                                             for k in ("subject", "predicate", "object", "statement")]
        evidence = record["evidence"]
        if not evidence:
            raise ValueError(f"assertion needs direct evidence: {statement}")
        confidence = record["confidence"]
        level = require_text(confidence.get("level"), "confidence.level")
        rationale = require_text(confidence.get("basis"), "confidence.basis")
        scope = record.get("conditions", {})
        base = publication_iri(record)
        if base in ids:
            raise ValueError(f"duplicate assertion and evidence: {statement}")
        ids.add(base)
        node = lambda suffix: iri(f"{base}:{suffix}")
        assertion, provenance, info, head, proposition = [node(s) for s in ("assertion", "provenance", "pubinfo", "head", "claim")]
        np = iri(base)
        relations = [
            f"{proposition} a rdf:Statement",
            f"rdf:subject {iri(record['subject_iri']) if record.get('subject_iri') else node('subject')}",
            f"rdf:predicate {iri(record['predicate_iri']) if record.get('predicate_iri') else iri('urn:paper-evidence:predicate:'+digest(relation.casefold()))}",
            f"rdf:object {iri(record['object_iri']) if record.get('object_iri') else lit(obj)}",
            f"ev:subjectLabel {lit(subject)}", f"ev:relationLabel {lit(relation)}",
            f"ev:objectLabel {lit(obj)}", f"dct:description {lit(statement)}",
        ]
        if scope:
            relations.append(f"ev:conditions {lit(json.dumps(scope, ensure_ascii=False, sort_keys=True))}")
        structured = record.get("object_structured", record.get("object_quantity"))
        if structured:
            relations.append(f"ev:structuredObject {lit(json.dumps(structured, ensure_ascii=False, sort_keys=True))}^^rdf:JSON")
        result.extend([f"{head} {{ {np} a np:Nanopublication ; np:hasAssertion {assertion} ;"
                       f" np:hasProvenance {provenance} ; np:hasPublicationInfo {info} . }}",
                       f"{assertion} {{ " + " ;\n  ".join(relations) + " . }",
                       f"{provenance} {{"])
        for n, ev in enumerate(evidence, 1):
            source = ev["source"]
            title = require_text(source.get("title"), "source.title")
            quote = require_text(ev.get("excerpt"), "evidence.excerpt")
            loc = require_text(ev.get("locator"), "evidence.locator")
            src = iri(source["iri"]) if source.get("iri") else (
                iri("https://doi.org/"+source["doi"]) if source.get("doi") else
                iri("urn:paper-evidence:source:"+digest(source)))
            evnode = node(f"evidence-{n}")
            result.append(f"  {assertion} prov:wasDerivedFrom {evnode} .")
            evidence_terms = [f"prov:wasDerivedFrom {src}", f"ev:locator {lit(loc)}", f"rdf:value {lit(quote)}"]
            for key, predicate in (("support", "ev:evidenceSupport"), ("paragraph_id", "ev:paragraphId")):
                if ev.get(key):
                    evidence_terms.append(f"{predicate} {lit(ev[key])}")
            result.append(f"  {evnode} " + " ; ".join(evidence_terms) + " .")
            metadata = [f"dct:title {lit(title)}"]
            for author in source.get("authors", []):
                metadata.append(f"dct:creator {lit(author)}")
            for key, predicate in (("year", "dct:date"), ("version", "dct:hasVersion"),
                                   ("doi", "dct:identifier"), ("path", "ev:sourcePath")):
                if source.get(key):
                    metadata.append(f"{predicate} {lit(source[key])}")
            result.append(f"  {src} " + " ; ".join(metadata) + " .")
        record_link = f"ev:recordId {lit(record['id'])} ; " if record.get("id") else ""
        result.extend(["}", f"{info} {{ {np} dct:identifier {lit(base)} ; {record_link}"
                       f" ev:confidenceLevel {lit(level)} ; ev:confidenceBasis {lit(rationale)} . }}", ""])
    return "\n".join(result), len(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("trig", type=Path)
    args = parser.parse_args()
    result, n = emit(json.loads(args.ledger.read_text(encoding="utf-8-sig")))
    try:
        from rdflib import Dataset
    except ImportError:
        parser_backend = "optional RDFLib parser unavailable"
    else:
        graphs = Dataset()
        graphs.parse(data=result, format="trig")
        parser_backend = f"RDFLib confirmed {sum(1 for g in graphs.graphs() if len(g))} named graphs"
    args.trig.write_text(result + "\n", encoding="utf-8")
    print(f"{n} nanopublications; {parser_backend}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"nanopub: {error}", file=sys.stderr)
        sys.exit(2)
