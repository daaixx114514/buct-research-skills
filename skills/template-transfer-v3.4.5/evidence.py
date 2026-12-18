"""Pin source claims to the original material and identify leftover or ambiguous evidence."""

from pathlib import Path
import csv, re, hashlib, unicodedata
from functools import lru_cache
from decimal import Decimal
from facts import need, num
from rendercheck import norm
from pptx import Presentation
import fitz


def file_at(src, key):
    target = (src / key).resolve()
    need(
        target.is_relative_to(src.resolve()) and target.is_file(),
        "unknown input: " + str(key),
    )
    return target


def digest_bytes(x):
    return hashlib.sha256(x).hexdigest()


@lru_cache(maxsize=24)
def source_pages(path, sha):
    ext = path.suffix.lower()
    if ext == ".pdf":
        with fitz.open(path) as pdf:
            return [pg.get_text() for pg in pdf]
    if ext == ".pptx":
        doc = Presentation(path)
        return [
            "\n".join(
                [getattr(x, "text", "") for x in s.shapes]
                + [
                    c.text
                    for x in s.shapes
                    if x.has_table
                    for c in x.table.iter_cells()
                ]
                + [
                    s.notes_slide.notes_text_frame.text
                    if s.has_notes_slide and s.notes_slide.notes_text_frame is not None
                    else ""
                ]
            )
            for s in doc.slides
        ]
    if ext in (".md", ".csv", ".tsv", ".txt", ".json"):
        return path.read_text(encoding="utf-8-sig").splitlines()
    return None


def pin(src, ref, manifest):
    p = file_at(src, ref["file"])
    key = p.relative_to(src.resolve()).as_posix()
    pages = source_pages(p, manifest[key])
    need(pages is not None, "unsupported pinpoint source: " + key)
    numbered = p.suffix.lower() in (".pdf", ".pptx")
    scope = ref.get("page" if numbered else "lines")
    if isinstance(scope, list) and len(scope) == 1:
        scope = scope[0]
    if isinstance(scope, int):
        a = b = scope
    else:
        need(
            isinstance(scope, list) and len(scope) == 2,
            "specify page or lines [first,last]",
        )
        a, b = scope
    need(
        type(a) == type(b) == int and 1 <= a <= b <= len(pages),
        "source location outside " + key,
    )
    extract = "\n".join(pages[a - 1 : b])
    quote = ref.get("quote")
    if quote is not None:
        needle = norm(quote)
        need(
            needle and needle in norm(extract),
            "source excerpt not found on indicated page or lines of " + key,
        )
    return dict(
        file=key,
        sha256=manifest[key],
        unit="page" if numbered else "line",
        start=a,
        end=b,
        excerpt_sha256=digest_bytes(extract.encode()),
        quote=quote,
    )


def infer_refs(src, source, manifest):
    """Parse explicit local file+line/page references only, never guess a range from semantic labels."""
    unamb = {}
    for k in manifest:
        if Path(k).suffix.lower() not in (
            ".pdf",
            ".pptx",
            ".md",
            ".csv",
            ".tsv",
            ".txt",
            ".json",
        ):
            continue
        for alias in {k, Path(k).name}:
            unamb.setdefault(alias.casefold(), set()).add(k)
    keys = {a: next(iter(v)) for a, v in unamb.items() if len(v) == 1}
    if not keys:
        return [], []
    pattern = re.compile(
        r"(?<![A-Za-z0-9_.])(?:"
        + "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))
        + r")(?![A-Za-z0-9_.])",
        re.I,
    )
    accepted = []
    review = []
    seen = set()
    for chunk in source if isinstance(source, list) else [source]:
        s = unicodedata.normalize("NFKC", str(chunk))
        spans = list(pattern.finditer(s))
        for j, match in enumerate(spans):
            key = keys[match.group().casefold()]
            section = s[
                match.end() : spans[j + 1].start() if j + 1 < len(spans) else len(s)
            ]
            ext = Path(key).suffix.lower()
            page = ext in (".pptx", ".pdf")
            unit = "page" if page else "lines"
            seq = r"(\d+(?:\s*[-–—~至、,/]\s*\d+)*)"
            units = (
                ["页", "(?:页码|幻灯片|slide[s]?|page[s]?|p\\.)"]
                if page
                else ["行", "(?:行|lines?|rows?|L)"]
            )
            pats = [
                r"第\s*" + seq + r"\s*" + units[0],
                r"(?:^|[\s:（(,，;；])" + units[1] + r"\s*[:：]?\s*" + seq,
            ]
            for pat in pats:
                for m in re.finditer(pat, section, re.I):
                    if ext == ".pdf" and re.search(
                        "期刊|原刊|印刷|journal",
                        section[max(0, m.start() - 6) : m.start()],
                        re.I,
                    ):
                        continue
                    for bit in re.split(r"[,、/]", m[1]):
                        ns = [int(x) for x in re.findall(r"\d+", bit)]
                        if len(ns) > 2:
                            continue
                        token = (key, ns[0], ns[-1])
                        if token in seen:
                            continue
                        seen.add(token)
                        try:
                            hit = pin(
                                src,
                                {"file": key, unit: ns if len(ns) > 1 else ns[0]},
                                manifest,
                            )
                            hit["mode"] = "parsed reference; scope only"
                            accepted.append(hit)
                        except (ValueError, UnicodeError, IndexError) as exc:
                            review.append(
                                f"check reference {key} {m[0].strip()} (file vs printed numbering)"
                            )
    return accepted, review


def trace_pages(src, cfg, rows, manifest):
    for page, row in zip(cfg["pages"], rows):
        refs = page.get("refs", [])
        row["sources"] = page["source"]
        row["claim"] = page.get("claim", page["title"])
        row["seconds"] = page["seconds"]
        if isinstance(refs, dict):
            refs = [refs]
        normalized = []
        for q in refs:
            if isinstance(q, dict) and "line" in q and "lines" not in q:
                q = dict(q, lines=q["line"])
            if (
                isinstance(q, dict)
                and isinstance(q.get("lines"), list)
                and len(q["lines"]) > 2
            ):
                normalized.extend(dict(q, lines=k) for k in q["lines"])
            else:
                normalized.append(q)
        row["refs"] = [pin(src, q, manifest) for q in normalized]
        if not refs:
            row["refs"], row["reference_warnings"] = infer_refs(
                src, page["source"], manifest
            )
        found = []
        text = norm(str(page["source"])).casefold()
        for k, h in manifest.items():
            if norm(k).casefold() in text or norm(Path(k).name).casefold() in text:
                found.append({"file": k, "sha256": h})
        row["named_files"] = found
        row["source_check"] = (
            "located"
            if refs
            else (
                "parsed scope"
                if row["refs"]
                else ("file name only" if found else "manual locator")
            )
        )
        row["origin"] = page.get("from_slide")
        row["speaker_note_sha256"] = digest_bytes(page["notes"].encode())
        for obj in row["objects"]:
            if obj["role"] == "picture":
                spec = obj["image"]
                path = file_at(src, spec["file"])
                key = path.relative_to(src.resolve()).as_posix()
                obj["origin"] = {
                    k: spec[k] for k in ("file", "page", "clip", "image") if k in spec
                }
                obj["origin"].update(sha256=manifest[key])


def chart_binding(src, item):
    """Lookup values by explicit row identifiers; never silently shift columns or trim rows."""
    if "binding" not in item:
        return item
    spec = item["binding"]
    path = file_at(src, spec["file"])
    with path.open(encoding=spec.get("encoding", "utf-8-sig"), newline="") as f:
        rd = csv.DictReader(f, delimiter="\t" if path.suffix.lower() == ".tsv" else ",")
        need(
            rd.fieldnames and len(set(rd.fieldnames)) == len(rd.fieldnames),
            "duplicate/missing headers",
        )
        rows = []
        for r in rd:
            need(None not in r and None not in r.values(), "malformed record")
            if all(r[k] == str(v) for k, v in spec.get("where", {}).items()):
                rows.append((rd.line_num, r))
    label = spec["category"]
    data = {r[label]: (n, r) for n, r in rows}
    need(
        len(rows) > 0 and len(data) == len(rows) and all(data),
        "empty or nonunique category after filtering",
    )
    order = list(map(str, spec.get("order", data.keys())))
    need(
        len(order) == len(data) and set(order) == set(data),
        "category order must cover all selected rows once",
    )
    series = {
        str(title): [float(num(data[k][1][col])) for k in order]
        for title, col in spec["columns"].items()
    }
    need(series and all(series), "missing series or name")
    for k, v in [("categories", order), ("series", series)]:
        need(k not in item or item[k] == v, "manual data conflict with linked " + k)
        item[k] = v
    item["row_links"] = [dict(category=k, line_end=data[k][0]) for k in order]
    return item


def link_reading(src, item):
    """A measured difference is a signed comparison of two listed source values."""
    spec = item.get("reading") or {}
    points = spec.get("points")
    if not points:
        return
    from facts import resolve

    need(len(points) == 2, "two source points required")
    resolved = resolve({"start": points[0], "end": points[1]}, src)
    values = [v.get("unrounded", v["value"]) for v in resolved.values()]
    for record in resolved.values():
        if record.get("unit"):
            need(
                norm(record["unit"]) == norm(spec["unit"]),
                "reading unit differs from source",
            )
    if "values" in spec:
        need(
            list(map(num, spec["values"])) == list(map(num, values)),
            "manual values disagree with linked observations",
        )
    spec["values"] = values
    spec["point_evidence"] = resolved


def enrich(src, cfg):
    for page in cfg["pages"]:
        items = page.get("items", [])
        if isinstance(items, str):
            continue
        for item in items:
            if isinstance(item, dict):
                chart_binding(src, item)
                link_reading(src, item)


def reference_index(src, limit=7):
    """Produce a compact index, pointing to input pages rather than inferred readings."""
    for path in sorted(src.rglob("*")):
        if (
            path.suffix.lower() not in (".pdf", ".md", ".txt")
            or path.name.lower() == "task.md"
        ):
            continue
        if path.suffix.lower() == ".pdf":
            with fitz.open(path) as d:
                print(
                    path.relative_to(src),
                    len(d),
                    "PDF pages (1-based), image index (0-based), W, H, xref, bbox",
                )
                for index, p in enumerate(d, 1):
                    text = p.get_text()
                    lines = text.splitlines()
                    heads = [
                        s.strip()
                        for s in lines
                        if re.match(
                            r"^\s*(?:Figure |Fig\. ?|Table |图 ?|表 ?|[1-9]\d?\.\d)",
                            s,
                            re.I,
                        )
                    ]
                    print(
                        index,
                        " ".join(heads[:5])[:240] or " ".join(lines[:2])[:85],
                        [
                            (
                                j,
                                x["width"],
                                x["height"],
                                x.get("xref"),
                                [round(v) for v in x["bbox"]],
                            )
                            for j, x in enumerate(p.get_image_info(xrefs=True))
                        ][:limit],
                    )
        elif path.stat().st_size < 12000:
            try:
                print(path.relative_to(src), "numbered text")
                for j, line in enumerate(
                    path.read_text(encoding="utf-8-sig").splitlines(), 1
                ):
                    if line.strip():
                        print(j, line[:700])
            except UnicodeDecodeError:
                print("check text encoding")
