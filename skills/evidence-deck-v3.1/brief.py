"""One small working inventory plus selective deck sampling; no edits or file export."""

import argparse
from pathlib import Path
from contract import load, save, inventory
from deck import inspect
from slide_text import slide_text
from pptx import Presentation


def outline(path):
    data = inspect(path)
    doc = Presentation(path)
    layouts = [
        dict(
            master=x["master"],
            layout=x["layout"],
            name=x["name"],
            slots=[(p.get("idx"), p["name"], p["inches"]) for p in x["placeholders"]],
        )
        for x in data["layouts"]
    ]
    pages = []
    for i, s in enumerate(doc.slides):
        source = data["slides"][i]
        pages.append(
            dict(
                page=i + 1,
                slide_id=s.slide_id,
                layout=source["layout"],
                reading=slide_text(s, i + 1),
                outside=source["outside"],
            )
        )
    return dict(
        file=path.name,
        sha256=data["sha256"],
        size_in=[round(x / 914400, 3) for x in data["dimensions_emu"]],
        layouts=layouts,
        pages=pages,
    )


def collect(src, dst):
    src, dst = Path(src).resolve(), Path(dst).resolve()
    if src == dst or src in dst.parents:
        raise ValueError("use a work directory separate from input")
    dst.mkdir(parents=True, exist_ok=True)
    if not src.is_dir():
        raise ValueError("missing input")
    files = list(inventory(src))
    case = src / "case.json"
    meta = load(case) if case.is_file() else {}
    caseinfo = {
        "case_id": meta.get("case_id"),
        "contract": meta.get("output_contract"),
        "keys": list(meta),
        "files": files,
        "decks": [],
    }
    for i, x in enumerate(files):
        f = src / x["path"]
        ext = f.suffix.lower()
        if ext == ".pptx":
            try:
                info = outline(f)
                name = f"deck-{i + 1}.json"
                save(dst / name, info)
                caseinfo["decks"].append(dict(file=x["path"], index=name))
                print(
                    x["path"],
                    "->",
                    name,
                    len(info["pages"]),
                    "pages",
                    len(info["layouts"]),
                    "layouts",
                )
            except Exception as e:
                x["inspect_failed"] = str(e)
                print(x["path"], "inspect failed", e)
        elif ext == ".pdf":
            try:
                import fitz, re

                with fitz.open(f) as d:
                    x["pages"] = len(d)
                    x["inspect_visual"] = [
                        j
                        for j, pg in enumerate(d, 1)
                        if len((s := pg.get_text()).strip()) < 64
                        or re.search(r"[\x00-\x08\x0b\x0e-\x1f\ufffd]", s)
                    ]
                print(
                    x["path"], x["pages"], "PDF pages, inspect visually", x["inspect_visual"][:12]
                )
            except Exception as e:
                x["inspect_failed"] = str(e)
                print(x["path"], "inspect failed", e)
        else:
            print(x["path"], x["bytes"])
    save(dst / "inventory.json", caseinfo)
    if case.is_file():
        print("Review case.json and original output_contract", str(caseinfo["case_id"]))
    return caseinfo


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("input", type=Path)
    a.add_argument("work", type=Path)
    opt = a.parse_args()
    collect(opt.input, opt.work)
