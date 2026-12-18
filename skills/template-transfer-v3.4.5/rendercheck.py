"""Use the actual PDF in slide coordinates. Do not infer visual quality from a hash."""

from pathlib import Path
import re, unicodedata, fitz
from facts import need
from PIL import Image, ImageChops, ImageStat
from io import BytesIO


def norm(s):
    return re.sub(
        r"[\s\u00ad]+", "", unicodedata.normalize("NFKC", s).replace("−", "-")
    )


def bounds(box):
    x, y, w, h = box
    return fitz.Rect(x * 72, y * 72, (x + w) * 72, (y + h) * 72)


def in_area(rect, area, tol=3):
    return (area + (-tol, -tol, tol, tol)).contains(rect)


def picture_check(page, obj, s):
    r = bounds(obj["box"])
    sh = next(x for x in s.shapes if x.shape_id == obj["id"])
    rid = sh._element.xpath(".//a:blip/@r:embed")[0]

    def sample(bs):
        with Image.open(BytesIO(bs)) as im:
            return im.convert("RGB").resize((64, 64), Image.Resampling.LANCZOS)

    src = sample(s.part.related_part(rid).blob)
    obs = []
    for im in page.get_image_info(xrefs=True):
        z = fitz.Rect(im["bbox"])
        if (z & r).get_area() < 0.95 * max(z.get_area(), r.get_area()) or not im[
            "xref"
        ]:
            continue
        blob = page.parent.extract_image(im["xref"])
        if blob:
            try:
                obs.append(
                    round(
                        max(
                            ImageStat.Stat(
                                ImageChops.difference(src, sample(blob["image"]))
                            ).mean
                        ),
                        2,
                    )
                )
            except (OSError, ValueError):
                pass
    obj["thumbnail_max_mean_error"] = min(obs) if obs else None
    return bool(obs) and min(obs) < 14


def check_page(page, slide, row, issues, policy):
    """Flag misplaced paragraphs, tiny text, source-image drift and orphan punctuation."""
    spans = [
        v
        for b in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
        for l in b.get("lines", [])
        for v in l["spans"]
        if v["text"].strip()
    ]
    row["page_size_pt"] = [page.rect.width, page.rect.height]
    row["font_sizes_pt"] = sorted(set(round(v["size"], 1) for v in spans))
    row["review"] = []
    for obj in row["objects"]:
        k = obj["role"]
        ident = str(obj["id"])
        rc = bounds(obj["box"])
        if k == "picture":
            if not picture_check(page, obj, slide):
                issues.append("check exported picture and boundaries " + ident)
            continue
        found = [v for v in spans if fitz.Point(v["origin"]) in rc + (-3, -2, 3, 3)]
        region = norm("".join(v["text"] for v in found))
        if k in ("title", "text"):
            for line in obj["text"].splitlines():
                if norm(line) and norm(line) not in region:
                    issues.append(
                        "text absent in assigned area " + ident + ": " + line[:55]
                    )
            if any(
                not in_area(fitz.Rect(v["bbox"]), rc, 6)
                for v in found
                if norm(v["text"]) in norm(obj["text"])
            ):
                row["review"].append("inspect ink near edge " + ident)
            if any(
                re.fullmatch(r"[。；，、！？：.,!?;:]+", v["text"].strip())
                and v["origin"][0] < rc.x0 + 42
                for v in found
            ):
                row["review"].append("punctuation at line start " + ident)
        elif k == "table":
            if any(
                norm(c) and norm(c) not in region for line in obj["cells"] for c in line
            ):
                issues.append("check table cells in assigned area " + ident)
        sizes = sorted(set(round(v["size"], 1) for v in found))
        obj["rendered_sizes_pt"] = sizes
        obj["rendered_fonts"] = sorted(set(v["font"] for v in found))
        threshold = policy.get("min_" + k + "_pt", policy.get("min_pt", 0))
        if obj.get("is_footer"):
            threshold = policy.get("min_footer_pt", 0)
        if threshold and (not sizes or min(sizes) < threshold - 0.35):
            issues.append(f"font floor {threshold} pt, shape {ident} sizes {sizes}")
        if k in ("title", "text") and policy.get("fonts"):

            def fontkey(f):
                return re.sub("[^a-z0-9一-龥]", "", f.casefold())

            for font in obj["rendered_fonts"]:
                if not any(fontkey(x) in fontkey(font) for x in policy["fonts"]):
                    row["review"].append("check font fallback " + font)
    if policy.get("forbid"):
        txt = norm(page.get_text())
        for token in policy["forbid"]:
            if norm(token) and norm(token) in txt:
                issues.append("template text remains: " + token[:40])
    for t in policy.get("require_visible", []):
        if norm(t) not in norm(page.get_text()):
            issues.append("required evidence absent from PDF: " + t[:50])
