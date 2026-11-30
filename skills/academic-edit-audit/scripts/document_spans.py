"""Project reviewed edits onto the original Markdown or plain-text file."""
from __future__ import annotations

import re
from pathlib import Path


def bind_document(data: dict, root: Path) -> tuple[str | None, list[str]]:
    name = data.get("source_document")
    if not name:
        return None, []
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or path.suffix.lower() not in {".md", ".markdown", ".txt", ".tex"}:
        return None, ["source_document must name a Markdown, plain-text or LaTeX file inside the input directory"]
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            document = stream.read()
    except (OSError, UnicodeError):
        return None, ["source_document could not be read as UTF-8"]

    lines = document.splitlines(keepends=True)
    offsets, offset = [], 0
    for line in lines:
        offsets.append(offset)
        offset += len(line)

    errors, spans = {}, []
    for row in data.get("source", []):
        ident = str(row.get("id", ""))
        line = row.get("line")
        original = row.get("text")
        if type(line) is not int or not 1 <= line <= len(lines) or not isinstance(original, str) or not original:
            errors[ident] = "needs original text and a valid 1-based line"
            continue
        line_text = lines[line - 1].rstrip("\r\n")
        column = row.get("column")
        if column is None:
            marker = line_text.find(original)
            column = marker + 1 if marker >= 0 and line_text.find(original, marker + 1) < 0 else 0
        if type(column) is not int or not 1 <= column <= len(line_text):
            errors[ident] = "source text on that line is absent or ambiguous; supply the exact column"
            continue
        start = offsets[line - 1] + column - 1
        if not document.startswith(original, start):
            errors[ident] = "source text does not match its line and column"
            continue
        row["locator"] = f"{name}:{line}:{column}"
        spans.append((start, start + len(original), ident))

    spans.sort()
    previous_end, previous_id = -1, ""
    for start, end, ident in spans:
        if start < previous_end:
            errors[ident] = errors[previous_id] = "source selections overlap"
        if end > previous_end:
            previous_end, previous_id = end, ident

    target = {str(row["id"]): row for row in data.get("target", [])}
    source_lines = {str(row["id"]): row["line"] for row in data.get("source", []) if "line" in row}
    edits = []
    for start, end, ident in spans:
        revised = target.get(ident)
        if not revised or revised.get("status", "accepted") != "accepted":
            continue
        actual = document[start:end]
        replacement = revised.get("text")
        if replacement == actual:
            continue
        if not isinstance(replacement, str) or not replacement.strip():
            errors[ident] = "replacement is empty"
        elif not revised.get("edit_type") or not revised.get("reason"):
            errors[ident] = "replacement needs an edit type and reason"
        elif "\r" not in actual and "\n" not in actual and any(c in replacement for c in "\r\n"):
            errors[ident] = "single-line source replacement adds a line break"
        elif lines[source_lines[ident] - 1].lstrip().startswith("|") and (
            len(re.findall(r"(?<!\\)\|", actual)) != len(re.findall(r"(?<!\\)\|", replacement))
        ):
            errors[ident] = "replacement changes a Markdown table delimiter"
        if ident not in errors:
            edits.append((start, end, replacement))

    for ident, reason in errors.items():
        if ident in target and target[ident].get("status", "accepted") == "accepted":
            target[ident]["status"] = "rejected"
            target[ident]["reason"] = f"Source anchor rejected: {reason}."
    for start, end, replacement in reversed(edits):
        document = document[:start] + replacement + document[end:]
    return document, [f"{ident}: {reason}" for ident, reason in errors.items()]
