"""Edit only specified OOXML parts, including the live cells behind native chart points."""

import io, re, posixpath
from collections import Counter
from zipfile import ZipFile
from urllib.parse import unquote
from lxml import etree as ET
from facts import need, num

NS = {
    k: "http://schemas.openxmlformats.org/" + v
    for k, v in {
        "p": "presentationml/2006/main",
        "a": "drawingml/2006/main",
        "c": "drawingml/2006/chart",
        "r": "officeDocument/2006/relationships",
        "s": "spreadsheetml/2006/main",
    }.items()
}
RID = "{" + NS["r"] + "}id"


def children(root, x):
    return root.xpath(x, namespaces=NS)


def one(root, x):
    matches = children(root, x)
    need(len(matches) == 1, f"expected one {x}, got {len(matches)}")
    return matches[0]


def choose(arr, i):
    need(type(i) == int and 0 <= i < len(arr), f"index {i} out of bounds")
    return arr[i]


def readxml(blob):
    return ET.fromstring(blob, ET.XMLParser(resolve_entities=False, no_network=True))


def xml(node):
    return ET.tostring(node, encoding="UTF-8", xml_declaration=True, standalone=True)


def pack(src):
    with ZipFile(io.BytesIO(src)) as z:
        need(
            len(z.namelist()) == len(set(z.namelist())) and not z.testzip(),
            "bad ZIP or duplicate entries",
        )
        need(
            not any(n.lower().startswith("_xmlsignatures/") for n in z.namelist()),
            "signed package, cannot preserve signature",
        )
        return {k: z.read(k) for k in z.namelist()}


def encode(src, parts):
    sink = io.BytesIO()
    with ZipFile(io.BytesIO(src)) as old, ZipFile(sink, "w") as new:
        for info in old.infolist():
            new.writestr(info, parts[info.filename])
    return sink.getvalue()


def target(k, t):
    return posixpath.normpath(posixpath.join(posixpath.dirname(k), unquote(t))).lstrip(
        "/"
    )


def rels(data, k):
    root = posixpath.join(
        posixpath.dirname(k), "_rels", posixpath.basename(k) + ".rels"
    )
    return {
        item.get("Id"): target(k, item.get("Target"))
        for item in readxml(data[root])
        if item.get("TargetMode") != "External"
    }


def refs(data):
    count = Counter()
    for f, blob in data.items():
        if f.endswith(".rels"):
            owner = f.replace("_rels/", "")[:-5]
            for node in readxml(blob):
                if node.get("TargetMode") != "External":
                    count[target(owner, node.get("Target"))] += 1
    return count


def shape(tree, ident):
    el = one(tree, f".//p:cNvPr[@id='{int(ident)}']")
    return el.getparent().getparent()


def body(tree, op):
    if op.get("notes"):
        return one(tree, ".//p:sp[p:nvSpPr/p:nvPr/p:ph[@type='body']]/p:txBody")
    node = shape(tree, op["id"])
    if "cell" in op:
        row, col = op["cell"]
        tr = choose(children(node, ".//a:tbl/a:tr"), row)
        return one(choose(children(tr, "./a:tc"), col), "./a:txBody")
    return one(node, "./p:txBody")


def substitute(tree, op):
    src, dst = op["before"], op["after"]
    need(
        isinstance(src, str)
        and isinstance(dst, str)
        and src
        and src != dst
        and not any(c in dst for c in "\r\n\t"),
        "provide a nonempty anchor and changed single-line value",
    )
    hits = []
    for i, p in enumerate(children(body(tree, op), "./a:p"), 1):
        if op.get("paragraph", i) != i:
            continue
        runs = children(p, "./a:r/a:t")
        text = "".join(r.text or "" for r in runs)
        if src in text:
            need(
                text.count(src) == 1 and not children(p, "./a:br|./a:fld"),
                "ambiguous, break or field",
            )
            hits.append((i, runs, text))
    need(len(hits) == 1, "specify a unique old string and paragraph")
    i, runs, old = hits[0]
    start = old.index(src)
    stop = start + len(src)
    lo = 0
    slots = []
    for run in runs:
        s = run.text or ""
        hi = lo + len(s)
        if hi > start and lo < stop and hi > lo:
            slots.append((run, max(0, start - lo), min(hi, stop) - lo))
        lo = hi
    chunks = op.get("runs", [dst])
    need(
        len(slots) == len(chunks) and "".join(chunks) == dst,
        "split replacement across original runs explicitly via runs",
    )
    for (node, a, b), t in zip(slots, chunks):
        node.text = node.text[:a] + t + node.text[b:]
    if "rgb" in op:
        old_rgb, new_rgb = op["rgb"]
        need(
            all(re.fullmatch(r"[0-9A-Fa-f]{6}", x) for x in [old_rgb, new_rgb]),
            "use six-digit RGB",
        )
        need(
            len(slots) == 1 and slots[0][1] == 0 and slots[0][2] == len(src),
            "color edits require a whole run",
        )
        t = slots[0][0]
        need(t.text == dst, "color edit would affect unselected text")
        color = one(t.getparent(), "./a:rPr/a:solidFill/a:srgbClr")
        need(
            color.get("val").upper() == old_rgb.upper() and not len(color),
            "check old RGB and transformations",
        )
        color.set("val", new_rgb.upper())
    new = "".join(r.text or "" for r in runs)
    need(new == old[:start] + dst + old[stop:], "failed to preserve surrounding text")
    return dict(paragraph=i, before=old, after=new)


def colnum(s):
    n = 0
    for c in s:
        n = 26 * n + ord(c) - 64
    return n


def colname(n):
    s = ""
    while n:
        n, j = divmod(n - 1, 26)
        s = chr(65 + j) + s
    return s


def address(formula, index):
    m = re.fullmatch(
        r"(?:'((?:[^']|'')+)'|([^'!\[\]]+))!\$?([A-Z]+)\$?([1-9]\d*)(?::\$?([A-Z]+)\$?([1-9]\d*))?",
        formula,
    )
    need(m, "requires direct cell range, got " + str(formula))
    sheet = (m[1] or m[2]).replace("''", "'")
    x, y = colnum(m[3]), int(m[4])
    x2, y2 = colnum(m[5] or m[3]), int(m[6] or m[4])
    need(
        (x == x2 or y == y2) and x2 >= x and y2 >= y and 0 <= index <= x2 - x + y2 - y,
        "chart reference not a forward one-dimensional range",
    )
    return sheet, colname(x + (index if x < x2 else 0)) + str(
        y + (index if y < y2 else 0)
    )


def sheet_path(book, sheet):
    w = "xl/workbook.xml"
    node = [
        x for x in children(readxml(book[w]), ".//s:sheet") if x.get("name") == sheet
    ]
    need(len(node) == 1, "worksheet absent")
    return rels(book, w)[node[0].get(RID)]


def series_data(tree):
    return children(tree, "./c:chart/c:plotArea/*/c:ser")


def numeric_equal(left, right):
    """Accept one last binary64 place in a nonzero finite numeric cache, never text."""
    import math

    a, b = num(left), num(right)
    if a == b:
        return True
    x, y = float(a), float(b)
    if (
        not (math.isfinite(x) and math.isfinite(y))
        or x == 0
        or y == 0
        or min(abs(x), abs(y)) < 2.2250738585072014e-308
    ):
        return False
    return abs(a - b) <= num(repr(min(math.ulp(x), math.ulp(y))))


ERROR_FIELDS = {
    axis + side.capitalize(): (axis, side)
    for axis in ("x", "y")
    for side in ("plus", "minus")
}


def paths(ser, field):
    if field in ERROR_FIELDS:
        axis, side = ERROR_FIELDS[field]
        return (
            "./c:errBars[c:errValType[@val='cust'] and (c:errDir[@val='"
            + axis
            + "']"
            + (" or not(c:errDir)" if axis == "y" else "")
            + ")]/c:"
            + side
        )
    need(
        field in ("val", "xVal", "yVal", "bubbleSize", "cat", "tx"),
        "unsupported channel",
    )
    return "./c:" + field


def point_nodes(ser, field):
    return children(ser, paths(ser, field) + "//c:pt")


def cell_info(book, ser, field, index, cache=None):
    need(
        (
            field in ("val", "xVal", "yVal", "bubbleSize", "cat", "tx")
            or field in ERROR_FIELDS
        )
        and type(index) == int
        and index >= 0,
        "bad point",
    )
    xp = paths(ser, field)
    ref = one(ser, xp + "/c:numRef|" + xp + "/c:strRef")
    value = one(ref, f"./*/c:pt[@idx='{index}']/c:v")
    formula = one(ref, "./c:f").text
    sheet, addr = address(formula, index)
    if cache is None:
        cache = {}
    if sheet not in cache:
        part = sheet_path(book, sheet)
        tree = readxml(book[part])
        cells = children(tree, ".//s:sheetData/s:row/s:c")
        by_addr = {c.get("r"): c for c in cells}
        need(len(cells) == len(by_addr), "duplicate workbook cell")
        cache[sheet] = (part, tree, by_addr)
    part, tree, by_addr = cache[sheet]
    need(addr in by_addr, f"missing cell {sheet}!{addr}")
    cell = by_addr[addr]
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        got = "".join(t.text or "" for t in children(cell, "./s:is//s:t"))
    else:
        got = one(cell, "./s:v").text
        if kind == "s":
            if None not in cache:
                cache[None] = children(readxml(book["xl/sharedStrings.xml"]), "./s:si")
            item = choose(cache[None], int(got))
            got = "".join(t.text or "" for t in children(item, ".//s:t"))
    eq = (
        numeric_equal(got, value.text)
        if kind == "n" and field not in ("cat", "tx")
        else str(got) == value.text
    )
    need(
        eq,
        f"chart cache and workbook disagree at {sheet}!{addr}: {value.text} vs {got}",
    )
    return value, tree, cell, part, sheet, addr


def book_path(data, name, tree):
    return rels(data, name)[one(tree, "./c:externalData").get(RID)]


def change_point(data, slide, op, counts):
    s = readxml(data[slide])
    chart = one(shape(s, op["id"]), ".//c:chart")
    name = rels(data, slide)[chart.get(RID)]
    root = readxml(data[name])
    path = book_path(data, name, root)
    need(
        counts[name] == counts[path] == 1 and path.endswith(".xlsx"),
        "shared or non-XLSX backing store; handle explicitly",
    )
    series = series_data(root)
    ser = choose(series, op["series"])
    idx = op["point"]
    field = op.get("field", "val")
    need(
        field in ("val", "xVal", "yVal", "bubbleSize") or field in ERROR_FIELDS,
        "only quantitative points may be changed",
    )
    book = pack(data[path])
    v, tree, c, part, sheet, addr = cell_info(book, ser, field, idx)
    if "category" in op:
        cat = cell_info(book, ser, "cat", idx)[0].text
        need(cat == str(op["category"]), "category mismatch")
    if "series_name" in op:
        need(
            cell_info(book, ser, "tx", 0)[0].text == op["series_name"],
            "series name mismatch",
        )
    if "x" in op:
        need(
            numeric_equal(cell_info(book, ser, "xVal", idx)[0].text, op["x"]),
            "wrong abscissa",
        )
    bindings = 0
    targets = [(field, v)]
    pair = None
    if field in ERROR_FIELDS:
        axis, side = ERROR_FIELDS[field]
        pair = axis + ("Minus" if side == "plus" else "Plus")
        if point_nodes(ser, pair):
            counterpart = cell_info(book, ser, pair, idx)
            if counterpart[-2:] == (sheet, addr):
                need(
                    op.get("linked_sides") is True,
                    "both error bars use this cell; authorize linked_sides to change both",
                )
                targets.append((pair, counterpart[0]))
        if op.get("linked_sides"):
            need(len(targets) == 2, "separate error sources require separate edits")
        need(num(op["after"]) >= 0, "negative error length")
    else:
        need("linked_sides" not in op, "linked_sides only for error bars")
    for sr in series:
        for item in children(sr, ".//c:numRef|.//c:strRef"):
            formula = one(item, "./c:f").text
            for pt in children(item, "./*/c:pt"):
                if address(formula, int(pt.get("idx"))) == (sheet, addr):
                    bindings += 1
    need(
        bindings == len(targets),
        "cell reused by multiple series; update all bindings together",
    )
    need(
        c.get("t", "n") == "n" and not children(c, "./s:f"),
        "formula or nonnumeric source cell",
    )
    a, b = num(op["before"]), num(op["after"])
    need(
        all(numeric_equal(node.text, a) for _, node in targets) and a != b,
        "stale value or no change",
    )
    one(c, "./s:v").text = str(b)
    for _, node in targets:
        node.text = str(b)
    book[part] = xml(tree)
    data[path] = encode(data[path], book)
    data[name] = xml(root)
    # Resolve from the newly serialized bytes before committing the complete revision.
    for channel, _ in targets:
        v2 = cell_info(
            pack(data[path]),
            choose(series_data(readxml(data[name])), op["series"]),
            channel,
            idx,
        )[0]
        need(num(v2.text) == b, "edited point did not round-trip")
    return dict(
        chart=name,
        book=path,
        cell=sheet + "!" + addr,
        field=field,
        channels=[f for f, _ in targets],
        before=str(a),
        after=str(b),
    )
