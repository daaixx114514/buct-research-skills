# Optional visual review of a figure series

1. Render the **actual delivered artwork** with its intended renderer and fonts. Use lossless PNGs, not thumbnails embedded in a report. Put the manifest in a directory containing the renders (subdirectories are fine).
2. Build a side-by-side sheet with Python 3.9+ and Pillow 9.1+: `python visual_sheet.py panels.json review.png`. This writes a new PNG and never overwrites an existing output. It does not render SVGs, evaluate style, or certify a pass.
3. Open the sheet at 100% zoom and inspect the full-panel row first. Compare typography, hierarchy, margins, line contrast and recurring symbols at the chosen display width. Then inspect equivalent crops to distinguish styling differences from intentional scientific differences. If e.g. a subscript is legible only in the enlargement, report that as a legibility risk at the inspected display width. Verify scientific topology, label values and dimensions separately against source evidence. Mark missing/uninspected roles as unknown rather than passed.

Example manifest (adjust boxes to measured source pixels):

```json
{
  "thumbnail_width": 320,
  "panels": [
    {"id": "Low-pass", "file": "lowpass.png", "print_width_mm": 85},
    {"id": "High-pass", "file": "highpass.png", "print_width_mm": 85}
  ],
  "crop_scale": 3,
  "roles": [
    {"label": "Input-voltage label", "boxes": {
      "Low-pass": [385, 562, 475, 638],
      "High-pass": [245, 420, 335, 500]
    }}
  ]
}
```

Panel and role arrays determine ordering. Box coordinates are `[left, top, right, bottom]` in source PNG pixels; right/bottom are exclusive. Missing boxes visibly say **NOT PROVIDED**. With `print_width_mm` on every panel, the widest physical panel uses `thumbnail_width`, narrower panels render proportionately, and crops share the same physical scale (multiplied by `crop_scale`). The example compares 85 mm panels at a 320 px review width, not a claim about printer DPI. Without print widths, full panels use equal thumbnail width and crops use one common **source pixel** scale, which is not a physical comparison for exports at different pixel densities. Artwork alpha is composited on white for this review; check transparent artwork on its real destination background separately.

After changing font sizes or positions, remeasure each role box and leave a visible margin around the actual ink/outline. A missing corner or cropped glyph at the edge of the audit box can be caused by the audit crop; open the full delivered panel before diagnosing clipping.

## Compare registered copies

After rendering the [worked example](STYLE.md), copy `example/sheet.json` beside A.png and B.png. Run this inside the working directory.

```sh
python "$S/visual_sheet.py" sheet.json review.png --compare > comparison.json
```

For each role, the first available crop is the reference. The report counts pixels with changed alpha or visible RGB in equal-sized, aligned **native** crops before resizing. Coordinates in the difference box are relative to the crop. Missing or differently sized crops are reported separately. Compare copies with the same pose, background, scale and registration. Do not interpret differences in legitimate states or text as errors. Zero differences can also mean two blank crops. Inspect the sheet and compare to the approved source. Omit `--compare` for ordinary visual review.

## Require exact copies when the source calls for them

Use `--expect-same` in place of `--compare` only for aligned copies of identical size and orientation, rendered with the same settings on white. This also writes the visual sheet and JSON report. It exits 2 if a crop is missing, uniformly colored on white, mismatched in size or different from the first crop. Inspect the cause. Identical but incorrect icons can still pass. Include an approved control crop where available and inspect actual visibility.

For a confirmed style or master mismatch, rebuild the affected panel from its source with the approved configuration, render again and rerun on a fresh output path. If a legitimate state, background or size differs, keep it and use ordinary comparison. Never equalize different labels, curves or states just to satisfy this test.
