"""Locate actual figure captions in the supplied PDF rather than prose mentions."""

import re, unicodedata
from pathlib import Path
from functools import lru_cache
import fitz
from facts import digest, need
from rendercheck import norm

CAP = r"(?:Fig(?:ure)?\.?|图)\s*(\d+[a-z]?)"
NUMBER = re.compile(CAP, re.I)
CAPTION = re.compile("^" + CAP + r"(?:[\.．:：、\s]|$)", re.I)


@lru_cache(maxsize=8)
def catalog(p, sha):
    rows = []
    with fitz.open(p) as d:
        for n, page in enumerate(d, 1):
            images = page.get_image_info(xrefs=True)
            for block in page.get_text("blocks"):
                if block[6] != 0:
                    continue
                text = unicodedata.normalize("NFKC", block[4]).strip()
                m = CAPTION.match(text)
                if not m:
                    continue
                keys = []
                for j, img in enumerate(images):
                    b = img["bbox"]
                    gap = block[1] - b[3]
                    overlap = min(block[2], b[2]) - max(block[0], b[0])
                    if (
                        -3 <= gap <= 48
                        and overlap > min(block[2] - block[0], b[2] - b[0]) * 0.36
                    ):
                        keys.append(j)
                rows.append(
                    dict(figure=m[1], page=n, caption=text[:230], image_candidates=keys)
                )
    return rows


def figure_map(src):
    return {
        f.relative_to(src).as_posix(): catalog(f, digest(f))
        for f in src.rglob("*")
        if f.suffix.lower() == ".pdf"
    }


def audit_refs(src, cfg, rows):
    files = figure_map(src)
    for pg, row in zip(cfg["pages"], rows):
        row["figure_checks"] = []
        row["reference_warnings"] = row.get("reference_warnings", [])
        pdfs = set(z["file"] for z in row["named_files"] if z["file"] in files)
        pdfs.update(q["file"] for q in row["refs"] if q["file"] in files)
        for obj in row["objects"]:
            if obj["role"] != "picture":
                continue
            q = obj["image"]
            if "page" not in q:
                continue
            key = (src / q["file"]).resolve().relative_to(src.resolve()).as_posix()
            pdfs.add(key)
            near = [
                x
                for x in files.get(key, [])
                if x["page"] == q["page"]
                and "image" in q
                and q["image"] in x["image_candidates"]
            ]
            obj["caption_candidates"] = near
            panel = (q.get("reading") or {}).get("panel", q.get("figure", ""))
            tag = NUMBER.search(panel)
            if tag and len(near) == 1:
                need(
                    tag[1].lower().rstrip("abcdefghijklmnopqrstuvwxyz")
                    == near[0]["figure"].lower().rstrip("abcdefghijklmnopqrstuvwxyz"),
                    f"page {row['page']}: claimed {panel} inconsistent with nearby caption {near[0]['figure']}; check image number and source page",
                )
        if len(pdfs) != 1:
            continue
        name = next(iter(pdfs))
        if not files[name]:
            continue
        text = " ".join(
            [str(pg["source"]), str(pg["notes"]), str(row["claim"])]
            + [o.get("text", "") for o in row["objects"]]
        )
        seen = set()
        for match in NUMBER.finditer(text):
            k = match[1].rstrip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
            if k in seen:
                continue
            seen.add(k)
            pages = sorted(
                set(
                    e["page"]
                    for e in files[name]
                    if e["figure"].lower().rstrip("abcdefghijklmnopqrstuvwxyz") == k
                )
            )
            row["figure_checks"].append(dict(file=name, number=k, caption_pages=pages))
            if not pages:
                row["reference_warnings"].append(
                    "no caption found for Fig. "
                    + k
                    + "; distinguish textual citation from supplied panel"
                )
            else:
                for m in re.finditer(
                    r"第\s*(\d+)\s*页\s*(?:的|中)?\s*(?:图|Fig(?:ure)?\.?)\s*"
                    + k
                    + r"(?!\d)",
                    str(pg["source"]),
                    re.I,
                ):
                    if int(m[1]) not in pages:
                        row["reference_warnings"].append(
                            "Fig. "
                            + k
                            + " caption on PDF "
                            + str(pages)
                            + "; confirm locator or separate prose page"
                        )
