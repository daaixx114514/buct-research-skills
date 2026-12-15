# Reuse exact SVG arrowheads without the original SVG

Requires Python 3.9+; uses only the standard library. Pack once from an authorized source, then keep the kit JSON with the series resources. The kit contains the selected marker subtrees themselves, not just a pointer to the reference figure.

Suppose the reference includes markup like:

```xml
<marker id="paper-tip" viewBox="0 0 10 8" refX="9" refY="4"
        markerWidth="7" markerHeight="5" orient="auto-start-reverse"
        markerUnits="strokeWidth">
  <path d="M0 0 L10 4 L0 8 Z" fill="#24466a"/>
</marker>
```

1. Save this as `spec.json`. Asset entries are optional and paths are relative to where the kit file will be saved.

   ```json
   {
     "markers": {"closed-tip": "paper-tip"},
     "tokens": {"accent": "#24466a", "body-font": "Noto Sans"},
     "roles": {
       "forward-flow": {"end": "closed-tip"},
       "two-headed": {"start": "closed-tip", "end": "closed-tip"},
       "explicitly-unmarked": {"start": null, "mid": null, "end": null}
     },
     "assets": {}
   }
   ```

   ```sh
   python series_kit.py pack example.svg spec.json series-kit.json
   ```

2. In the new drawing, assign stable SVG IDs to the individual paths/lines to change. Save a mapping such as:

   ```json
   {
     "sample-to-filter": "forward-flow",
     "axis-extent": "two-headed",
     "panel-divider": "explicitly-unmarked"
   }
   ```

   ```sh
   python series_kit.py apply series-kit.json next-figure.svg mapping.json next-figure-styled.svg
   ```

   The old `example.svg` is not read by this command. Start/mid/end mean the actual order of each destination path. No endpoints are inferred from which direction a line seems to point. Omitted slots and unlisted elements are left alone; explicit `null` writes SVG `none`. The helper adds new marker definitions and changes just the mapped marker properties (both presentation attributes and corresponding inline declarations). It does not move, reverse or redraw a path or edit any label. Output is reserialized XML; do not expect the original bytes, namespace prefixes, or formatting to be identical. Use a fresh path relative to your working directory, not an absolute path or an existing file.

3. To approve an existing raster asset for reuse, use an entry such as `"assets": {"logo": "assets/logo.png"}` and place that file beside the kit in the indicated subfolder. Packing records its SHA-256. Move the asset folder along with the kit; optionally verify after transfer:

   ```sh
   python series_kit.py audit series-kit.json
   ```

   Apply does not read, copy, embed or place these files. Tokens are handoff metadata; apply does not repaint the drawing or choose fonts. Audit checks bytes and paths, not image decoding or licensing.

## Moving a drawing between directories

An unchanged `href="sample.png"` can show a **different** sample after a move. If the output directory differs from the input SVG's, `apply` refuses non-fragment, non-data hrefs (including XLink), external or ambiguous CSS `url()`, `@import`, escapes in checked CSS/attributes, and `xml:base`. It exits 1 with `cross-directory apply:` and writes no drawing. Simple `#id` references and embedded PNG data URIs work across directories. This conservative check does not resolve dependencies, fetch files, validate embedded payloads or sanitize the destination.

Where permitted, embed the approved bytes in a working copy before applying. Otherwise write a fresh sibling of the input SVG and package dependencies with a native tool. Verify each linked asset's hash **at its final location**, then render from the isolated delivery tree and compare protected areas to the source. A kit audit alone verifies the kit's files, not what a moved drawing displays.

## Replaying in a different stylesheet

An approved standalone arrow can vanish under a destination rule such as `path { fill:none; stroke:none }`. For a destination with a style sheet or root paint/style, **apply** repeats the approved marker’s fill, stroke and related paint as inline declarations on the new marker subtree. Descendants retain their own assigned paint or inherit within the marker. This does not edit the original style sheet or redraw the path. **Pack** can strip the exact generated declarations on re-pack; arbitrary inline CSS inside the source marker is still unsupported.

This is **not** general CSS isolation. If the *approved* marker gets its appearance from an outside ancestor, author rule, context paint or variable, first bake the rendered values as literal attributes in a working copy; the packer cannot infer this and may accept a visually incomplete definition. Compare a cold replay against the actual approved rendering. Inspect clipping, visibility, display, transforms/scale, geometry, group opacity, mask effects and structural selectors (adding defs can affect child ordering). Compare a second render with the marker removed in a scratch copy: a zero difference at the intended tip needs investigation. Use native editing when the comparison fails.

## Supported boundary

Pack explicit, standalone SVG markers using plain vector shapes and presentation attributes. Bake any required inherited/style-sheet styling into the marker before packing. Script, animation, CSS style attributes, text, filters, references (including local gradient or use), and external resources are not supported inside kit markers. Existing resources in the destination are not sanitized and should already be trusted. Only `path`, `line`, `polyline` and `polygon` are role targets. Names are matched exactly, ambiguous duplicate IDs are rejected, and new marker IDs avoid existing IDs. Inspect the final rendering against the accepted figure, particularly if the destination CSS sets broad marker, color or stroke rules.
