"""Page-bound excerpts and visual crops from an actual PDF. Pages start at one."""

import argparse
import hashlib
import re
from pathlib import Path

import fitz
from contract import load, save


def page_set(value, total):
    if value is None:
        return set(range(1, total + 1))
    if value == "none":
        return set()
    selected = set()
    for item in value.split(","):
        a, sep, b = item.strip().partition("-")
        lo, hi = int(a), int(b if sep else a)
        if not 1 <= lo <= hi <= total:
            raise ValueError(f"expected PDF pages 1..{total}, got {item}")
        selected.update(range(lo, hi + 1))
    return selected


def extract(pdf, out, crops, previews=None):
    names = [item["name"].casefold() for item in crops]
    if len(set(names)) != len(names) or any(
        re.fullmatch(r"page-\d+\.png", name) for name in names
    ):
        raise ValueError("crop names must be unique and separate from page previews")
    out.mkdir(parents=True, exist_ok=True)
    pages = []
    refs = []
    with fitz.open(pdf) as doc:
        selected = page_set(previews, len(doc))
        for i, page in enumerate(doc, 1):
            blocks = [
                dict(bbox=list(b[:4]), text=b[4], block=b[5])
                for b in page.get_text("blocks", sort=True)
                if b[6] == 0
            ]
            risk = [
                b
                for b in blocks
                if re.search(r"[\x00-\x08\x0b\x0e-\x1f\ufffd]", b["text"])
            ]
            for b in risk:
                b["inspect_numeric_glyphs"] = True
            if risk and i in selected:
                print(
                    "Inspect source glyphs in rendered page",
                    i,
                    "blocks",
                    [b["block"] for b in risk][:12],
                )
            pages.append(
                dict(
                    page=i,
                    rect=list(page.rect),
                    blocks=blocks,
                    needs_visual_read=bool(risk)
                    or sum(len(b["text"]) for b in blocks) < 75,
                )
            )
            if i in selected:
                page.get_pixmap(matrix=fitz.Matrix(0.9, 0.9)).save(
                    str(out / f"page-{i:03}.png")
                )
        for x in crops:
            if not 1 <= x["page"] <= len(doc):
                raise ValueError("page index")
            p = doc[x["page"] - 1]
            r = fitz.Rect(x["bbox"])
            if r.is_empty or not p.rect.contains(r):
                raise ValueError("outside page")
            name = x["name"]
            if Path(name).name != name or not name.endswith(".png"):
                raise ValueError("name")
            p.get_pixmap(clip=r, matrix=fitz.Matrix(3, 3), alpha=False).save(
                str(out / name)
            )
            refs.append(
                dict(
                    **x,
                    crop_sha256=hashlib.sha256((out / name).read_bytes()).hexdigest(),
                )
            )
    save(
        out / "source-index.json",
        dict(
            previews=sorted(selected),
            source=pdf.name,
            sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),
            pages=pages,
            crops=refs,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("crops", nargs="?", type=Path)
    p.add_argument(
        "--pages",
        help="raster previews only, e.g. 1,3-5 or none. Index always includes every page.",
    )
    args = p.parse_args()
    extract(args.pdf, args.out, load(args.crops) if args.crops else [], args.pages)
