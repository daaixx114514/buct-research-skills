#!/usr/bin/env python3
"""Typeset verified replacement strings without regenerating a scientific figure.

The plan is an intermediate working record, NOT the platform result contract.
Use an image-model cleanup layer on difficult backgrounds. Only pixels within
explicit erase windows are copied; never paste a generative whole-frame redraw.
"""
import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata as ud
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont


def require(ok, message):
    if not ok:
        raise ValueError(message)


def positive(value, name):
    require(type(value) is int and 1 <= value <= 2048, f"{name} must be 1..2048 px")
    return value


def rect(b, wh):
    require(isinstance(b, list) and len(b) == 4 and all(type(t) is int for t in b),
            f"expected [x0,y0,x1,y1] integer pixels: {b!r}")
    x, y, X, Y = b
    require(0 <= x < X <= wh[0] and 0 <= y < Y <= wh[1], f"invalid or clipped box: {b}")
    return tuple(b)


def intersects(a, b, gap=0):
    return a[0] < b[2]+gap and a[2]+gap > b[0] and a[1] < b[3]+gap and a[3]+gap > b[1]


def rgb(s):
    if isinstance(s, list) and len(s) == 3 and all(type(c) is int and 0 <= c <= 255 for c in s):
        return tuple(s)
    require(isinstance(s, str), f"invalid color {s!r}")
    color = ImageColor.getrgb(s)
    require(len(color) == 3, "use a solid RGB label color")
    return color


def luminance(c):
    s = [x/255 for x in c[:3]]
    return sum(k*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4)
               for v, k in zip(s, (.2126, .7152, .0722)))


def background(im, label, erase):
    """Only infer a solid color on a uniform outer ring. Avoid averaging old ink."""
    if "background" in label:
        return (*rgb(label["background"]), 255)
    x, y, X, Y = erase
    p = im.load()
    ring = [p[u, v] for u in range(x, X) for v in (y, Y-1)]
    ring += [p[u, v] for v in range(y, Y) for u in (x, X-1)]
    c = Counter(ring).most_common(1)[0][0]
    similar = sum(max(abs(a-b) for a, b in zip(t, c)) <= 10 for t in ring)
    require(similar >= .86*len(ring), "non-uniform border: refine erase window or provide clean layer")
    return c


def image_file(path):
    with Image.open(path) as im:
        require(im.getexif().get(274, 1) == 1, "orient the source and coordinates consistently before use")
        require(getattr(im, "n_frames", 1) == 1, "expected one frame")
        return im.convert("RGBA"), {key:im.info[key] for key in ("dpi","icc_profile") if im.info.get(key)}


def font_path(root, name):
    """Resolve a plan-relative font path or let Pillow search an installed face by name."""
    p = root / name
    return str(p) if p.exists() else str(name)


@lru_cache(maxsize=128)
def face(path, index, size):
    return ImageFont.truetype(path, size=size, index=index)


@lru_cache(maxsize=128)
def coverage(path, index):
    try:
        from fontTools.ttLib import TTFont
        with TTFont(path, fontNumber=index, lazy=True) as ft:
            return set(ft.getBestCmap() or {})
    except (ImportError, OSError):
        return None


@lru_cache(maxsize=32768)
def covers(path, index, ch):
    codes = coverage(path, index)
    if codes is not None:
        return ord(ch) in codes
    f = face(path, index, 36)
    if ch in (" ", "\u00a0", "\u2009", "\u202f"):
        return f.getlength(ch) > 0
    g, miss = f.getmask(ch), f.getmask("\U0010ffff")
    return bool(g.getbbox()) and (g.size != miss.size or bytes(g) != bytes(miss))


def fonts(root, spec, text):
    opts = []
    if spec.get("font"):
        choices = [(spec["font"], spec.get("font_index", 0))]
    else:
        choices = [("DejaVuSans.ttf", 0), ("NotoSansCJK-Regular.ttc", 2),
                   ("NotoSansCJKsc-Regular.otf", 0), ("NotoSansSC-Regular.ttf", 0),
                   ("wqy-zenhei.ttc", 0), ("Arial.ttf", 0)]
    choices += [(p, 0) for p in spec.get("fallbacks", [])]
    for name, index in choices:
        try:
            f = face(font_path(root, name), index, 36)
            key = (str(f.path), index)
            if key not in opts:
                opts.append(key)
        except OSError:
            if spec.get("font"):
                raise ValueError(f"font unavailable: {name}, index {index}")
    require(opts, "no suitable font installed: specify a real font path")
    selected = {}
    for c in sorted(set(text) - {"\n"}):
        require(ud.category(c) not in ("Cc", "Cf", "Cs"), f"control character U+{ord(c):04X}")
        selected[c] = next((f for f in opts if covers(*f, c)), None)
        require(selected[c], f"missing glyph U+{ord(c):04X} {c!r}; supply matching font/fallback")
    return selected


def runs(t, choices, size):
    """Keep adjacent text in the same font in one shaping run, sharing a baseline."""
    pos = 0
    while pos < len(t):
        key = choices[t[pos]]
        end = pos + 1
        while end < len(t) and choices[t[end]] == key:
            end += 1
        yield face(*key, size), t[pos:end]
        pos = end


def cjk(c):
    return ud.east_asian_width(c) in ("W", "F") and ud.category(c)[0] in "LN"


def breaks(t):
    """Soft wrap only at approved word/Han boundaries. Do not modify scientific tokens."""
    for k in range(1, len(t)):
        a, b = t[k-1:k+1]
        if b.isspace() or a in "（([〔【《“‘" or b in "，、。！？：；）)]〕】》”’.,;:!?%‰°":
            continue
        if ud.combining(b) or b in "⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉⁻⁺":
            continue
        if a == " ":
            prior, next_part = t[:k].rstrip(" "), t[k:]
            if re.search(r"(?:\d|[±×÷≃≈=:<>≤≥/·])$", prior) or b in "±×÷≃≈=:<>≤≥/·":
                continue
            if re.search(r"(?:^|\W)(?:pH|pKa|pKₐ|pOH|n|P|T)$", prior) and re.match(r"[+−-]?\d", next_part):
                continue
            if re.match(r"(?:[A-Za-zμµΩ°Å]+)(?:[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^?[−+-]\d+)", next_part):
                continue
            if re.search(r"(?:^|\s)[+−-]?\d+(?:[.,]\d+)?\s+[^\s]+$",prior) and re.match(
                    r"(?:mol|s|min|h|L|m[lL]|kg|mg|g|Hz|K|°C|Pa|V|A|J|W|cm|nm|m)(?:\s|[.,;:)]|$)",next_part):
                continue
            yield k
        elif (cjk(a) or cjk(b) or a in "，、。！？；：）") and a not in "+−-/" and b not in "+−-/":
            yield k
    yield len(t)


def line_measure(text, choices, size):
    left, top, right, bottom = 0, 0, 0, 0
    x = 0.0
    for f, run in runs(text, choices, size):
        l, t, r, b = f.getbbox(run, anchor="ls")
        left, top, right, bottom = min(left, math.floor(x+l)), min(top, t), max(right, math.ceil(x+r)), max(bottom, b)
        x += f.getlength(run)
    return left, top, max(right, math.ceil(x)), bottom


def wrap(paragraph, choices, size, width):
    # Choose few lines first, then balance their rendered widths. Soft spaces are
    # kept in the evidence and the original text; only trailing wrap spaces have no ink.
    measure = lambda t: line_measure(t.rstrip(" "), choices, size)
    full = measure(paragraph)
    if full[2]-full[0] <= width:
        return [(paragraph,full)]
    points = [0, *breaks(paragraph)]
    best = {0: (0, 0, [])}
    for i, start in enumerate(points[:-1]):
        if start not in best:
            continue
        count, cost, prev = best[start]
        for end in points[i+1:]:
            piece = paragraph[start:end]
            l, t, r, b = measure(piece)
            w = r-l
            if w > width:
                break
            if not piece.strip():
                continue
            score = (count+1, cost+(width-w)**2)
            if end not in best or score < best[end][:2]:
                best[end] = (*score, prev+[(piece, (l,t,r,b))])
    return best[len(paragraph)][2] if len(paragraph) in best else None


def typeset(root, label, box):
    text = label["text"]
    require(isinstance(text, str) and text and all(t.strip() for t in text.split("\n")), "empty label or blank line")
    require(len(text) <= 2000, "not a figure label; split paragraphs into separate editable records")
    selected = fonts(root, label, text)
    pad = label.get("pad", 2)
    require(type(pad) is int and 0 <= pad <= 512, "invalid pad")
    angle = label.get("rotate", 0)
    require(angle in (0, 90, -90), "rotate must be 0, 90, -90 (positive = counterclockwise)")
    align = label.get("align", "center")
    require(align in ("left", "center", "right"), "invalid align")
    W, H = box[2]-box[0], box[3]-box[1]
    if angle:
        W, H = H, W
    size = positive(label.get("size", 24), "size")
    minsize = positive(label.get("min_size", math.ceil(.70*size)), "min_size")
    require(minsize <= size, "min_size is larger than size")
    for px in range(size, minsize-1, -1):
        gap = max(2, math.ceil(.18*px))
        lines = []
        for p in text.split("\n"):
            pending = wrap(p, selected, px, W-2*pad)
            if not pending:
                break
            lines.extend(pending)
        else:
            # Common line metrics avoid a baseline jump between CJK and Latin.
            top = min(q[1] for _, q in lines)
            bottom = max(q[3] for _, q in lines)
            stride = bottom-top+gap
            height = len(lines)*stride-gap
            if height > H-2*pad:
                continue
            mask = Image.new("L", (W,H), 0)
            draw = ImageDraw.Draw(mask)
            y = (H-height)//2-top
            for line, (l,t,r,b) in lines:
                w = r-l
                x = {"center": (W-w)//2, "left":pad, "right":W-w-pad}[align]-l
                for font, run in runs(line.rstrip(" "), selected, px):
                    draw.text((x,y), run, fill=255, font=font, anchor="ls")
                    x += font.getlength(run)
                y += stride
            if angle:
                mask = mask.transpose(Image.Transpose.ROTATE_90 if angle==90 else Image.Transpose.ROTATE_270)
            bbox = mask.getbbox()
            require(bbox and bbox[0]>=pad and bbox[1]>=pad and bbox[2]<=mask.width-pad and bbox[3]<=mask.height-pad,
                    "ink touches the protected padding; increase the box")
            lines = [line for line,_ in lines]
            require("".join(lines) == text.replace("\n",""), "wrapping lost or changed characters")
            used = sorted(set(selected.values()))
            return mask, {
                "id": label["id"], "text":text, "size":px, "lines":lines, "box":box,
                "rotate":angle, "align":align,
                "ink_box":[v+box[i%2] for i,v in enumerate(bbox)],
                "fonts":[{"file":Path(f).name,"index":i,"name":face(f,i,px).getname()} for f,i in used]
            }
    raise ValueError(f"cannot fit at minimum size {minsize}px; reassign whitespace or add safe line breaks")


def diff_mask(a, b):
    # Do not use RGBA.getbbox's alpha-only default for RGB differences.
    chans = ImageChops.difference(a,b).split()
    out = chans[0]
    for ch in chans[1:]:
        out = ImageChops.lighter(out,ch)
    return out.point([0]+[255]*255)


def write_variant(root, source, clean, protect, labels, dest, save_options):
    require(isinstance(labels, list) and labels, "each requested variant needs a nonempty list of labels")
    canvas = source.copy()
    permit = Image.new("L",source.size,0)
    ids = set()
    changes = []
    for label in labels:
        name = label.get("id")
        require(isinstance(name,str) and name.strip() and name not in ids, f"duplicate or invalid id {name!r}")
        ids.add(name)
        try:
            box = rect(label["box"],source.size)
            erase = rect(label["erase"],source.size)
            mask, record = typeset(root,label,box)
            record["erase"] = erase
            record["color"] = rgb(label.get("color","#171717"))
            ink = record["ink_box"]
            require(not any(intersects(erase,p) or intersects(ink,p) for p in protect),
                    "overlap with protected object")
            for _,other,_,_ in changes:
                require(not any(intersects(p,q,1) for p in (erase,ink) for q in (other["erase"],other["ink_box"])),
                        f"overlap or inadequate separation from {other['id']}")
            patch = clean.crop(erase) if clean else background(source,label,erase)
            if clean is not None:
                record["cleanup_changed"] = bool(diff_mask(patch,source.crop(erase)).getbbox())
                if not record["cleanup_changed"]:
                    require(label.get("blank_verified") is True,
                            "unchanged cleanup patch: check old text, or explicitly confirm a pre-existing empty slot with blank_verified")
            changes.append((mask,record,patch,label))
        except (ValueError,KeyError,OSError) as e:
            raise ValueError(f"{name}: {e}") from e
    for _, record, patch, _ in changes:
        canvas.paste(patch,record["erase"])
        permit.paste(255,record["erase"])
    for mask, record, patch, label in changes:
        box, erase = record["box"], record["erase"]
        foreground = record["color"]
        local = canvas.crop(box)
        # Text translated into spare space must not sit over an unlisted mark.
        if any((box[0]<erase[0],box[1]<erase[1],box[2]>erase[2],box[3]>erase[3])):
            safe = background(source,label,erase) if not clean or "background" in label else None
            halo = mask.filter(ImageFilter.MaxFilter(3))
            outside = [(x,y) for y in range(mask.height) for x in range(mask.width)
                       if halo.getpixel((x,y)) and not(erase[0]<=x+box[0]<erase[2] and erase[1]<=y+box[1]<erase[3])]
            if outside:
                samples = [local.getpixel((x,y)) for x,y in outside]
                if safe is None:
                    safe = Counter(samples).most_common(1)[0][0]
                require(all(max(abs(a-b) for a,b in zip(s,safe)) <= 18 for s in samples),
                        f"{record['id']}: new ink overlaps existing detail; choose unoccupied space")
        pixels = lambda pic: pic.get_flattened_data() if hasattr(pic,"get_flattened_data") else pic.getdata()
        colors = [c for c,a in zip(pixels(local),pixels(mask)) if a>=96 and c[3]>224]
        if colors:
            bg = Counter(colors).most_common(1)[0][0]
            lo, hi = sorted([luminance(foreground),luminance(bg)])
            ratio = (hi+.05)/(lo+.05)
            record["contrast_on_modal_background"] = round(ratio,2)
            require(ratio >= 3, f"{record['id']}: insufficient foreground/background contrast")
        layer = Image.new("RGBA",mask.size,(*foreground,255))
        layer.putalpha(mask)
        canvas.alpha_composite(layer,(box[0],box[1]))
        permit.paste(255,box,mask.point([0]+[255]*255))
    canvas.save(dest,format="PNG",**save_options)
    actual,_ = image_file(dest)
    require(actual.size == source.size and not diff_mask(actual,canvas).getbbox(), "PNG reopening mismatch")
    delta = diff_mask(source,actual)
    outside = ImageChops.subtract(delta,permit)
    require(not outside.getbbox(), "pixels changed outside authorized erase and ink masks")
    require(not any(delta.crop(p).getbbox() for p in protect), "protected source pixels changed")
    return {"file":dest.name,"sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),
            "changed_outside":0, "changed_pixels":delta.histogram()[255],
            "labels":[record for _,record,_,_ in changes]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("--out",type=Path,required=True)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    root = args.plan.resolve().parent
    source,save_options = image_file(root/plan["source"])
    clean = image_file(root/plan["clean"])[0] if plan.get("clean") else None
    require(clean is None or clean.size == source.size, "model layer must be registered to source; do not stretch")
    protect = [rect(b,source.size) for b in plan.get("protect",[])]
    variants = plan["variants"]
    require(isinstance(variants,dict) and variants, "variants must map the requested filenames to labels")
    args.out.mkdir(parents=True,exist_ok=True)
    require(not any(args.out.iterdir()), "use an empty working output directory")
    evidence = {"canvas":source.size, "cleanup":"provided same-size patch; registration and origin require independent review" if clean else "flat fill",
                "source_sha256":hashlib.sha256((root/plan["source"]).read_bytes()).hexdigest(),
                "protect":protect, "variants":{},
                "scope":"Source text is as specified in the plan. Geometry and pixel checks are not OCR or semantic proof; inspect every rendered label."}
    if clean is not None:
        evidence["clean_sha256"] = hashlib.sha256((root/plan["clean"]).read_bytes()).hexdigest()
    for variant,labels in variants.items():
        require(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}",variant), "unsafe variant filename")
        target = args.out/(variant+".png")
        evidence["variants"][variant] = write_variant(root,source,clean,protect,labels,target,save_options)
    (args.out/"evidence.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Rendered {len(variants)} variant(s); check {args.out/'evidence.json'} and inspect PNGs.")


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,OSError) as exc:
        sys.exit(f"render: {exc}")
