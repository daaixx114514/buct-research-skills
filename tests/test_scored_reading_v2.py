#!/usr/bin/env python3
"""End-to-end regression tests for the four scored reading skills."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, str):
        path.write_text(value, encoding="utf-8")
    else:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def run(*args, expected=0):
    proc = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == expected, f"{args}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    return proc


def test_contract_and_pdf(tmp):
    skill = ROOT / "skills/pdf-layout-evidence/scripts"
    input_root, output_root, work_root = tmp / "pdf/input", tmp / "pdf/output", tmp / "pdf/work"
    names = ["case_id", "case_identifiers", "sections", "text_blocks", "tables", "figures",
             "formulas", "claims", "evidence", "coverage", "status", "uncertainties"]
    properties = {name: {"type": "array" if name in {"sections", "text_blocks", "tables", "figures", "formulas", "claims", "evidence", "uncertainties"}
                         else "object" if name in {"case_identifiers", "coverage"} else "string"}
                  for name in names}
    properties["confidence_floor"] = {"type": "number"}
    case = {"case_id": "pdf-1", "output_contract": {"properties": properties}}
    write(input_root / "case.json", case)
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Abstract", fontsize=15)
    page.insert_text((72, 100), "Evidence sentence with value 5 mg/L.", fontsize=10)
    page = doc.new_page()
    page.insert_textbox((48, 70, 250, 140), "Left column evidence.\nSecond left line.", fontsize=10)
    page.insert_textbox((324, 70, 550, 140), "Right column residual evidence.\nSecond right line.", fontsize=10)
    page.insert_text((48, 220), "Data availability", fontsize=12)
    page.insert_text((48, 245), "Archive identifiers are A-1 and A-2.", fontsize=10)
    doc.save(input_root / "paper.pdf")
    run(skill / "build_result.py", input_root / "case.json", input_root / "paper.pdf",
        "--input-root", input_root, "--output-root", output_root, "--work-root", work_root)
    result = json.loads((output_root / "result.json").read_text(encoding="utf-8"))
    assert result["case_id"] == "pdf-1" and result["text_blocks"] and result["evidence"]
    page_two = [x["text"] for x in result["text_blocks"] if x["page"] == 2]
    assert next(i for i, x in enumerate(page_two) if x.startswith("Right column")) < page_two.index("Data availability")
    assert result["confidence_floor"] == 0
    broken = dict(result)
    broken["coverage"] = None
    write(output_root / "broken.json", broken)
    proc = run(skill / "contract_tools.py", "verify", input_root / "case.json", output_root / "broken.json",
               "--input-root", input_root, "--output-root", output_root, expected=1)
    assert "null contract field: coverage" in proc.stdout
    broken = json.loads(json.dumps(result))
    broken["confidence_floor"] = "0.80"
    broken["text_blocks"][0].update({"page": 99, "block_id": "p0099-b999"})
    write(output_root / "forged.json", broken)
    proc = run(skill / "contract_tools.py", "verify", input_root / "case.json", output_root / "forged.json",
               "--input-root", input_root, "--output-root", output_root, expected=1)
    assert "wrong type" in proc.stdout and "exceeds pages_total" in proc.stdout
    same_page = json.loads(json.dumps(result))
    same_page["text_blocks"][0]["block_id"] = "p0001-b999"
    write(output_root / "same-page-forged.json", same_page)
    proc = run(skill / "contract_tools.py", "verify", input_root / "case.json", output_root / "same-page-forged.json",
               "--input-root", input_root, "--output-root", output_root, expected=1)
    assert "lacks matching evidence anchor" in proc.stdout


def test_translation(tmp):
    skill = ROOT / "skills/bilingual-paper-alignment/scripts"
    input_root, output_root = tmp / "translation/input", tmp / "translation/output"
    fields = ["case_id", "case_identifiers", "translation_result", "translated_segments", "glossary",
              "findings", "evidence", "coverage", "status", "uncertainties"]
    write(input_root / "case.json", {"case_id": "tr-1", "output_contract": {"required_fields": fields,
                                                                                "required_files": ["translation.md"]}})
    manifest = {"source": [{"id": "S1", "text": "At 5 mg/L, no increase was detected [2].",
                             "source_locator": {"page": 1}}],
                "target": [{"id": "S1", "text": "在 5 mg/L 下，未检测到升高 [2]。", "basis": "direct_translation"}],
                "glossary": [{"source": "increase", "target": "升高"}],
                "language": {"source": "en", "target": "zh-CN"}}
    write(input_root / "aligned.json", manifest)
    run(skill / "translation_workbench.py", "finalize", input_root / "case.json", input_root / "aligned.json",
        "--input-root", input_root, "--output-root", output_root)
    result = json.loads((output_root / "result.json").read_text(encoding="utf-8"))
    assert result["translated_segments"][0]["protected_tokens"]
    assert (output_root / "translation.md").is_file()
    manifest["target"][0]["text"] = "在 50 mg/L 下，未检测到升高 [2]。"
    write(input_root / "drift.json", manifest)
    proc = run(skill / "audit_alignment.py", input_root / "drift.json", expected=1)
    assert '"number"' in proc.stdout


def test_notes(tmp):
    skill = ROOT / "skills/paper-evidence-notes/scripts"
    input_root, output_root = tmp / "notes/input", tmp / "notes/output"
    fields = ["case_id", "paper_card", "summary", "sections", "knowledge_points", "anchors",
              "findings", "coverage", "status", "uncertainties"]
    write(input_root / "case.json", {"case_id": "note-1", "output_contract": {"required_fields": fields}})
    write(input_root / "paper.txt", "The measured value was 7.2 min under condition A.")
    card = {key: "reported" for key in ("title", "authors", "year", "research_question", "data",
                                         "methods", "conditions", "main_findings", "limitations", "conclusions")}
    draft = {"paper_card": card, "summary": "A concise supported summary.",
             "sections": [{"section_id": "sec-1", "title": "Results", "order": 1,
                           "key_points": ["The measured value was 7.2 min."]}],
             "knowledge_points": [{"id": "kp-1", "statement": "The measured value was 7.2 min.",
                                    "status": "supported", "anchor_ids": ["a-1"]}],
             "anchors": [{"id": "a-1", "source": "paper.txt", "locator": "line 1",
                           "quote": "The measured value was 7.2 min under condition A.",
                           "text_path": "paper.txt", "target_ids": ["kp-1", "sec-1"]}],
             "findings": [], "coverage": {"sections_expected": 1, "sections_covered": 1}}
    write(input_root / "draft.json", draft)
    early = tmp / "notes/early-output"
    run(skill / "notes_workbench.py", "finalize", input_root / "case.json", input_root / "missing.json",
        "--input-root", input_root, "--output-root", early, expected=2)
    assert (early / "result.json").is_file()
    run(skill / "notes_workbench.py", "finalize", input_root / "case.json", input_root / "draft.json",
        "--input-root", input_root, "--output-root", output_root)
    assert (output_root / "notes.md").read_text(encoding="utf-8").startswith("# reported")
    in_place = tmp / "notes/in-place"
    write(in_place / "result.json", draft)
    run(skill / "notes_workbench.py", "finalize", input_root / "case.json", in_place / "result.json",
        "--input-root", input_root, "--output-root", in_place)
    saved = json.loads((in_place / "result.json").read_text(encoding="utf-8"))
    assert saved["paper_card"]["title"] == "reported" and saved["anchors"]


def test_graph(tmp):
    skill = ROOT / "skills/literature-evidence-graph/scripts"
    root = tmp / "graph"
    graph = {"entities": [
                {"node_id": "n1", "name": "Alloy A", "type": "material", "source_id": "p1",
                 "paragraph_id": "p1-s1", "quote": "Alloy A was measured using method B."},
                {"node_id": "n2", "name": "method B", "type": "method", "source_id": "p1",
                 "paragraph_id": "p1-s1", "quote": "Alloy A was measured using method B."}],
             "edges": [{"edge_id": "e1", "source": "n1", "target": "n2", "relation": "measured_by",
                        "direction": "source_to_target", "conditions": {"temperature": "50 C"},
                        "source_id": "p1", "paragraph_id": "p1-s1",
                        "quote": "Alloy A was measured using method B."}],
             "aliases": [{"alias": "A", "canonical": "n1", "decision": "merge", "basis": "explicit label"}],
             "queries": [{"question": f"query {i}", "result": "n1 -> n2", "edge_ids": ["e1"]}
                         for i in range(1, 4)]}
    write(root / "graph.json", graph)
    run(skill / "audit_graph.py", root / "graph.json", "--graphml", root / "graph.graphml",
        "--path", "n1", "n2", "--hops", "1")
    assert (root / "graph.graphml").is_file()
    graph["queries"] = graph["queries"][:1]
    write(root / "one-query.json", graph)
    proc = run(skill / "audit_graph.py", root / "one-query.json", expected=1)
    assert "at least three" in proc.stdout
    graph["queries"] = [{"question": f"query {i}", "result": "n1 -> n2", "edge_ids": ["e1"]}
                        for i in range(1, 4)]
    graph["edges"][0]["target"] = "missing"
    write(root / "broken.json", graph)
    proc = run(skill / "audit_graph.py", root / "broken.json", expected=1)
    assert "dangling edge" in proc.stdout


def main():
    with TemporaryDirectory() as raw:
        tmp = Path(raw)
        test_contract_and_pdf(tmp)
        test_translation(tmp)
        test_notes(tmp)
        test_graph(tmp)
    print("4 scored-reading v2 workflows: PASS")


if __name__ == "__main__":
    main()
