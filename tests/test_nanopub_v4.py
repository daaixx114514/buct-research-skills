#!/usr/bin/env python3
"""Regression checks for the contract-complete nanopublication workbench."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/evidence-nanopublications/scripts/nanopub_workbench.py"


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def run(*args, expected=0):
    proc = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == expected, f"{args}\n{proc.stdout}\n{proc.stderr}"
    return proc


def main() -> None:
    with TemporaryDirectory() as raw:
        root = Path(raw)
        input_root, output_root = root / "input", root / "output"
        case = {"case_id": "np-1", "output_contract": {"properties": {
            "nanopublications": {"type": "array"}, "evidence": {"type": "array"},
            "coverage": {"type": "object"}, "deliverable": {"type": "object"},
            "status": {"type": "string"}, "confidence_floor": {"type": "number"}}}}
        write(input_root / "case.json", case)
        source = "Specimen A gained 2.0 g after immersion for 1 h."
        write(input_root / "paper.txt", source)
        record = {"subject": "Specimen A", "predicate": "increases", "object": "mass by 2.0 g",
                  "statement": "Specimen A gained 2.0 g after immersion.", "conditions": {"time": "1 h"},
                  "atomicity": {"decision": "split_from_source", "basis": "One measured outcome."},
                  "evidence": [{"excerpt": source, "locator": "line 1", "text_path": "paper.txt",
                                "support": "direct", "source": {"title": "Synthetic study",
                                "authors": ["Author A"], "year": 2026, "path": "paper.txt"}}],
                  "confidence": {"level": "direct", "basis": "Direct measurement statement."}}
        write(input_root / "ledger.json", {"records": [record]})
        missing = root / "missing"
        run(SCRIPT, "finalize", input_root / "case.json", input_root / "absent.json",
            "--input-root", input_root, "--output-root", missing, expected=2)
        assert (missing / "result.json").is_file()
        run(SCRIPT, "finalize", input_root / "case.json", input_root / "ledger.json",
            "--input-root", input_root, "--output-root", output_root)
        result = json.loads((output_root / "result.json").read_text(encoding="utf-8"))
        assert result["status"] == "success" and result["confidence_floor"] == 0
        assert all((output_root / name).is_file() for name in ("nanopublications.trig", "nanopublications.json",
                                                               "nanopublications.jsonld", "qa-report.json"))
        second = root / "second"
        run(SCRIPT, "finalize", input_root / "case.json", input_root / "ledger.json",
            "--input-root", input_root, "--output-root", second)
        assert (output_root / "nanopublications.trig").read_bytes() == (second / "nanopublications.trig").read_bytes()
        forged = json.loads(json.dumps(record))
        forged["evidence"][0]["excerpt"] = "Specimen A lost 9.0 g."
        write(input_root / "forged.json", {"records": [forged]})
        proc = run(SCRIPT, "finalize", input_root / "case.json", input_root / "forged.json",
                   "--input-root", input_root, "--output-root", root / "forged", expected=1)
        assert "excerpt absent" in proc.stdout
        forged.update({"id": "bad-record", "object": "mass by 9.0 g"})
        write(input_root / "mixed.json", {"records": [record, forged]})
        mixed = root / "mixed"
        run(SCRIPT, "finalize", input_root / "case.json", input_root / "mixed.json",
            "--input-root", input_root, "--output-root", mixed, expected=1)
        mixed_result = json.loads((mixed / "result.json").read_text(encoding="utf-8"))
        assert mixed_result["status"] == "partial" and mixed_result["coverage"]["exported"] == 1
        assert "9.0 g" not in (mixed / "nanopublications.trig").read_text(encoding="utf-8")
        write(input_root / "empty.json", {"records": []})
        run(SCRIPT, "finalize", input_root / "case.json", input_root / "empty.json",
            "--input-root", input_root, "--output-root", mixed, expected=1)
        assert "np:hasAssertion" not in (mixed / "nanopublications.trig").read_text(encoding="utf-8")
        binary = input_root / "figure.pdf"
        binary.write_bytes(b"%PDF-1.7\n\xff\xfe")
        visual = json.loads(json.dumps(record))
        visual["evidence"][0].pop("text_path")
        visual["evidence"][0]["source"]["path"] = "figure.pdf"
        write(input_root / "visual.json", {"records": [visual]})
        proc = run(SCRIPT, "finalize", input_root / "case.json", input_root / "visual.json",
                   "--input-root", input_root, "--output-root", root / "visual")
        assert "excerpt not checked by text matching" in proc.stdout and '"status": "partial"' in proc.stdout
        duplicate = {"records": [record, {**record, "id": "duplicate"}]}
        write(input_root / "duplicate.json", duplicate)
        proc = run(SCRIPT, "finalize", input_root / "case.json", input_root / "duplicate.json",
                   "--input-root", input_root, "--output-root", root / "duplicate", expected=1)
        assert "duplicate semantic assertion" in proc.stdout
    print("nanopublication v4 workflow: PASS")


if __name__ == "__main__":
    main()
