"""Source words, decimal calculations and reviewed readings linked to whole objects."""
import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP, localcontext
from string import Formatter


def require(test, message):
    if not test:
        raise ValueError(message)


def canonical(t):
    # Ignore layout whitespace but never join two numbers into a new number.
    t = unicodedata.normalize("NFC", str(t)).replace("\u00ad", "")
    t = re.sub(r"(?<=\d)\s+(?=[+\-−]?\d)", "\x1f", t)
    return re.sub(r"[^\S\x1f]+", "", t)


def contains(text, phrase):
    t, q = canonical(text), canonical(phrase)
    if not q:
        return False
    pre = r"(?<![0-9.−+-])" if q[0].isdigit() else ""
    post = r"(?![0-9]|\.[0-9])" if q[-1].isdigit() else ""
    return bool(re.search(pre + re.escape(q) + post, t))


def words(page, bid):
    return [{"word": w[4], "bbox": list(w[:4]), "line": w[6]}
            for w in page.get_text("words") if w[5] == bid]


def quantity(spec, refs, allowed):
    key, index, raw, unit = spec
    require(key in allowed, f"quantity needs local source {key}")
    candidates = refs[key]["words"]
    require(type(index) is int and 0 <= index < len(candidates), f"{key}: check word index {index}")
    token = candidates[index]
    # A value must comprise the whole numeric part of one source word.
    match = re.fullmatch(
        r"([+\-−]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))(%|‰)?[),.;]*", token["word"]
    )
    require(match and match[1] == raw and (not match[2] or match[2] == unit),
            f"{key}[{index}] source word {token['word']!r} differs from {raw} {unit}")
    require(contains(refs[key]["quote"], raw), f"{key}: {raw} outside excerpt")
    require(isinstance(unit, str) and unit.strip(), "use a unit or 1 for dimensionless")
    return {"source": key, "index": index, **token, "value": raw, "unit": unit}


def calculate(spec, quantities):
    op, left, right, places = spec
    require(left in quantities and right in quantities, "check operand names and order")
    a, b = quantities[left], quantities[right]
    require(a["unit"] == b["unit"], "incompatible input units")
    require(type(places) is int and 0 <= places <= 12, "decimal places must be 0..12")
    unit = a["unit"]
    with localcontext() as ctx:
        ctx.prec = 60
        x, y = (Decimal(item["value"].replace("−", "-")) for item in (a, b))
        if op == "diff":
            require(unit not in ("%", "‰"), "choose pp for percentage points")
            value = x - y
        elif op == "pp":
            require(unit == "%", "pp requires two percentages")
            unit, value = "pp", x - y
        elif op in ("ratio", "relative"):
            require(y != 0, "zero baseline")
            unit, value = ("1", x / y) if op == "ratio" else ("%", (x - y) * 100 / y)
        else:
            raise ValueError(f"unknown calculation {op}")
        rounded = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        value_text = format(rounded.copy_abs() if rounded == 0 else rounded, "f")
    return dict(operation=op, left=left, right=right, places=places,
                unrounded=str(value), value=value_text, unit=unit)


def check_slide(p, refs, objects, tables, title, notes):
    """Rebuild expected readings before comparing with editable content, never from the output."""
    proof = p.get("proof", {})
    require(not (set(proof) - {"data", "derive", "readings", "bind"}), "unknown proof field")
    quantities, readings, checks = {}, {}, []
    for name, spec in proof.get("data", {}).items():
        quantities[name] = quantity(spec, refs, p["refs"])
    for name, spec in proof.get("derive", {}).items():
        require(name not in quantities, "duplicate quantity " + name)
        quantities[name] = calculate(spec, quantities)
    for name, spec in proof.get("readings", {}).items():
        key, meaning, basis = spec
        require(name not in quantities and key in p["refs"] and meaning.strip() and basis.strip(),
                f"invalid reading {name}")
        readings[name] = dict(source=key, value=meaning, basis=basis, method="author interpretation")
    values = {**quantities, **readings}
    used, targets = set(), set()

    def text_at(key):
        if key == "@title":
            return title.text
        if key == "@notes":
            return notes
        if key.startswith("@cell/"):
            loc = key.split("/")[1:]
            require(len(loc) == 3 and all(x.isdecimal() for x in loc), "use @cell/table/row/column")
            k, i, j = map(int, loc)
            require(k < len(tables) and i < len(tables[k].rows) and j < len(tables[k].columns),
                    f"invalid cell {key}")
            return tables[k].cell(i, j).text
        matches = [obj for obj in objects if obj.name == key and obj.has_text_frame]
        require(len(matches) == 1, f"missing or ambiguous text object {key}")
        return matches[0].text

    for target, template in proof.get("bind", {}).items():
        pieces, names = [], []
        for literal, field, fmt, conv in Formatter().parse(template):
            pieces.append(literal)
            if field is not None:
                require(field in values and not fmt and not conv, f"unknown field or format {field}")
                names.append(field)
                pieces.append(values[field]["value"])
        expected = "".join(pieces)
        actual = text_at(target)
        require(canonical(actual) == canonical(expected),
                f"binding {target}: expected {expected!r}, got {actual!r}")
        checks.append(dict(target=target, expected=expected, fields=names))
        targets.add(target)
        used.update(names)
    for name in reversed(list(quantities)):
        v = quantities[name]
        if name in used and "operation" in v:
            used.update((v["left"], v["right"]))
    require(not (values.keys() - used), f"unbound fields {sorted(values.keys() - used)}")

    # A reviewed plan also protects statements without special arithmetic or figure rules.
    matched = 0
    for item in p.get("objects", []):
        name = item.get("name")
        if item["type"] == "text" and name and name not in targets:
            require(canonical(text_at(name)) == canonical(item["text"]), f"text changed in {name}")
            matched += 1
        elif item["type"] == "table":
            hits = [o for o in objects if o.has_table and o.name == name] if name else []
            if not name:
                continue
            require(len(hits) == 1, f"missing or ambiguous table {name}")
            rows = [[canonical(c.text) for c in r.cells] for r in hits[0].table.rows]
            require(rows == [[canonical(c) for c in r] for r in item["rows"]], f"table changed in {name}")
            matched += 1
    if p.get("notes") and "@notes" not in targets:
        require(canonical(notes) == canonical(p["notes"]), "notes changed from plan")
    return dict(quantities=quantities, readings=readings, bindings=checks, matched_objects=matched)


def boxes(slide, proof):
    """Top-level measurements only. A group's internal coordinates need its transform."""
    shapes = list(slide.shapes)
    tables = [o for o in shapes if o.has_table]
    for b in proof["bindings"]:
        target = b["target"]
        if target == "@notes":
            continue
        if target.startswith("@cell/"):
            if any(hasattr(o, "shapes") for o in shapes):
                continue
            k, row, col = map(int, target.split("/")[1:])
            t = tables[k]
            rows, columns = list(t.table.rows), list(t.table.columns)
            x = t.left + sum(c.width for c in columns[:col])
            y = t.top + sum(r.height for r in rows[:row])
            size = [x, y, columns[col].width, rows[row].height]
        else:
            shape = (slide.shapes.title if target == "@title"
                     else next((o for o in shapes if o.name == target and o.has_text_frame), None))
            if shape is None:
                continue
            size = [shape.left, shape.top, shape.width, shape.height]
        if None not in size:
            b["box_emu"] = size


def compare_render(page, slide, size, warnings):
    """Flag a stale/misplaced value even if the same text occurs elsewhere on the page."""
    targets = [b for b in slide["proof"]["bindings"] if "box_emu" in b]
    if not targets:
        return
    chars = []
    for block in page.get_text("rawdict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    a, b, c, d = ch["bbox"]
                    chars.append(((a+c)/2, (b+d)/2, ch["c"]))
    sx = page.rect.width / size[0]
    sy = page.rect.height / size[1]
    for entry in targets:
        x, y, w, h = entry["box_emu"]
        text = "".join(ch for a, b, ch in chars
                       if x*sx-1 <= a <= (x+w)*sx+1 and y*sy-1 <= b <= (y+h)*sy+1)
        rendered = canonical(text)
        match = rendered == canonical(entry["expected"])
        entry.update(rendered=text, render_matches=match)
        if not match:
            warnings.append(f"PDF p.{page.number+1}: inspect bound text {entry['target']} in its region")
