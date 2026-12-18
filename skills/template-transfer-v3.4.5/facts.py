"""Resolve source values, locators and arithmetic once for slides, notes and data."""

import csv, re, hashlib
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from functools import lru_cache


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def num(t):
    x = Decimal(str(t).strip().replace("−", "-"))
    need(x.is_finite(), "not a finite measurement")
    return x


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def calc(op, a, b, places):
    x, y = num(a.get("unrounded", a["value"])), num(b.get("unrounded", b["value"]))
    u = a["unit"]
    need(u and u == b["unit"], "explicit matching units needed")
    need(type(places) == int and 0 <= places <= 16, "decimal places 0..16")
    with localcontext() as ctx:
        ctx.prec = 60
        if op == "diff":
            need(u not in ("%", "‰"), "choose pp for percentage points")
            v = x - y
        elif op == "pp":
            need(u == "%", "pp needs %")
            v = x - y
            u = "pp"
        elif op in ("ratio", "relative", "percent"):
            need(y != 0, "zero baseline")
            v, u = {
                "ratio": (x / y, "1"),
                "relative": (100 * (x - y) / y, "%"),
                "percent": (100 * x / y, "%"),
            }[op]
        else:
            raise ValueError("unrecognized operation " + op)
        shown = v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        return dict(
            value=format(abs(shown) if shown == 0 else shown, "f"),
            unit=u,
            unrounded=str(v),
        )


DAMAGE = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\ufffd]")


def numeric_excerpt(content, quote, value, key):
    """Check the actual occurrence including neighboring sign/exponent, not only the substring."""
    if not re.fullmatch(
        r"[+\-−]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+−-]?\d+)?", value
    ):
        return
    pos = content.index(quote)
    valid = []
    for part in re.finditer(re.escape(value), quote):
        lo, hi = pos + part.start(), pos + part.end()
        left, right = content[max(lo - 32, 0) : lo], content[hi : hi + 32]
        if re.search(r"(?:[+\-−±∓–]\s*|\d|[.]\d*|\d[eE][+\-−]?)$", left):
            continue
        if re.match(r"^(?:[.,]?\d|[eE][+−-]?\d|\s*[×x]\s*10|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹])", right):
            continue
        if DAMAGE.search(left[-4:] + right[:2]):
            continue
        valid.append(lo)
    need(
        valid,
        key
        + ": incomplete numeric token or damaged sign. Inspect the rendered page and record a visual reading if needed.",
    )


def visual(path, src, key):
    import fitz

    page = src["page"]
    box = src["box"]
    need(
        path.suffix.lower() == ".pdf"
        and len(box) == 4
        and isinstance(src.get("review"), str)
        and src["review"].strip(),
        key + ": provide a PDF region and manual reading rationale",
    )
    with fitz.open(path) as pdf:
        need(type(page) == int and 1 <= page <= len(pdf), key + ": invalid page")
        p = pdf[page - 1]
        r = fitz.Rect(box)
        need(not r.is_empty and p.rect.contains(r), key + ": invalid crop")
        data = p.get_pixmap(clip=r, matrix=fitz.Matrix(3, 3), alpha=False).tobytes(
            "png"
        )
        sha = hashlib.sha256(data).hexdigest()
        need(
            src.get("crop_sha256") == sha,
            key
            + ": crop changed or not provided. Re-read the crop produced by source.py.",
        )
    return dict(
        page=page,
        box=box,
        review=src["review"],
        crop_sha256=sha,
        value=str(src["value"]),
        status="manual reading; crop identity only",
    )


def resolve(spec, folder):
    refs = {}

    @lru_cache(None)
    def table(path, enc, sep):
        with path.open(encoding=enc, newline="") as f:
            reader = csv.DictReader(f, delimiter=sep, strict=True)
            h = reader.fieldnames
            need(h and len(set(h)) == len(h) and all(h), f"invalid headers {path}")
            data = []
            for r in reader:
                need(
                    None not in r and None not in r.values(),
                    f"bad record {reader.line_num}",
                )
                data.append((reader.line_num, r))
        return data

    @lru_cache(None)
    def text(path, page, enc):
        if path.suffix.lower() == ".pdf":
            import fitz

            with fitz.open(path) as d:
                need(
                    type(page) == int and 1 <= page <= len(d),
                    "1-based PDF page required",
                )
                return d[page - 1].get_text()
        need(page is None, "page is for PDF only")
        return path.read_text(encoding=enc)

    @lru_cache(None)
    def sha(path):
        return digest(path)

    for key, q in spec.items():
        need(re.fullmatch(r"[\w.-]+", key), "use short fact identifiers")
        if "calc" in q:
            op, left, right, places = q["calc"]
            refs[key] = {"calc": q["calc"], **calc(op, refs[left], refs[right], places)}
            continue
        path = (Path(folder) / q["file"]).resolve()
        enc = q.get("encoding", "utf-8-sig")
        record = {"file": q["file"], "sha256": sha(path), "unit": q.get("unit", "")}
        if "sha256" in q:
            need(q["sha256"] == record["sha256"], f"{key}: source changed")
        if "box" in q:
            record.update(visual(path, q, key))
        elif "where" in q:
            sep = q.get("delimiter", "\t" if path.suffix.lower() == ".tsv" else ",")
            need(q["where"], "empty key")
            hits = [
                (i, r)
                for i, r in table(path, enc, sep)
                if all(r[k] == str(v) for k, v in q["where"].items())
            ]
            need(len(hits) == 1, f"{key}: expected one row, found {len(hits)}")
            line, row = hits[0]
            if "columns" in q:
                cols = q["columns"]
                need(
                    "column" not in q
                    and isinstance(cols, list)
                    and len(cols) >= 2
                    and len(set(cols)) == len(cols),
                    "provide distinct replicate columns",
                )
                raw_values = [row[c] for c in cols]
                op = q["stat"]
                need(op in ("mean", "sample_sd"), "use mean or sample_sd")
                with localcontext() as ctx:
                    ctx.prec = 60
                    xs = [num(x) for x in raw_values]
                    n = len(xs)
                    avg = sum(xs) / n
                    sd = (sum((x - avg) ** 2 for x in xs) / (n - 1)).sqrt()
                    v = str(avg if op == "mean" else sd)
                    record.update(
                        columns=cols, stat=op, inputs=raw_values, n=n, unrounded=v
                    )
                    if "places" in q:
                        places = q["places"]
                        need(
                            type(places) == int and 0 <= places <= 16,
                            "decimal places 0..16",
                        )
                        v = format(
                            num(v).quantize(
                                Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP
                            ),
                            "f",
                        )
            else:
                v = row[q["column"]]
                record["column"] = q["column"]
            if "unit_column" in q:
                u = row[q["unit_column"]]
                need(
                    u and (not record["unit"] or record["unit"] == u),
                    key + ": unit mismatch",
                )
                record["unit"] = u
            record.update(line_end=line, where=q["where"], value=v)
        else:
            quote = q["quote"]
            page = q.get("page")
            clean = lambda t: re.sub(r"\s+", " ", t).strip()
            content = clean(text(path, page, enc))
            need(
                clean(quote) and content.count(clean(quote)) == 1,
                key + ": need a unique literal excerpt",
            )
            v = str(q.get("value", quote))
            need(
                v.strip()
                and re.search(
                    r"(?<![0-9.+\-−])" + re.escape(v) + r"(?![0-9]|\.[0-9])", quote
                ),
                key + ": excerpt does not contain value",
            )
            numeric_excerpt(content, clean(quote), v, key)
            record.update(page=page, quote=quote, value=v)
        if "expect" in q:
            need(
                record["value"] == str(q["expect"]),
                key + ": value differs from reviewed source",
            )
        need(
            record["value"].strip(),
            key + ": empty value, handle missingness explicitly",
        )
        refs[key] = record
    return refs


TOKEN = re.compile(r"\{\{([\w.-]+)(?::(unit|raw))?\}\}")


def expand(x, refs):
    if isinstance(x, str):

        def sub(m):
            ref = refs[m[1]]
            return (
                ref.get("unrounded", ref["value"])
                if m[2] == "raw"
                else ref["unit" if m[2] else "value"]
            )

        return TOKEN.sub(sub, x)
    if isinstance(x, dict):
        return {k: expand(v, refs) for k, v in x.items()}
    if isinstance(x, list):
        return [expand(v, refs) for v in x]
    return x
