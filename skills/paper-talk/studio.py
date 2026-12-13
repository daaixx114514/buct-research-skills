"""Small optional builder. Use real master layouts; drawing coordinates are points."""

import sys
from io import BytesIO
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt
from story import evidence, need, verify


def ink(s):
    return RGBColor.from_string(s.lstrip("#"))


def write(frame, t, a):
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    if a.get("tight", False):
        frame.margin_left = frame.margin_right = frame.margin_bottom = frame.margin_top = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, line in enumerate(str(t).split("\n")):
        p = frame.add_paragraph() if i else frame.paragraphs[0]
        p.space_after = p.space_before = Pt(0)
        p.alignment = getattr(PP_ALIGN, a.get("align", "LEFT"))
        r = p.add_run()
        r.text = line
        if "size" in a:
            r.font.size = Pt(a["size"])
        if "color" in a:
            r.font.color.rgb = ink(a["color"])
        if "bold" in a:
            r.font.bold = a["bold"]
        if "font" in a:
            r.font.name = a["font"]
            ea = OxmlElement("a:ea")
            ea.set("typeface", a["font"])
            r._r.get_or_add_rPr().append(ea)


def bounds(slide, spec):
    if "box" in spec:
        return [Pt(x) for x in spec["box"]]
    ph = slide.placeholders[spec["idx"]]
    return ph.left, ph.top, ph.width, ph.height


def compose(plan, out, name="talk.pptx"):
    need(Path(name).name == name and name.endswith(".pptx"), "Specify a PPTX filename")
    cfg, records = evidence(plan, out, True)
    src = plan.parent / cfg["template"]
    dest = out / name
    need(src.resolve() != dest.resolve(), "Keep template intact")
    deck = Presentation(src)
    if len(deck.slides):
        need(cfg.get("remove_examples") is True, "Review existing slides before removing examples")
        for x in list(deck.slides._sldIdLst):
            deck.part.drop_rel(x.rId)
            deck.slides._sldIdLst.remove(x)
    for j, p in enumerate(cfg["slides"], 1):
        master, layout = p["layout"]
        slide = deck.slides.add_slide(deck.slide_masters[master].slide_layouts[layout])
        ph = slide.shapes.title
        if ph is not None:
            write(ph.text_frame, p["title"], p.get("title_style", {}))
        elif "title_name" not in p:
            raise ValueError(f"Page {j} needs a title placeholder or named textbox")
        for a in p["objects"]:
            x, y, w, h = bounds(slide, a)
            kind = a["type"]
            if kind == "figure":
                key = a["id"]
                need(key in p["refs"], "Picture missing from evidence list")
                data = (out / "assets" / "figures" / (key + ".png")).read_bytes()
                with Image.open(BytesIO(data)) as im:
                    scale = min(w / im.width, h / im.height)
                    fw, fh = round(scale * im.width), round(scale * im.height)
                anchor = a.get("align", "CENTER")
                need(anchor in ("LEFT", "CENTER", "RIGHT"), "Unknown picture alignment")
                offset = {"LEFT": 0, "CENTER": (w-fw)//2, "RIGHT": w-fw}[anchor]
                shape = slide.shapes.add_picture(
                    BytesIO(data), x + offset, y + (h - fh) // 2, fw, fh
                )
                shape.name = key
                shape._element.nvPicPr.cNvPr.set(
                    "descr", records[key]["label"] + " · " + records[key]["kind"]
                )
            elif kind == "text":
                if "idx" in a:
                    shape = slide.placeholders[a["idx"]]
                else:
                    shape = slide.shapes.add_textbox(x, y, w, h)
                write(shape.text_frame, a["text"], a)
            elif kind == "table":
                cells = a["rows"]
                widths = a.get("widths", [1] * len(cells[0]))
                need(
                    widths and min(widths) > 0 and all(len(r) == len(widths) for r in cells),
                    "Ragged table",
                )
                shape = slide.shapes.add_table(len(cells), len(widths), x, y, w, h)
                table = shape.table
                for col, weight in zip(table.columns, widths):
                    col.width = round(w * weight / sum(widths))
                styles = a.get("cells", {})
                valid = {f"{r},{c}" for r in range(len(cells)) for c in range(len(widths))}
                need(styles.keys() <= valid, "Cell style outside table")
                for r, row in enumerate(cells):
                    for c, val in enumerate(row):
                        cell = table.cell(r, c)
                        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                        props = {**a, **(a.get("header", {}) if r == 0 else {})}
                        props.update(styles.get(f"{r},{c}", {}))
                        if "fill" in props:
                            cell.fill.solid()
                            cell.fill.fore_color.rgb = ink(props["fill"])
                        write(cell.text_frame, val, props)
            else:
                raise ValueError("Unknown object type " + kind)
            if "name" in a and kind != "figure":
                shape.name = a["name"]
        slide.notes_slide.notes_text_frame.text = p["notes"]
    deck.save(dest)
    return verify(plan, dest, out)


if __name__ == "__main__":
    compose(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
