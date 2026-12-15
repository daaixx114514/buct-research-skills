#!/usr/bin/env python3
"""Check a registered PNG pair and independently authorized edit boxes.
Optional --restore NEW.png keeps candidate samples only inside those boxes.
Instead, --locked treats boxes as read-only protected windows, e.g. plots
in mixed SVG/PNG figures. Compare registered full-page exports rendered in
the same environment from the new source and delivered drawing. This mode
says nothing about pixels outside those windows and cannot restore.
No resampling, alpha blending, semantic recognition or image generation.
"""
import argparse
import io
import json
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def load(data, read_only=False):
    require(data[12:16] == b'IHDR' and data[24:26] in (b'\x08\x02', b'\x08\x06'),
            'need 8-bit RGB/RGBA PNG')
    extra = (b'gAMA', b'cHRM', b'sRGB', b'iCCP', b'bKGD', b'sBIT') if read_only else ()
    offset = 8
    while offset < len(data):
        tag = data[offset+4:offset+8]
        require(tag in (b'IHDR', b'IDAT', b'IEND', b'pHYs', b'tEXt', b'iTXt', b'zTXt') + extra,
                'special PNG chunk: use a native, metadata-aware workflow')
        offset += int.from_bytes(data[offset:offset+4], 'big') + 12
    with Image.open(io.BytesIO(data), formats=['PNG']) as im:
        require(im.width * im.height <= 16_777_216 and im.n_frames == 1,
                'oversized or animated PNG')
        im.verify()
    with Image.open(io.BytesIO(data), formats=['PNG']) as im:
        im.load()
        require('aspect' not in im.info and 'dpi' not in im.text,
                'check resolution or pixel aspect metadata natively')
        return im.copy()


def color_chunks(data):
    offset, chunks = 8, []
    while offset < len(data):
        end = offset + int.from_bytes(data[offset:offset+4], 'big') + 12
        if data[offset+4:offset+8] in (b'gAMA', b'cHRM', b'sRGB', b'iCCP', b'bKGD', b'sBIT'):
            chunks.append(data[offset+4:end-4])
        offset = end
    return sorted(chunks)


def read_png(path, read_only):
    require(path.is_file() and path.stat().st_size <= 72_000_000, 'need a bounded file')
    raw = path.read_bytes()
    return load(raw, read_only), color_chunks(raw)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate edit ID')
    return obj


def boxes(path, size, disjoint=True):
    require(path.is_file() and path.stat().st_size <= 65536, 'invalid manifest size')
    data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)
    require(isinstance(data, dict) and 1 <= len(data) <= 256, 'need 1–256 edit boxes')
    seen = []
    for name, box in data.items():
        require(name.strip() and isinstance(box, list) and len(box) == 4
                and all(type(v) is int for v in box), 'need named integer rectangles')
        x, y, r, b = box
        require(0 <= x < r <= size[0] and 0 <= y < b <= size[1], 'box outside image')
        require(not disjoint or all(r <= u or b <= v or x >= w or y >= h for u,v,w,h in seen),
                'overlapping edit boxes')
        seen.append(box)
    return data


def deltas(a, b):
    # RGBA.getbbox() may only inspect alpha: equal opacity can hide a changed unit.
    d = ImageChops.difference(a, b)
    mask = d.getchannel(0)
    for i in range(1, len(d.getbands())):
        mask = ImageChops.lighter(mask, d.getchannel(i))
    return mask


def count(mask):
    return mask.width * mask.height - mask.histogram()[0]


def run(args):
    src, meta_a = read_png(args.source, not args.restore)
    proposal, meta_b = read_png(args.candidate, not args.restore)
    require(meta_a == meta_b, 'different color or background metadata: inspect natively')
    require(src.size == proposal.size and src.mode == proposal.mode, 'size or mode mismatch')
    require(src.info.get('dpi') == proposal.info.get('dpi'), 'different PNG resolution metadata')
    regions = boxes(args.boxes, src.size)
    diff = deltas(src, proposal)
    if (args.required or args.edits) and not args.locked:
        raise ValueError('--required and --edits need --locked')
    if args.locked:
        required = boxes(args.required, src.size, False) if args.required else {}
        for name, (x,y,r,b) in required.items():
            covered = sum(max(0, min(r,w)-max(x,u)) * max(0, min(b,h)-max(y,v))
                          for u,v,w,h in regions.values())
            require(covered == (r-x)*(b-y), 'unprotected required area: ' + name)
        hits = {}
        for name, box in regions.items():
            cut = diff.crop(box)
            extent = cut.getbbox()
            if extent:
                x, y, r, b = extent
                hits[name] = {'pixels': count(cut), 'bbox': [x+box[0], y+box[1],
                                                             r+box[0], b+box[1]]}
        require(not hits, 'protected pixels differ: ' + json.dumps(hits, ensure_ascii=True))
        lock_report = {'locked_boxes_checked': list(regions), 'changed_inside': 0,
                       'required_covered': list(required), 'outside_checked': bool(args.edits)}
        if not args.edits:
            print(json.dumps(lock_report, ensure_ascii=True))
            return
        edits = boxes(args.edits, src.size)
        for x,y,r,b in edits.values():
            require(all(r<=u or b<=v or x>=w or y>=h for u,v,w,h in regions.values()),
                    'edit authorization overlaps a lock')
        regions = edits
    counts = {}
    for name, box in regions.items():
        cut = diff.crop(box)
        extent = cut.getbbox()
        require(extent, f'{name}: missing edit')
        x, y, r, b = extent
        require(x > 0 and y > 0 and r < cut.width and b < cut.height,
                f'{name}: change touches box edge; inspect clipping or registration')
        if src.mode == 'RGBA':
            coverage = ImageChops.lighter(src.crop(box).getchannel('A'),
                                          proposal.crop(box).getchannel('A'))
            require(ImageChops.darker(cut, coverage).getbbox(),
                    f'{name}: changes only in fully transparent samples')
        counts[name] = count(cut)
    outside = count(diff) - sum(counts.values())
    del diff
    report = {'changed_in_boxes': counts, 'candidate_outside': outside}
    if args.locked:
        report.update(lock_report)
    if not args.restore:
        require(not outside, f'{outside} changed pixels outside authorized boxes')
    else:
        require(args.restore.suffix.lower() == '.png', 'new file must end in .png')
        fixed = src.copy()
        for box in regions.values():
            fixed.paste(proposal.crop(box), box)  # samples, not an alpha composite
        encoded = io.BytesIO()
        options = {'dpi': src.info['dpi']} if 'dpi' in src.info else {}
        fixed.save(encoded, format='PNG', **options)
        del fixed
        saved = load(encoded.getvalue())
        require(saved.info.get('dpi') == src.info.get('dpi'), 'output dpi mismatch')
        require(all(deltas(saved.crop(b), proposal.crop(b)).getbbox() is None
                    for b in regions.values()), 'output differs inside box')
        require(count(deltas(saved, src)) == sum(counts.values()), 'output leak')
        with args.restore.open('xb') as f:
            f.write(encoded.getbuffer())
        report['restored_outside'] = 0
    print(json.dumps(report, ensure_ascii=True))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('candidate', type=Path)
    p.add_argument('boxes', type=Path, help='JSON object: region ID -> [left,top,right,bottom), pixels')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--locked', action='store_true', help='compare only inside protected windows')
    mode.add_argument('--restore', type=Path, help='write a new work copy, never overwrite')
    p.add_argument('--required', type=Path, help='with --locked: independently listed features that locks must cover')
    p.add_argument('--edits', type=Path, help='with --locked: also check mandatory edits and all other pixels')
    args = p.parse_args()
    try:
        from PIL import Image, ImageChops
    except ImportError:
        p.exit(2, 'raster_guard needs Pillow\n')
    try:
        run(args)
    except (OSError, ValueError, TypeError, RuntimeError, SyntaxError, Image.DecompressionBombError) as exc:
        p.exit(2, f'raster_guard: {exc}\n')
