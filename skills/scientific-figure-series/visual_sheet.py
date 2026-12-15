#!/usr/bin/env python3
"""Make a contact sheet from actual PNG renderings; no scoring."""
import argparse
import json
import math
from pathlib import Path
import sys

MAX_PIXELS = 24_000_000
MAX_EDGE = 8000
PAD = 12


def need(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi


def label(value):
    need(isinstance(value, str) and 0 < len(value) <= 64
         and all(c.isprintable() for c in value), "invalid label")
    return value


def keys(obj, required, optional=()):
    need(isinstance(obj, dict) and set(required) <= obj.keys()
         and obj.keys() <= set(required) | set(optional), "invalid manifest fields")


def shape(w, h):
    need(1 <= w <= MAX_EDGE and 1 <= h <= MAX_EDGE and w*h <= MAX_PIXELS,
         "image/sheet dimensions exceed limits")


def png(root, string):
    need(isinstance(string, str) and string and ":" not in string
         and "\\" not in string, "invalid PNG path")
    rel = Path(string)
    need(not rel.is_absolute() and ".." not in rel.parts, "PNG path must be relative")
    path = (root / rel).resolve(strict=True)
    need(path.is_relative_to(root) and path.is_file() and path.suffix.lower() == ".png",
         "PNG must be a file within manifest directory")
    need(path.stat().st_size <= 32_000_000, "PNG file too large")
    with Image.open(path, formats=["PNG"]) as img:
        shape(*img.size)
        need(getattr(img, "n_frames", 1) == 1, "animated PNG not supported")
        return img.convert("RGBA")


def duplicate_checked(pairs):
    obj = {}
    for key, value in pairs:
        need(key not in obj, "duplicate manifest key")
        obj[key] = value
    return obj


def make(manifest, output, compare=False, strict=False):
    with manifest.open("rb") as f:
        data = f.read(65537)
    need(len(data) <= 65536, "manifest too large")
    config = json.loads(data, object_pairs_hook=duplicate_checked)
    keys(config, ("panels", "thumbnail_width"), ("roles", "crop_scale"))
    tw = config["thumbnail_width"]
    need(type(tw) is int and 120 <= tw <= 1200, "thumbnail_width must be 120 to 1200")
    crop_scale = config.get("crop_scale", 1)
    need(number(crop_scale, .05, 4), "crop_scale must be between 0.05 and 4")
    panels = config["panels"]
    roles = config.get("roles", [])
    need(isinstance(panels, list) and 2 <= len(panels) <= 12, "need 2 to 12 panels")
    need(isinstance(roles, list) and len(roles) <= 12, "at most 12 crop roles")
    physical = []
    ids = []
    for p in panels:
        keys(p, ("id", "file"), ("print_width_mm",))
        ids.append(label(p["id"]))
        physical.append(p.get("print_width_mm"))
        if "print_width_mm" in p:
            need(number(p["print_width_mm"], 1, 1000), "invalid print_width_mm")
    need(len(set(ids)) == len(ids), "duplicate panel id")
    present = [v for v in physical if v is not None]
    need(not present or len(present) == len(ids), "provide all or no print_width_mm")
    widths = [max(1, round(tw * v / max(present))) for v in present] if present else [tw]*len(ids)

    imgs = []
    sizes = []
    for p in panels:
        img = png(manifest.resolve().parent, p["file"])
        sizes.append(img.width*img.height)
        need(sum(sizes) <= MAX_PIXELS, "combined input pixel limit exceeded")
        imgs.append(img)
    font = ImageFont.load_default()
    def size(w, h, scale):
        return max(1, round(w*scale)), max(1, round(h*scale))
    def text_width(value):
        box = font.getbbox(value)
        return box[2]-box[0]
    headers = [f"{i} | {w:g} mm" if present else i for i,w in zip(ids, physical)]
    cols = [max(w, text_width(h)) for w,h in zip(widths, headers)]
    factors = [tw*v/(max(present)*im.width) for v,im in zip(present, imgs)] if present else [1]*len(imgs)
    rows = [("Full panels", [(None, size(im.width, im.height, w/im.width)) for im,w in zip(imgs,widths)])]
    metrics = []
    seen_roles = set()
    for role in roles:
        keys(role, ("label", "boxes"))
        name = label(role["label"])
        need(name not in seen_roles, "duplicate role label")
        seen_roles.add(name)
        boxes = role["boxes"]
        need(isinstance(boxes, dict) and boxes.keys() <= set(ids), "invalid role panel id")
        row = []
        for index, (i, im, factor) in enumerate(zip(ids, imgs, factors)):
            if i not in boxes:
                row.append((None, None))
                continue
            box = boxes[i]
            need(isinstance(box, list) and len(box) == 4 and all(type(v) is int for v in box),
                 "crop box must contain four integers")
            x0,y0,x1,y1 = box
            need(0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height, "crop outside image")
            dims = size(x1-x0, y1-y0, crop_scale*factor)
            cols[index] = max(cols[index], dims[0])
            row.append((box, dims))
        rows.append((name, row))
        if compare:
            ref = None
            for panel, img, (box, _) in zip(ids, imgs, row):
                result = {"role":name, "panel":panel}
                metrics.append(result)
                if box is None:
                    result["status"] = "missing"
                    continue
                crop = img.crop(box)
                if strict:
                    paper = Image.new("RGBA",crop.size,"white")
                    paper.alpha_composite(crop)
                    result["uniform_on_white"] = all(lo == hi for lo, hi in paper.convert("RGB").getextrema())
                if ref is None:
                    ref, ref_id = crop, panel
                    result["status"] = "reference"
                    continue
                result["reference"] = ref_id
                if crop.size != ref.size:
                    result["status"] = "size-mismatch"
                    continue
                channels = ImageChops.difference(ref, crop).split()
                visible = ImageChops.lighter(ref.getchannel("A"),crop.getchannel("A")).point([0]+[255]*255)
                mask = channels[3]
                for channel in channels[:3]:
                    mask = ImageChops.lighter(mask,ImageChops.multiply(channel,visible))
                total = mask.width * mask.height
                changed = total - mask.histogram()[0]
                result.update(status="compared", changed_pixels=changed, total_pixels=total,
                              changed_fraction=changed/total, bbox=mask.getbbox())

    row_heights = [max([28] + [d[1] for _,d in cells if d]) for _,cells in rows]
    w = max(sum(cols) + PAD*(len(cols)+1), max(text_width(n) + PAD*2 for n,_ in rows))
    h = 50 + sum(row_heights) + 36*len(rows)
    shape(w, h)
    sheet = Image.new("RGBA", (w,h), "#e9eef1")
    draw = ImageDraw.Draw(sheet)
    draw.text((PAD, 8), "Visual review only | " + ("common physical scale" if present else "equal panel thumbnail widths"), fill="#203044", font=font)
    x = PAD
    for header, width in zip(headers, cols):
        draw.text((x,28), header, fill="#203044", font=font)
        x += width+PAD
    y = 50
    for (name, cells), height in zip(rows, row_heights):
        draw.text((PAD,y), name, fill="#203044", font=font)
        y += 19
        x = PAD
        for (box, dims), img, width in zip(cells, imgs, cols):
            if dims is None:
                draw.text((x,y+6), "NOT PROVIDED", fill="#932f29", font=font)
            else:
                piece = (img.crop(box) if box is not None else img).resize(dims, Image.Resampling.LANCZOS)
                left = x+(width-piece.width)//2
                draw.rectangle((left,y,left+piece.width-1,y+piece.height-1), fill="white")
                sheet.alpha_composite(piece,(left,y))
            x += width+PAD
        y += height+17
    if compare:
        need(bool(roles), "comparison requires crop roles")
    if strict:
        failed = [m for m in metrics if m["status"] not in ("reference","compared")
                  or m.get("uniform_on_white") or m.get("changed_pixels",0)]
    with output.open("xb") as f:
        sheet.convert("RGB").save(f, format="PNG")


    if compare:
        print(json.dumps({"native_pixel_comparisons":metrics},ensure_ascii=True))
        if strict and failed:
            raise ValueError("registered crops missing, uniform, unequal in size or different: " +
                             json.dumps([[m["role"],m["panel"]] for m in failed],ensure_ascii=True))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", action="store_true", help="report raw aligned crop differences as JSON on stdout")
    parser.add_argument("--expect-same",action="store_true",
                        help="require all aligned, non-uniform-on-white crops of each role to match exactly")
    args = parser.parse_args()
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageChops
    except ImportError:
        parser.exit(2, "visual sheet requires Pillow\n")
    try:
        need(args.output.suffix.lower() == ".png", "output must end in .png")
        need(not args.output.exists() and not args.output.is_symlink(), "output already exists")
        make(args.manifest, args.output, args.compare or args.expect_same, args.expect_same)
    except (OSError, TypeError, ValueError, RuntimeError, Image.DecompressionBombError) as exc:
        parser.exit(2, f"visual sheet: {exc}\n")
