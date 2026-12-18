"""Follow each native series back to its referenced worksheet cells. Fail closed."""

from native import (
    pack,
    readxml,
    book_path,
    cell_info,
    series_data,
    children,
    one,
    refs,
    numeric_equal,
)
from facts import need
from deck import xmlhash, themehash, rect
from pathlib import Path
import math, hashlib
from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE


def visible(s):
    need(
        s._element.get("show", "1").lower() not in ("false", "0", "off"), "hidden slide"
    )
    need(
        s._element.get("showMasterSp", "1").lower() not in ("false", "0", "off"),
        "master graphics suppressed",
    )
    for node in s._element.xpath(".//p:cNvPr"):
        need(
            node.get("hidden", "0").lower() not in ("1", "true", "on"),
            "hidden object " + node.get("name", ""),
        )


def check_chart(sh, spec, package):
    ch = sh.chart
    name = str(ch.part.partname).lstrip("/")
    tree = readxml(package[name])
    path = book_path(package, name, tree)
    counts = refs(package)
    need(
        counts[name] == 1 and counts[path] == 1 and path.endswith(".xlsx"),
        "shared or missing chart/workbook",
    )
    book = pack(package[path])
    series = series_data(tree)
    xy = "xy" in spec
    planned = spec.get("xy") or spec["series"]
    need(len(series) == len(planned) > 0, "wrong series count")
    need(
        ch.chart_type
        == getattr(
            XL_CHART_TYPE, spec.get("kind", "XY_SCATTER" if xy else "COLUMN_CLUSTERED")
        ),
        "chart type changed",
    )
    cache = {}
    cells = []
    ranges = {"val": [], "xVal": [], "yVal": []}
    for j, (ser, (key, data)) in enumerate(zip(series, planned.items())):
        need(int(one(ser, "./c:order").get("val")) == j, "series order")
        channels = {"tx": [key]}
        if xy:
            channels.update(xVal=[a for a, b in data], yVal=[b for a, b in data])
        else:
            channels.update(cat=spec["categories"], val=data)
        for field, expected in channels.items():
            pts = children(ser, f"./c:{field}//c:pt")
            n = int(one(ser, f"./c:{field}//c:ptCount").get("val"))
            need(
                n == len(expected) == len(pts)
                and sorted(int(t.get("idx")) for t in pts) == list(range(n)),
                "cache length or point indices",
            )
            for k, want in enumerate(expected):
                node, _, cell, _, sheet, addr = cell_info(book, ser, field, k, cache)
                need(
                    not children(cell, "./s:f"), "formula needs external recalculation"
                )
                if field in ranges:
                    need(
                        cell.get("t", "n") == "n" and numeric_equal(node.text, want),
                        f"wrong value {sheet}!{addr}",
                    )
                    ranges[field].append(float(node.text))
                else:
                    need(node.text == str(want), "category or name changed")
                cells.append([j, field, k, sheet, addr, node.text])
    axes = []
    for ax, unit, nums in [
        (ch.value_axis, "unit", ranges["yVal"] if xy else ranges["val"]),
        (ch.category_axis, "x_unit", ranges["xVal"]),
    ]:
        got = ax.axis_title.text_frame.text if ax.has_title else ""
        need(got == spec.get(unit, ""), "axis title/unit changed: " + got)
        need(ax.visible, "axis hidden")
        if nums:
            lo, hi = ax.minimum_scale, ax.maximum_scale
            need(lo is None or lo <= min(nums), "axis clips minimum")
            need(hi is None or hi >= max(nums), "axis clips maximum")
            if unit == "unit" and "min" in spec:
                need(lo == spec["min"], "baseline changed")
            if unit == "unit" and "max" in spec:
                need(hi == spec["max"], "upper limit changed")
            axes.append(dict(unit=got, minimum=lo, maximum=hi))
    need(
        not children(
            tree, './/c:dispUnits|.//c:logBase|.//c:orientation[@val="maxMin"]'
        ),
        "unexpected axis scaling",
    )
    if spec.get("signed_label_guard"):
        from pptx.enum.chart import XL_TICK_LABEL_POSITION

        need(
            ch.category_axis.tick_label_position == XL_TICK_LABEL_POSITION.LOW,
            "labels on zero baseline risk covering negative bars",
        )
        need(
            all(not s.invert_if_negative for s in ch.series),
            "negative bars may become invisible",
        )
    return dict(chart=name, workbook=path, axes=axes, cells=cells)


def identity(layout):
    master = layout.slide_master
    return dict(
        master=xmlhash(master.part),
        layout=xmlhash(layout.part),
        themes=themehash(master),
    )


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
