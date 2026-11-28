# Minimal call example

> The output below is an **illustrative example** (marked `[示例]`), not a
> formal case result. It demonstrates the interface and the shape of the output.

## Input

A two-column paper `paper.pdf` and a task asking to extract the abstract and
locate it.

## Call

```bash
python scripts/parse_pdf.py paper.pdf --out-dir /app/work
```

Terminal output:

```
wrote /app/work/result.json
wrote /app/work/document.md
pages=8 text_layer=True status=success
```

## Illustrative `document.md` fragment `[示例]`

```markdown
# Deep Residual Learning for Image Recognition

<!-- ===== page 1 (layout: two_column) ===== -->
## Abstract `[p1·p1-b2]`

Deeper neural networks are more difficult to train. We present a residual
learning framework ... `[p1·p1-b3]`

## 1. Introduction `[p1·p1-b4]`

Deep convolutional neural networks [22, 21] have led to a series of ...
`[p1·p1-b5]`
```

## Illustrative `result.json` fragment `[示例]`

```json
{
  "schema_version": "1.0",
  "page_count": 8,
  "has_text_layer": true,
  "sections": [
    {"page": 1, "title": "1. Introduction", "block_id": "p1-b4", "level": 1}
  ],
  "pages": [
    {
      "page": 1,
      "layout": "two_column",
      "column_split": 296.5,
      "reading_order": ["p1-b2", "p1-b3", "p1-b4", "p1-b5"],
      "blocks": [
        {
          "id": "p1-b2",
          "page": 1,
          "bbox": [50.1, 92.3, 286.4, 104.3],
          "type": "heading",
          "column": "left",
          "order": 2,
          "text": "Abstract",
          "uncertain": false
        }
      ]
    }
  ],
  "status": {"code": "success", "message": "", "warnings": []},
  "change_log": [{"step": "parse", "backend": "pymupdf"}]
}
```

## Answering with evidence `[示例]`

The abstract is on page 1, block `p1-b3`, and begins "Deeper neural networks are
more difficult to train." — traceable via the `[p1·p1-b3]` marker.
