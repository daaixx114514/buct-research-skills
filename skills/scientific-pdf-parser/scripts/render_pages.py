#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render PDF pages to PNG and (optionally) OCR them.

For scanned PDFs (no text layer). Renders each page at a configurable DPI and,
if tesseract is importable and the binary is present, runs OCR per page.

Usage:
    python render_pages.py INPUT.pdf --out-dir DIR [--dpi 300] [--lang eng+chi_sim] [--pages 1-3]

Exit codes:
    0 success (rendering; OCR only when available)
    2 usage error
    3 unreadable PDF
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys


def _page_range(spec: str | None, page_count: int) -> list[int]:
    if not spec:
        return list(range(1, page_count + 1))
    pages: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return [p for p in pages if 1 <= p <= page_count]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render/OCR PDF pages")
    ap.add_argument("pdf")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--lang", default="eng")
    ap.add_argument("--pages", default=None, help="e.g. 1-3 or 1,3,5")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.pdf):
        print(f"error: PDF not found: {args.pdf}", file=sys.stderr)
        return 2

    try:
        import fitz
    except Exception:
        fitz = None

    os.makedirs(args.out_dir, exist_ok=True)
    page_count = None
    if fitz is not None:
        doc = fitz.open(args.pdf)
        page_count = doc.page_count
    else:
        # fall back to pdftoppm for rendering; page count unknown, render all
        pass

    pages = _page_range(args.pages, page_count) if page_count else None

    # Try to import pytesseract for OCR (requires the tesseract binary too)
    tesseract = None
    try:
        import pytesseract  # noqa: F401
        tesseract = "pytesseract"
    except Exception:
        try:
            subprocess.run(["tesseract", "--version"], capture_output=True, check=True)
            tesseract = "cli"
        except Exception:
            tesseract = None

    rendered = []
    if fitz is not None:
        doc = fitz.open(args.pdf)
        for p in (pages or range(1, doc.page_count + 1)):
            page = doc.load_page(p - 1)
            pix = page.get_pixmap(dpi=args.dpi)
            png = os.path.join(args.out_dir, f"page-{p:03d}.png")
            pix.save(png)
            rendered.append((p, png))
        doc.close()
    else:
        # pdftoppm renders all pages; use a per-page suffix
        subprocess.run(["pdftoppm", "-r", str(args.dpi), "-png", args.pdf,
                        os.path.join(args.out_dir, "page")], check=True)
        rendered = [(i + 1, os.path.join(args.out_dir, f"page-{i + 1:03d}.png"))
                    for i in range(len([f for f in os.listdir(args.out_dir) if f.endswith(".png")]))]

    ocr_ok = 0
    ocr_fail = 0
    if tesseract:
        for p, png in rendered:
            txt_path = os.path.join(args.out_dir, f"page-{p:03d}.txt")
            try:
                if tesseract == "pytesseract":
                    import pytesseract
                    text = pytesseract.image_to_string(png, lang=args.lang)
                    with open(txt_path, "w", encoding="utf-8") as f:
                        f.write(text)
                else:
                    subprocess.run(["tesseract", png,
                                    os.path.join(args.out_dir, f"page-{p:03d}"),
                                    "-l", args.lang], check=True)
                ocr_ok += 1
            except Exception:
                ocr_fail += 1
        print(f"rendered {len(rendered)} pages; OCR success={ocr_ok} failed={ocr_fail}")
    else:
        print(f"rendered {len(rendered)} pages; OCR unavailable (no tesseract)")

    print("output dir:", args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
