#!/usr/bin/env python3
"""End-to-end regression tests for the three newly scored writing skills."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def run(*args, expected=0):
    proc = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == expected, f"{args}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    return proc


def test_edit(tmp: Path) -> None:
    skill = ROOT / "skills/academic-edit-audit/scripts"
    input_root, output_root = tmp / "edit/input", tmp / "edit/output"
    contract = {"properties": {"polished_text": {"type": "string"}, "changes": {"type": "array"},
                               "rejected_changes": {"type": "array"}, "terminology": {"type": "array"},
                               "abbreviations": {"type": "array"}, "evidence": {"type": "array"},
                               "status": {"type": "string"}, "confidence_floor": {"type": "number"}}}
    write(input_root / "case.json", {"case_id": "edit-1", "output_contract": contract})
    manifest = {"source": [{"id": "S1", "text": "At 25 °C, the signal may increase [4].",
                             "locator": "Results sentence 1"}],
                "target": [{"id": "S1", "text": "At 25 °C, the signal may increase modestly [4].",
                             "edit_type": "precision", "reason": "Added an adverb while retaining bounded wording."}],
                "glossary": [{"source": "signal", "target": "signal"}]}
    missing = tmp / "edit/missing"
    run(skill / "edit_workbench.py", "finalize", input_root / "case.json", input_root / "none.json",
        "--input-root", input_root, "--output-root", missing, expected=2)
    assert (missing / "result.json").is_file()
    write(input_root / "manifest.json", manifest)
    run(skill / "edit_workbench.py", "finalize", input_root / "case.json", input_root / "manifest.json",
        "--input-root", input_root, "--output-root", output_root)
    result = json.loads((output_root / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "success" and result["changes"][0]["reason"] and result["confidence_floor"] == 0
    manifest["target"][0]["text"] = "At 25 °C, the signal will increase modestly [4]."
    write(input_root / "strong.json", manifest)
    proc = run(skill / "edit_workbench.py", "finalize", input_root / "case.json", input_root / "strong.json",
               "--input-root", input_root, "--output-root", tmp / "edit/strong", expected=1)
    assert "claim_strength" in proc.stdout
    manifest["target"][0].update({"status": "rejected", "reason": "Retain the original hedge."})
    write(input_root / "rejected.json", manifest)
    rejected = tmp / "edit/rejected"
    run(skill / "edit_workbench.py", "finalize", input_root / "case.json", input_root / "rejected.json",
        "--input-root", input_root, "--output-root", rejected)
    assert "may increase" in (rejected / "polished.md").read_text(encoding="utf-8")
    manifest["target_text"] = "The signal will increase at 25 °C [4]."
    write(input_root / "bypass.json", manifest)
    run(skill / "edit_workbench.py", "finalize", input_root / "case.json", input_root / "bypass.json",
        "--input-root", input_root, "--output-root", rejected, expected=1)
    assert "may increase" in (rejected / "polished.md").read_text(encoding="utf-8")


def test_citations(tmp: Path) -> None:
    skill = ROOT / "skills/citation-integrity/scripts"
    input_root, output_root = tmp / "citations/input", tmp / "citations/output"
    contract = {"deliverable": "editable outputs", "evidence_map": "map", "change_log": "changes",
                "preserved_facts": "facts", "case_id": "same"}
    write(input_root / "case.json", {"case_id": "cite-1", "output_contract": contract})
    manifest = {"body": "Method A was reported [2]. Method B extended it [5], and A remained bounded [2].",
                "records": [{"id": "A", "number": 2, "title": "Method A", "authors": ["Li"], "year": 2024,
                             "doi": "10.1000/a", "volume": "2", "pages": "1-4"},
                            {"id": "B", "number": 5, "title": "Method B", "authors": ["Wu"], "year": 2023}],
                "merge_decisions": [],
                "claims": [{"id": "C1", "statement": "Method A was reported", "locator": "sentence 1",
                            "citation_ids": ["A"], "support_note": "direct report"}]}
    write(input_root / "manifest.json", manifest)
    run(skill / "citation_workbench.py", "finalize", input_root / "case.json", input_root / "manifest.json",
        "--input-root", input_root, "--output-root", output_root)
    text = (output_root / "manuscript-cited.md").read_text(encoding="utf-8")
    assert "[1]" in text and "[2]" in text and text.count("[1]") == 2
    result = json.loads((output_root / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "success" and result["citation_audit"]["order_consistent"]
    unresolved = {**manifest, "body": manifest["body"].replace("[5]", "[5, 71]")}
    write(input_root / "unresolved.json", unresolved)
    unresolved_output = tmp / "citations/unresolved"
    run(skill / "citation_workbench.py", "finalize", input_root / "case.json", input_root / "unresolved.json",
        "--input-root", input_root, "--output-root", unresolved_output, expected=1)
    assert "⟦unresolved original citation: 71⟧" in (unresolved_output / "manuscript-cited.md").read_text(encoding="utf-8")
    duplicate = json.loads(json.dumps(manifest))
    duplicate["records"].append({"id": "A2", "number": 7, "title": "Method A copy", "authors": ["Li"],
                                 "year": 2024, "doi": "https://doi.org/10.1000/a"})
    duplicate["body"] += " Copy [7]."
    write(input_root / "duplicate.json", duplicate)
    run(skill / "citation_workbench.py", "finalize", input_root / "case.json", input_root / "duplicate.json",
        "--input-root", input_root, "--output-root", tmp / "citations/pending", expected=1)
    duplicate["merge_decisions"] = [{"ids": ["A", "A2"], "decision": "merge", "canonical_id": "A",
                                      "basis": "same normalized DOI and checked record"}]
    write(input_root / "merged.json", duplicate)
    run(skill / "citation_workbench.py", "finalize", input_root / "case.json", input_root / "merged.json",
        "--input-root", input_root, "--output-root", tmp / "citations/merged")


def test_introduction(tmp: Path) -> None:
    skill = ROOT / "skills/evidence-led-introduction/scripts"
    input_root, output_root = tmp / "intro/input", tmp / "intro/output"
    contract = {"deliverable": "complete prose", "evidence_map": "map", "change_log": "changes",
                "preserved_facts": "facts", "case_id": "same"}
    write(input_root / "case.json", {"case_id": "intro-1", "output_contract": contract})
    write(input_root / "paper-a.md", "Method A was tested only under dry conditions. No humidity gradient was evaluated.")
    write(input_root / "manuscript.md", "This study evaluates a humidity gradient using method B.")
    draft = {"title": "Humidity-aware method B", "background": "Method A has been evaluated under dry conditions [A].",
             "related_work": "Prior method A was evaluated under dry conditions only [A].",
             "research_gap": "Within the supplied dry-condition study, humidity-gradient behavior remains unresolved [A].",
             "contributions": "This study evaluates a humidity gradient using method B [M].",
             "evidence": [{"id": "E1", "source": "paper-a.md", "locator": "sentence 1",
                           "excerpt": "Method A was tested only under dry conditions.", "text_path": "paper-a.md"},
                          {"id": "E2", "source": "manuscript.md", "source_kind": "manuscript", "locator": "sentence 1",
                           "excerpt": "This study evaluates a humidity gradient using method B.", "text_path": "manuscript.md"}],
             "claims": [{"id": "B1", "section": "background", "statement": "Method A has dry-condition evidence.",
                         "status": "supported", "evidence_ids": ["E1"], "source_ids": ["paper-a.md"]},
                        {"id": "C1", "section": "related_work", "statement": "Method A used dry conditions.",
                         "status": "supported", "evidence_ids": ["E1"], "source_ids": ["paper-a.md"]},
                        {"id": "G1", "section": "research_gap", "statement": "Gradient behavior is unresolved.",
                         "status": "inference", "evidence_ids": ["E1"], "depends_on": ["C1"],
                         "scope": "the supplied dry-condition study", "reason": "bounded comparison",
                         "source_ids": ["paper-a.md"]},
                        {"id": "K1", "section": "contributions", "statement": "The study evaluates a gradient.",
                         "status": "supported", "evidence_ids": ["E2"], "work_status": "completed",
                         "source_ids": ["manuscript.md"]}],
             "comparison_matrix": [{"id": "R1", "group": "conditions", "route": "method A", "object": "target",
                                    "conditions": ["dry"], "result": "tested", "limitation": "no humidity gradient",
                                    "evidence_ids": ["E1"], "claim_ids": ["C1"]}]}
    write(input_root / "draft.json", draft)
    run(skill / "introduction_workbench.py", "finalize", input_root / "case.json", input_root / "draft.json",
        "--input-root", input_root, "--output-root", output_root)
    result = json.loads((output_root / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "success" and "## Research gap" in result["deliverable"]
    broken = json.loads(json.dumps(draft))
    broken["claims"][2].pop("depends_on")
    write(input_root / "broken.json", broken)
    proc = run(skill / "introduction_workbench.py", "finalize", input_root / "case.json", input_root / "broken.json",
               "--input-root", input_root, "--output-root", tmp / "intro/broken", expected=1)
    assert "research gap needs comparison dependencies" in proc.stdout


def main() -> None:
    with TemporaryDirectory() as raw:
        tmp = Path(raw)
        test_edit(tmp)
        test_citations(tmp)
        test_introduction(tmp)
    print("3 scored-writing v3 workflows: PASS")


if __name__ == "__main__":
    main()
