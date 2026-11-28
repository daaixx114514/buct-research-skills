#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Structured scientific-PDF parser for agent use.

One-shot extraction of an academic PDF into a verifiable JSON structure plus a
readable Markdown rendering. Every output block carries a page number, bounding
box and block id so downstream answers can point back to the source.

Primary backend: PyMuPDF (``fitz``). Fallbacks: pdfplumber, then poppler
``pdftotext -layout``.

Usage:
    python parse_pdf.py INPUT.pdf [--out-dir DIR] [--json PATH] [--markdown PATH]
        [--no-ocr] [--min-header-pages N]

Exit codes:
    0 success / partial (see result.status.code)
    2 usage error
    3 PDF unreadable or no usable backend
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata

# --------------------------------------------------------------------------- #
# backend selection
# --------------------------------------------------------------------------- #
_fitz = None
try:
    import fitz as _fitz  # PyMuPDF
except Exception:  # pragma: no cover
    _fitz = None

_pdfplumber = None
if _fitz is None:
    try:
        import pdfplumber as _pdfplumber
    except Exception:  # pragma: no cover
        _pdfplumber = None


def _norm(text: str) -> str:
    """Normalize for comparison only (never for emitted content)."""
    return unicodedata.normalize("NFKC", re.sub(r"\s+", " ", text)).strip().lower()


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
MATH_CHARS = set("∫∑∏∂∇√∞≈≠≤≥±×÷∈∉∪∩⊂⊃∧∨¬→⇒⇔αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩℏ")
SUPERSCRIPT = set("⁰¹²³⁴⁵⁶⁷⁸⁹ⁿⁱ⁺⁻⁼⁽⁾")
SUBSCRIPT = set("₀₁₂₃₄₅₆₇₈₉ₐₑₒₓₔ₊₋₌₍₎")

HEADING_PATTERNS = [
    re.compile(r"^\s*(\d{1,3})(\.\d{1,3}){0,4}[\.\)]?\s+\S"),
    re.compile(r"^\s*(?:\d{1,3}\.)?\s*(Abstract|Introduction|Related Work|Background|Method|Methods|Materials and Methods|Experiment|Experiments|Experimental|Results?|Discussion|Conclusion|Conclusions?|References|Appendix|Appendices|Acknowledgment[s]?|Acknowledgement[s]?|Supplementary|Abbreviations|Author Contributions|Data Availability|Conflict of Interest|Declaration)[\s:.]*$", re.IGNORECASE),
    re.compile(r"^\s*(?:Abstract|摘要|关键词|引言|绪论|方法|结果|讨论|结论|参考文献|致谢|附录)[\s:：]*$"),
    re.compile(r"^\s*(?:I{1,3}|IV|V|VI{0,3}|IX|X{0,2})\.\s+\S"),
    re.compile(r"^\s*[A-Z]\.\s+[A-Z][a-z]"),
]

CAPTION_PATTERNS = [
    re.compile(r"^\s*(?:Fig(?:ure)?\.?|图|表)\s*(\d+[A-Za-z]?)[\.:]?\s*\S", re.IGNORECASE),
    re.compile(r"^\s*(?:Table|Tab\.?|TABLE)\s*(\d+[A-Za-z]?)[\.:]?\s*\S", re.IGNORECASE),
    re.compile(r"^\s*(?:Scheme|Algorithm|Listing|Box|Plate)\s*(\d+[A-Za-z]?)[\.:]?\s*\S", re.IGNORECASE),
]

REF_ITEM_PATTERN = re.compile(r"^\s*\[(\d{1,4}(?:\s*[,，]\s*\d{1,4})*)\]\s*\S", re.IGNORECASE)
AUTHORED_REF_PATTERN = re.compile(r"^\s*\(?([A-Z][A-Za-z\-'’]+(?:,\s*)?){1,}\s*\(?(\d{4}[a-z]?)\)?")


def _is_mathy(text: str) -> bool:
    score = sum(1 for ch in text if ch in MATH_CHARS)
    return score >= 2


def _has_font_flag(flags: int, bit: int) -> bool:
    return bool(flags & bit)


# --------------------------------------------------------------------------- #
# PyMuPDF backend
# --------------------------------------------------------------------------- #
class Block:
    __slots__ = (
        "id", "page", "bbox", "text", "sizes", "flags", "kind",
        "column", "order", "uncertain", "note",
    )

    def __init__(self, bid, page, bbox, text, sizes=None, flags=0,
                 kind="text", column=None, order=0, uncertain=False, note=""):
        self.id = bid
        self.page = page
        self.bbox = [round(v, 2) for v in bbox]
        self.text = text
        self.sizes = list(sizes or [])
        self.flags = int(flags)
        self.kind = kind
        self.column = column
        self.order = order
        self.uncertain = uncertain
        self.note = note

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "page": self.page,
            "bbox": self.bbox,
            "type": self.kind,
            "column": self.column,
            "order": self.order,
            "text": self.text,
            "font": {
                "max_size": round(max(self.sizes), 2) if self.sizes else None,
                "bold": bool(self.flags & 16),
                "italic": bool(self.flags & 2),
            },
            "uncertain": self.uncertain,
        }
        if self.note:
            d["note"] = self.note
        return d

    @property
    def x0(self): return self.bbox[0]

    @property
    def y0(self): return self.bbox[1]

    @property
    def x1(self): return self.bbox[2]

    @property
    def y1(self): return self.bbox[3]

    @property
    def width(self): return self.bbox[2] - self.bbox[0]

    @property
    def height(self): return self.bbox[3] - self.bbox[1]

    @property
    def cx(self): return (self.bbox[0] + self.bbox[2]) / 2.0

    @property
    def cy(self): return (self.bbox[1] + self.bbox[3]) / 2.0


def _fitz_blocks(doc, page_index: int, page) -> tuple[list[Block], list[dict]]:
    """Return (text_blocks, image_infos) for one page."""
    blocks: list[Block] = []
    images: list[dict] = []
    d = page.get_text("dict")
    for bi, b in enumerate(d.get("blocks", [])):
        bbox = b.get("bbox", [0, 0, 0, 0])
        if b.get("type") == 1:  # image
            images.append({
                "page": page_index + 1,
                "bbox": [round(v, 2) for v in bbox],
                "width": b.get("width"),
                "height": b.get("height"),
            })
            continue
        lines = b.get("lines", [])
        if not lines:
            continue
        spans = []
        for ln in lines:
            for sp in ln.get("spans", []):
                t = sp.get("text", "")
                if t and t.strip():
                    spans.append((t, sp.get("size", 0), sp.get("flags", 0)))
        if not spans:
            continue
        text = "".join(t for t, _, _ in spans)
        # preserve line structure with newlines
        line_texts = []
        for ln in lines:
            lt = "".join(sp.get("text", "") for sp in ln.get("spans", []) if sp.get("text", ""))
            if lt:
                line_texts.append(lt)
        full_text = "\n".join(line_texts)
        sizes = [s for _, s, _ in spans if s]
        flags = spans[0][2] if spans else 0
        blk = Block(
            bid=f"p{page_index + 1}-b{bi}",
            page=page_index + 1,
            bbox=bbox,
            text=full_text,
            sizes=sizes,
            flags=flags,
        )
        blocks.append(blk)
    return blocks, images


def _fitz_table_blocks(page, page_index: int) -> list[dict]:
    """Extract tables via PyMuPDF find_tables (v1.23+) with false-positive filter."""
    out = []
    try:
        tabs = page.find_tables()
    except Exception:
        return out
    for ti, t in enumerate(tabs.tables):
        rows = []
        for r in t.extract():
            rows.append([("" if c is None else str(c).strip()) for c in r])
        # reject figure axes / empty grids: require real textual cell content
        all_text = "".join(c for r in rows for c in r)
        filled = sum(1 for r in rows for c in r if c)
        if filled < 2 or len(all_text) < 12:
            continue
        out.append({
            "page": page_index + 1,
            "index": ti,
            "bbox": [round(v, 2) for v in t.bbox],
            "row_count": t.row_count,
            "col_count": t.col_count,
            "rows": rows,
            "uncertain": False,
        })
    return out


def _fitz_parse(path: str, min_header_pages: int) -> dict:
    doc = _fitz.open(path)
    if doc.needs_pass:
        doc.close()
        raise RuntimeError("encrypted PDF: password required")
    page_count = doc.page_count
    meta = {}
    for k in ("title", "author", "subject", "creator", "producer", "format"):
        try:
            meta[k] = doc.metadata.get(k) or None
        except Exception:
            meta[k] = None

    all_blocks: list[Block] = []
    images_by_page: list[dict] = []
    raw_tables: list[dict] = []
    per_page = []  # page index -> list of Block

    for pi in range(page_count):
        page = doc.load_page(pi)
        blocks, imgs = _fitz_blocks(doc, pi, page)
        all_blocks.extend(blocks)
        per_page.append(blocks)
        images_by_page.extend(imgs)
        raw_tables.extend(_fitz_table_blocks(page, pi))

    has_text_layer = sum(len(b.text.strip()) for b in all_blocks) > 0
    if not has_text_layer:
        doc.close()
        return _ocr_result(path, page_count, meta)

    # ---- header / footer detection (cross-page repetition) ---------------- #
    page_h = doc[0].rect.height if page_count else 0
    rep_top_cut = 0.08 * page_h   # tight band: repeated running headers live here
    rep_bot_cut = 0.92 * page_h
    pos_top_cut = 0.05 * page_h   # positional-only candidates (very top/bottom)
    pos_bot_cut = 0.92 * page_h
    PAGE_NO_RE = re.compile(r"^[ivxlcdmIVXLCDM]+$|^[\d\s\-–—·•]{1,8}$")

    from collections import Counter
    top_counter: Counter = Counter()
    bot_counter: Counter = Counter()
    for b in all_blocks:
        t = _norm(b.text)
        if not t:
            continue
        if b.y1 <= rep_top_cut and len(b.text.strip()) <= 200:
            top_counter[t] += 1
        elif b.y0 >= rep_bot_cut and len(b.text.strip()) <= 200:
            bot_counter[t] += 1

    threshold = max(2, min_header_pages)
    header_norms = {t for t, c in top_counter.items() if c >= threshold}
    footer_norms = {t for t, c in bot_counter.items() if c >= threshold}

    # ---- title / author detection on the first page ----------------------- #
    if page_count >= 1:
        p1 = per_page[0]
        top_blocks = [b for b in p1 if b.text.strip() and b.y1 <= 0.40 * page_h]
        if top_blocks:
            title_block = max(top_blocks, key=lambda b: max(b.sizes or [0]))
            title_block.kind = "title"
            # author line(s): short text blocks shortly below the title
            for b in sorted(p1, key=lambda x: x.y0):
                if b is title_block:
                    continue
                if title_block.y1 - 4 <= b.y0 <= title_block.y1 + 90 and 0 < len(b.text.strip()) < 200:
                    if b.kind == "text":
                        b.kind = "author"

    # ---- classify per page ------------------------------------------------- #
    pages_out = []
    sections: list[dict] = []
    figures: list[dict] = []
    for pi in range(page_count):
        blocks = per_page[pi]
        page = doc.load_page(pi)
        pw, ph = page.rect.width, page.rect.height

        # mark header/footer (confirmed by repetition, or positional)
        for b in blocks:
            t = _norm(b.text)
            if t in header_norms and b.y1 <= rep_top_cut:
                b.kind = "header"; b.column = "header"
            elif t in footer_norms and b.y0 >= rep_bot_cut:
                b.kind = "footer"; b.column = "footer"
            # positional very-top header: short, small-font (protects the title)
            elif b.y1 <= pos_top_cut and len(b.text.strip()) <= 80 and (max(b.sizes or [0]) or 0) < 12.0:
                b.kind = "header"; b.column = "header"; b.uncertain = True
                b.note = "positional header (not repeated)"
            elif b.y0 >= pos_bot_cut and (len(b.text.strip()) <= 80 or PAGE_NO_RE.match(b.text.strip())):
                b.kind = "footer"; b.column = "footer"; b.uncertain = True
                b.note = "positional footer (not repeated)"

        body = [b for b in blocks if b.kind not in ("header", "footer")]

        # ---- column detection ------------------------------------------- #
        if not body:
            layout = "empty"
            split = None
        else:
            xs0 = min(b.x0 for b in body)
            xs1 = max(b.x1 for b in body)
            content_w = xs1 - xs0
            span = [b for b in body if b.width >= 0.52 * content_w]
            col_blocks = [b for b in body if b not in span]
            split = None
            layout = "single_column"
            if len(col_blocks) >= 2:
                centers = sorted(b.cx for b in col_blocks)
                # find largest gap between adjacent centers in the middle 80%
                gaps = []
                for i in range(len(centers) - 1):
                    a, c = centers[i], centers[i + 1]
                    gap = c - a
                    if gap > 40 and xs0 + 0.15 * content_w < (a + c) / 2 < xs0 + 0.85 * content_w:
                        gaps.append((gap, a, c))
                if gaps:
                    gap, a, c = max(gaps, key=lambda g: g[0])
                    cand_split = (a + c) / 2.0
                    lb = [b for b in col_blocks if b.cx < cand_split]
                    rb = [b for b in col_blocks if b.cx >= cand_split]
                    # confirm columns: the two groups overlap vertically (side by side)
                    if lb and rb:
                        ly0, ly1 = min(b.y0 for b in lb), max(b.y1 for b in lb)
                        ry0, ry1 = min(b.y0 for b in rb), max(b.y1 for b in rb)
                        overlap = min(ly1, ry1) - max(ly0, ry0)
                        span_total = (ly1 - ly0) + (ry1 - ry0)
                        if overlap > 0.25 * span_total:
                            split = cand_split
                            layout = "two_column"
                            for b in col_blocks:
                                b.column = "left" if b.cx < split else "right"
                            for b in span:
                                b.column = "span"
            if layout == "single_column":
                for b in col_blocks:
                    b.column = None
                for b in span:
                    b.column = "span"

        # ---- reading order ---------------------------------------------- #
        ordered: list[Block] = []
        if layout == "two_column" and split is not None:
            left = sorted([b for b in col_blocks if b.column == "left"], key=lambda x: x.y0)
            right = sorted([b for b in col_blocks if b.column == "right"], key=lambda x: x.y0)
            spans = sorted(span, key=lambda x: x.y0)
            li = ri = 0
            for s in spans:
                while li < len(left) and left[li].y1 <= s.y0:
                    ordered.append(left[li]); li += 1
                while ri < len(right) and right[ri].y1 <= s.y0:
                    ordered.append(right[ri]); ri += 1
                ordered.append(s)
            while li < len(left):
                ordered.append(left[li]); li += 1
            while ri < len(right):
                ordered.append(right[ri]); ri += 1
        else:
            ordered = sorted(body, key=lambda b: (b.y0, b.x0))

        # assign order and detect structural kinds
        for i, b in enumerate(ordered):
            b.order = i
            t = b.text.strip()
            if not t or b.kind in ("title", "author", "header", "footer"):
                continue
            size = max(b.sizes) if b.sizes else 0
            # heading detection
            if _looks_heading(t, size, body):
                b.kind = "heading"
            elif any(p.match(t) for p in CAPTION_PATTERNS):
                b.kind = "caption"
            elif REF_ITEM_PATTERN.match(t):
                b.kind = "reference_item"
            elif _is_mathy(t) and len(t) < 400 and _looks_formula(t):
                b.kind = "formula"

        pages_out.append({
            "page": pi + 1,
            "width": round(pw, 2),
            "height": round(ph, 2),
            "layout": layout,
            "column_split": round(split, 2) if split is not None else None,
            "reading_order": [b.id for b in ordered],
            "blocks": [b.to_dict() for b in blocks],
        })

    # ---- global structure -------------------------------------------------- #
    body_size = _median([max(b.sizes) for b in all_blocks if max(b.sizes or [0]) > 0]) or 10.0
    for b in all_blocks:
        if b.kind == "text" and b.sizes and max(b.sizes) >= body_size * 1.3 and b.text.strip() and len(b.text) < 200:
            # promote visually-prominent short lines to heading
            if _looks_heading(b.text.strip(), max(b.sizes), []):
                b.kind = "heading"

    for b in all_blocks:
        if b.kind == "heading":
            sections.append({
                "page": b.page,
                "title": b.text.strip().split("\n")[0][:200],
                "block_id": b.id,
                "level": _heading_level(b.text.strip()),
            })

    # ---- figures: raster images + caption-anchored vector figures ---------- #
    figures = []
    for im in images_by_page:
        cap = None
        for b in all_blocks:
            if b.page == im["page"] and b.kind in ("caption", "text") and im["bbox"][3] - 4 <= b.y0 <= im["bbox"][3] + 90:
                cap = b.text.strip()
                break
        figures.append({"page": im["page"], "bbox": im["bbox"], "caption": cap, "source": "image"})

    caption_fig_ids = set()
    for b in all_blocks:
        t = b.text.strip()
        if re.match(r"^\s*(?:Fig(?:ure)?\.?|图)\s*\d", t, re.IGNORECASE):
            bbox = _estimate_figure_bbox(b, all_blocks)
            figures.append({
                "page": b.page, "bbox": bbox, "caption": t,
                "caption_block_id": b.id, "source": "caption",
            })
            caption_fig_ids.add(b.id)

    # ---- references: split concatenated [n] entries ----------------------- #
    references = _extract_references(all_blocks, pages_out)

    doc.close()
    return {
        "has_text_layer": True,
        "page_count": page_count,
        "metadata": meta,
        "pages": pages_out,
        "blocks": [b.to_dict() for b in all_blocks],
        "reading_order_full": [bid for p in pages_out for bid in p["reading_order"]],
        "sections": sections,
        "figures": figures,
        "tables": raw_tables,
        "references": references,
    }


def _median(vals):
    vals = sorted(vals)
    if not vals:
        return None
    n = len(vals)
    return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0


def _looks_heading(text: str, size: float, body: list[Block]) -> bool:
    t = text.strip()
    if not t or len(t) > 200:
        return False
    if any(p.match(t) for p in HEADING_PATTERNS):
        return True
    if body:
        avg = _median([max(b.sizes or [0]) for b in body if max(b.sizes or [0]) > 0]) or 0
        if avg and size >= avg * 1.25 and len(t) < 120:
            return True
    return False


def _heading_level(text: str) -> int:
    t = text.strip()
    m = re.match(r"^(\d{1,3}(?:\.\d{1,3}){0,4})", t)
    if m:
        return m.group(1).count(".") + 1
    if re.match(r"^(?:I{1,3}|IV|V|IX|X)\.", t):
        return 1
    return 1


def _looks_formula(text: str) -> bool:
    t = text.strip()
    # standalone-ish: no sentence punctuation, mathy
    if any(s in t for s in (".", ";", ":", "?")) and len(t.split()) > 4:
        return False
    return True


REF_ENTRY_SPLIT = re.compile(r"(?=\[\d{1,3}(?:\s*[,，]\s*\d{1,3})*\])")


def _split_ref_entries(text: str, page: int, block_id: str) -> list[dict]:
    """Split a possibly concatenated reference block into individual items."""
    out = []
    for part in REF_ENTRY_SPLIT.split(text):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^\[(\d{1,3}(?:\s*[,，]\s*\d{1,3})*)\]", part)
        idx = m.group(1) if m else None
        out.append({"index": idx, "page": page, "block_id": block_id, "text": part})
    return out


def _extract_references(all_blocks: list[Block], pages_out: list[dict]) -> list[dict]:
    """Collect references after a References heading and split each item."""
    ref_heading_ids = {
        b.id for b in all_blocks
        if b.kind == "heading"
        and re.search(r"\breferences\b|参考文献|bibliography|literature\s+cited", b.text, re.IGNORECASE)
    }
    refs: list[dict] = []
    if not ref_heading_ids:
        # fallback: blocks already tagged reference_item
        for b in all_blocks:
            if b.kind == "reference_item":
                refs.extend(_split_ref_entries(b.text, b.page, b.id))
        return refs

    # flat reading order across pages
    ordered_blocks: list[Block] = []
    for p in pages_out:
        for bid in p["reading_order"]:
            b = next((bb for bb in all_blocks if bb.id == bid), None)
            if b is not None:
                ordered_blocks.append(b)

    after = False
    for b in ordered_blocks:
        if b.id in ref_heading_ids:
            after = True
            continue
        if not after:
            continue
        if b.kind == "heading":
            # next top-level section (appendix, supplementary...) ends the list
            break
        if b.text.strip():
            for it in _split_ref_entries(b.text, b.page, b.id):
                if re.match(r"^\[\d", it["text"]):
                    refs.append(it)
    return refs


def _estimate_figure_bbox(cap: Block, all_blocks: list[Block]) -> list[float]:
    """Estimate the vector-figure region above a 'Figure N' caption."""
    above = [
        b for b in all_blocks
        if b.page == cap.page and b.y1 <= cap.y0 + 2
        and b.kind not in ("header", "footer")
        and b.x1 >= cap.x0 - 40 and b.x0 <= cap.x1 + 40
    ]
    if above:
        top = max(b.y1 for b in above) + 3
    else:
        top = max(0.0, cap.y0 - 150.0)
    return [round(cap.x0 - 6, 2), round(top, 2), round(cap.x1 + 6, 2), round(cap.y0 - 3, 2)]


def _ocr_result(path: str, page_count: int, meta: dict) -> dict:
    """No text layer: report honestly; render pages for optional OCR."""
    return {
        "has_text_layer": False,
        "page_count": page_count,
        "metadata": meta,
        "status_hint": "scanned_pdf_no_text_layer",
        "note": "No extractable text layer. Run OCR (tesseract/paddleocr) on rendered pages; page images can be produced with pdftoppm or fitz.get_pixmap().",
        "pages": [],
        "blocks": [],
        "sections": [],
        "figures": [],
        "tables": [],
        "references": [],
    }


# --------------------------------------------------------------------------- #
# render Markdown from parse result
# --------------------------------------------------------------------------- #
def render_markdown(result: dict) -> str:
    lines: list[str] = []
    meta = result.get("metadata") or {}
    # prefer the detected title block over (often missing) PDF metadata
    title = meta.get("title")
    for p in result.get("pages", []):
        for b in p["blocks"]:
            if b.get("type") == "title" and b["text"].strip():
                title = b["text"].strip().split("\n")[0]
                break
        if title:
            break
    lines.append(f"# {title or '(untitled)'}\n")
    for p in result.get("pages", []):
        lines.append(f"\n<!-- ===== page {p['page']} (layout: {p.get('layout')}) ===== -->")
        for bid in p.get("reading_order", []):
            b = next((x for x in p["blocks"] if x["id"] == bid), None)
            if not b or not b["text"].strip():
                continue
            t = b["text"].strip()
            tag = b.get("type", "text")
            marker = f" `[p{p['page']}·{b['id']}]`"
            if tag == "title":
                continue  # already rendered as the document heading
            elif tag == "heading":
                level = _heading_level(t)
                lines.append(f"\n{'#' * min(level + 1, 6)} {t}{marker}\n")
            elif tag == "author":
                lines.append(f"*{t}*{marker}\n")
            elif tag == "caption":
                lines.append(f"\n**{t}**{marker}\n")
            elif tag in ("table", "formula"):
                lines.append(f"\n```\n{t}\n```{marker}\n")
            elif tag in ("header", "footer"):
                continue
            else:
                lines.append(f"{t}{marker}\n")
    for fi, fig in enumerate(result.get("figures", [])):
        if fig.get("caption"):
            lines.append(f"\n> {fig['caption']} `[p{fig['page']}]`\n")
    for ri, ref in enumerate(result.get("references", []), 1):
        lines.append(f"[{ri}] {ref['text']} `[p{ref['page']}·{ref['block_id']}]`")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Structured scientific PDF parser")
    ap.add_argument("pdf", help="input PDF path")
    ap.add_argument("--out-dir", default=".", help="output directory (default: .)")
    ap.add_argument("--json", default=None, help="JSON output path (default: OUT_DIR/result.json)")
    ap.add_argument("--markdown", default=None, help="Markdown output path (default: OUT_DIR/document.md)")
    ap.add_argument("--min-header-pages", type=int, default=2, help="pages needed to confirm repeated header/footer (default 2)")
    ap.add_argument("--no-ocr", action="store_true", help="do not attempt OCR for scanned pages")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.pdf):
        print(f"error: PDF not found: {args.pdf}", file=sys.stderr)
        return 2

    try:
        if _fitz is not None:
            result = _fitz_parse(args.pdf, args.min_header_pages)
        elif _pdfplumber is not None:
            result = _pdfplumber_fallback(args.pdf)
        else:
            result = _pdftotext_fallback(args.pdf)
    except RuntimeError as e:
        result = {
            "has_text_layer": None,
            "page_count": None,
            "metadata": {},
            "status_hint": "unreadable",
            "note": str(e),
            "pages": [], "blocks": [], "sections": [], "figures": [], "tables": [], "references": [],
        }

    status = {"code": "success", "message": "", "warnings": []}
    if not result.get("has_text_layer"):
        status["code"] = "partial"
        status["message"] = "no text layer (scanned PDF); OCR required"
    if result.get("status_hint") == "unreadable":
        status["code"] = "failure"
        status["message"] = result.get("note", "unreadable")
    result["status"] = status
    result["schema_version"] = "1.0"
    result["change_log"] = [
        {"step": "parse", "backend": "pymupdf" if _fitz else ("pdfplumber" if _pdfplumber else "pdftotext")}
    ]

    os.makedirs(args.out_dir, exist_ok=True)
    json_path = args.json or os.path.join(args.out_dir, "result.json")
    md_path = args.markdown or os.path.join(args.out_dir, "document.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_markdown(result))
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    print(f"pages={result.get('page_count')} text_layer={result.get('has_text_layer')} status={status['code']}")
    return 0 if status["code"] in ("success", "partial") else 3


def _pdfplumber_fallback(path: str) -> dict:
    with _pdfplumber.open(path) as pdf:
        pages = []
        for i, p in enumerate(pdf.pages):
            words = p.extract_words(use_text_flow=False, keep_blank_chars=False)
            text = p.extract_text() or ""
            blocks = []
            for bi, line in enumerate(text.split("\n")):
                if line.strip():
                    blocks.append({
                        "id": f"p{i+1}-b{bi}", "page": i + 1,
                        "bbox": [0, 0, p.width, p.height],
                        "type": "text", "column": None, "order": bi,
                        "text": line, "font": {"max_size": None, "bold": False, "italic": False},
                        "uncertain": True, "note": "pdfplumber fallback: coarse line-based extraction",
                    })
            pages.append({"page": i + 1, "width": p.width, "height": p.height,
                          "layout": "unknown", "column_split": None,
                          "reading_order": [b["id"] for b in blocks], "blocks": blocks})
    return {"has_text_layer": True, "page_count": len(pages), "metadata": {},
            "pages": pages, "blocks": [b for p in pages for b in p["blocks"]],
            "reading_order_full": [b["id"] for p in pages for b in p["blocks"]],
            "sections": [], "figures": [], "tables": [], "references": [],
            "status_hint": "pdfplumber_fallback"}


def _pdftotext_fallback(path: str) -> dict:
    try:
        out = subprocess.run(["pdftotext", "-layout", path, "-"],
                             capture_output=True, text=True, check=True).stdout
    except Exception as e:
        raise RuntimeError(f"no usable backend: {e}")
    pages = []
    for pi, pg in enumerate(re.split(r"\f", out)):
        lines = [ln for ln in pg.split("\n") if ln.strip()]
        blocks = [{"id": f"p{pi+1}-b{i}", "page": pi + 1, "bbox": [0, 0, 0, 0],
                   "type": "text", "column": None, "order": i, "text": ln,
                   "font": {"max_size": None, "bold": False, "italic": False},
                   "uncertain": True, "note": "pdftotext -layout fallback"} for i, ln in enumerate(lines)]
        pages.append({"page": pi + 1, "width": 0, "height": 0, "layout": "unknown",
                      "column_split": None, "reading_order": [b["id"] for b in blocks], "blocks": blocks})
    return {"has_text_layer": True, "page_count": len(pages), "metadata": {},
            "pages": pages, "blocks": [b for p in pages for b in p["blocks"]],
            "reading_order_full": [b["id"] for p in pages for b in p["blocks"]],
            "sections": [], "figures": [], "tables": [], "references": [],
            "status_hint": "pdftotext_fallback"}


if __name__ == "__main__":
    raise SystemExit(main())
