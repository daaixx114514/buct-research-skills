"""Inspect and apply an academic template, then read the saved package and real export."""

import sys, os, shutil, subprocess, tempfile, json, platform, re, io
from pathlib import Path
import fitz, pptx
from lxml import etree as E
from deck import digest
from rendercheck import check_page
from reading import readings
from claims import inspect_claims
from captions import audit_refs, figure_map
from evidence import trace_pages, enrich, reference_index
from quality import review_geometry, report_book


def canonical(value):
    return digest(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    )


from pptx import Presentation
from contract import load, save, inventory, validate
from deck import rect, render, pdfcheck
from layout import readmap, compile_plan, fit_image
from proof import identity, visible, check_chart, fingerprint, pack
from facts import expand, resolve, need
from slots import within


def audit(deck, plan):
    p = Presentation(deck)
    files = pack(deck.read_bytes())
    need(len(p.slides) == len(plan), "slide count differs")
    rows = []
    for s, pg in zip(p.slides, plan):
        i = pg["page"]
        visible(s)
        need(
            identity(s.slide_layout) == pg["identity"],
            f"page {i} master / layout / theme changed",
        )
        need(
            s.has_notes_slide and s.notes_slide.notes_text_frame.text == pg["notes"],
            f"page {i} notes changed",
        )
        ids = [o.shape_id for o in s.shapes]
        need(len(set(ids)) == len(ids), "duplicate shape id")
        for k, h in pg.get("protected", {}).items():
            sh = next(x for x in s.shapes if x.shape_id == k)
            need(
                digest(E.tostring(sh._element, method="c14n")) == h,
                f"page {i} protected shape {k} changed",
            )
        entries = []
        for part in pg["slots"]:
            v = part["spec"]
            kind = part["kind"]
            need(part["id"] in ids, "missing " + kind)
            sh = next(o for o in s.shapes if o.shape_id == part["id"])
            idx = sh.placeholder_format.idx if sh.is_placeholder else None
            need(idx == part["idx"], f"page {i} placeholder changed")
            r = rect(sh)
            need(
                None not in r
                and within(r, part["anchor"])
                and max(abs(x - y) for x, y in zip(r, part["box"])) < 0.002,
                "shape moved " + sh.name,
            )
            ent = dict(id=sh.shape_id, role=kind, idx=idx, box=r, anchor=part["anchor"])
            if "_companion" in v:
                ent["split_from"] = v["_companion"]
            if "_sub" in v:
                ent["subdivided"] = True
            if kind in ("title", "text"):
                need(sh.text == v["text"], f"page {i} wrong text")
                ent["text"] = sh.text
                if v.get("is_footer"):
                    ent["is_footer"] = True
            elif kind == "table":
                ent["cells"] = [[c.text for c in row.cells] for row in sh.table.rows]
                need(
                    [[c.text for c in row.cells] for row in sh.table.rows]
                    == [[str(x) for x in row] for row in v["cells"]],
                    "table mismatch",
                )
            elif kind == "chart":
                ent["data"] = check_chart(sh, v, files)
                if "binding" in v:
                    ent.update(binding=v["binding"], row_links=v["row_links"])
            else:
                from hashlib import sha256

                rid = sh._element.xpath(".//a:blip/@r:embed")[0]
                need(
                    sha256(s.part.related_part(rid).blob).hexdigest()
                    == v["image_hash"],
                    "wrong picture",
                )
                need(
                    not any(
                        int(t)
                        for q in sh._element.xpath(".//a:srcRect")
                        for t in q.attrib.values()
                    ),
                    "picture cropped",
                )
                ent["image"] = v
            entries.append(ent)
        rows.append(
            dict(
                page=i, layout=pg["layout"], inheritance=pg["identity"], objects=entries
            )
        )
    return rows


def inspect_pdf(deck, pdf, folder, rows, cfg):
    pdfcheck(deck, pdf, folder)
    p = Presentation(deck)
    clean = lambda x: re.sub(r"\s+", "", x.replace("\u00ad", "").replace("−", "-"))
    flags = []
    with fitz.open(pdf) as d:
        for i, (page, row, rep) in enumerate(
            zip(d, rows, load(folder / "render-review.json")["pages"]), 1
        ):
            issues = readings(cfg["pages"][i - 1], row)
            issues.extend(inspect_claims(cfg["pages"][i - 1], row))
            txt = clean(rep["text"])
            if (
                abs(page.rect.width - p.slide_width / 12700) > 0.8
                or abs(page.rect.height - p.slide_height / 12700) > 0.8
            ):
                issues.append("PDF page dimensions")
            if rep["replacement_char"]:
                issues.append("replacement character")
            if rep["missing_or_reflowed"]:
                issues.append("recheck text " + str(rep["missing_or_reflowed"])[:175])
            if any(
                w[0] < -1
                or w[1] < -1
                or w[2] > page.rect.width + 1
                or w[3] > page.rect.height + 1
                for w in page.get_text("words")
            ):
                issues.append("ink outside canvas")
            for obj in row["objects"]:
                if obj["role"] == "picture" and not page.get_image_info():
                    issues.append("missing image")
                for a in obj.get("data", {}).get("axes", []):
                    if a["unit"] and clean(a["unit"]) not in txt:
                        issues.append("unit absent from PDF " + a["unit"])
            policy = dict(
                cfg.get("policy", {}), **cfg["pages"][i - 1].get("policy", {})
            )
            check_page(page, p.slides[i - 1], row, issues, policy)
            review_geometry(
                page, p.slides[i - 1], row, cfg, cfg["pages"][i - 1], issues
            )
            row.update(fonts=rep["fonts"], images=rep["image_count"], warnings=issues)
            if issues:
                flags.append([i, issues])
    return flags


def scan(src):
    for f in sorted(src.rglob("*")):
        if f.suffix.lower() in (".csv", ".tsv") and f.stat().st_size < 10000:
            try:
                print(f.name, "physical line numbers, header included")
                for j, line in enumerate(
                    f.read_text(encoding="utf-8-sig").splitlines(), 1
                ):
                    print(j, line)
            except UnicodeDecodeError:
                print("check table encoding")
        if f.suffix.lower() == ".pptx":
            print(json.dumps(readmap(f), ensure_ascii=False))
    reference_index(src)
    for fname, refs in figure_map(src).items():
        print(
            fname,
            "caption candidates [figure, PDF page, nearby image index]:",
            [(e["figure"], e["page"], e["image_candidates"]) for e in refs][:100],
        )
    print(
        "Next: write plan JSON, then run adapt.py run INPUT PLAN OUTPUT. Slide and PDF pages start at 1. idx, master, layout and image start at 0."
    )


def output_contract(case, answer):
    c = case.get("output_contract", {})
    if not isinstance(c, dict):
        return
    keys = c.get("required_fields", c.get("required", []))
    if isinstance(keys, (list, dict)):
        for key in keys:
            if not isinstance(key, str):
                continue
            need(key in answer, "missing field " + key + "; add it under result")
            if (
                isinstance(keys, dict)
                and isinstance(keys[key], str)
                and keys[key]
                in ("string", "integer", "number", "boolean", "object", "array")
            ):
                validate(answer[key], dict(type=keys[key]), key)
    if c.get("type") == "object":
        validate(answer, c)


def run(src, recipe, out, op):
    src = src.resolve()
    out = out.resolve()
    need(
        src.is_dir() and not out.is_relative_to(src),
        "separate input and output folders",
    )
    out.mkdir(exist_ok=True, parents=True)
    raw = load(recipe)
    from intake import integrity

    issues = integrity(src / raw["template"])
    if issues:
        print(
            "Original template has structural issues:",
            issues[:8],
            ". Do not alter the original. A failed export may require a corrected template.",
        )

    case = load(src / "case.json") if (src / "case.json").exists() else {}
    refs = resolve(raw.get("facts", {}), src)
    if "build_script" in raw:
        b = Path(raw["build_script"])
        need(
            b.name == str(b) and b.suffix == ".py",
            "build_script must be a local Python filename next to plan",
        )
        script = recipe.resolve().parent / b
        need(script.is_file() and not script.is_symlink(), "missing build_script")
        content = script.read_text(encoding="utf-8-sig")
        need(len(content) < 500000, "build_script too large")
        sig = digest(content.encode("utf8"))
        need(raw.get("_script_sha256", sig) == sig, "calculation script changed")
        raw["_script_sha256"] = sig
    cfg = expand(raw, refs)
    enrich(src, cfg)
    if (
        case.get("layout_sequence")
        and isinstance(case["layout_sequence"], list)
        and all(isinstance(z, str) for z in case["layout_sequence"])
    ):
        need(
            len(case["layout_sequence"]) == len(cfg["pages"]),
            "layout_sequence count mismatch",
        )
        for page, required in zip(cfg["pages"], case["layout_sequence"]):
            page.setdefault("layout", required)
    if "slide_count" in case and type(case["slide_count"]) == int:
        cfg["count"] = case["slide_count"]
    if "time_limit_s" in case and type(case["time_limit_s"]) == int:
        cfg["budget_s"] = case["time_limit_s"]
    stem = cfg.get("stem", "talk")
    need(stem and Path(stem).name == stem, "invalid output basename")
    deck = out / (stem + ".pptx")
    pdf = deck.with_suffix(".pdf")
    log = out / "audit.json"
    pr = out / "previews"
    need(
        not recipe.resolve().is_relative_to(src) or recipe.name != "case.json",
        "choose a separate plan",
    )
    inputs = list(inventory(src))
    manifest = {e["path"]: e["sha256"] for e in inputs}
    if "_input_sha256" in raw:
        need(
            raw["_input_sha256"] == manifest,
            "source changed: recompute, re-check all linked conclusions, and regenerate the plan",
        )
    raw["_input_sha256"] = manifest
    with tempfile.TemporaryDirectory(dir=out) as d:
        candidate = Path(d) / deck.name
        plan = compile_plan(src, cfg, candidate)
        if isinstance(case.get("layout_sequence"), list) and all(
            isinstance(z, str) for z in case["layout_sequence"]
        ):
            need(
                [q["layout"] for q in plan] == case["layout_sequence"],
                "wrong layout sequence",
            )
        if op == "check":
            rows = audit(candidate, plan)
            trace_pages(src, cfg, rows, manifest)
            audit_refs(src, cfg, rows)
            for pg, row in zip(cfg["pages"], rows):
                messages = (
                    readings(pg, row)
                    + inspect_claims(pg, row)
                    + row.get("reference_warnings", [])
                )
                if messages:
                    print("Before export inspect page", row["page"], messages[:5])
            print(
                "Checked without export:",
                [(row["page"], row["layout"], row["source_check"]) for row in rows],
            )
            return
        if op == "run":
            rows = audit(candidate, plan)
            trace_pages(src, cfg, rows, manifest)
            audit_refs(src, cfg, rows)
            if pdf.exists() or deck.exists():
                need(deck.exists(), "untracked PDF; use a fresh directory")
                prior = load(log) if log.exists() else {}
                need(
                    not deck.exists() or prior.get("deck_sha256") == fingerprint(deck),
                    "untracked PPTX; preserve and use a fresh directory",
                )
                need(
                    not pdf.exists() or prior.get("pdf_sha256") == fingerprint(pdf),
                    "untracked PDF; preserve and use a fresh directory",
                )
            if deck.exists():
                backups = out / "history"
                backups.mkdir(exist_ok=True)
                backup = backups / prior["deck_sha256"]
                backup.mkdir(exist_ok=True)
                for item in (
                    deck,
                    pdf,
                    log,
                    out / "result.json",
                    out / "plan.json",
                    out / "evidence.json",
                ):
                    if item.exists():
                        shutil.copyfile(item, backup / item.name)
            if "build_script" in raw and script.resolve() != (out / b).resolve():
                need(
                    not (out / b).exists()
                    or (out / b).read_text(encoding="utf-8-sig") == content
                    or (log.exists() and load(log).get("build_script") == b.name),
                    "use a fresh directory for new script",
                )
                if (out / b).exists() and deck.exists():
                    shutil.copyfile(out / b, backup / b)
                shutil.copyfile(script, out / b)
            os.replace(candidate, deck)
            save(out / "plan.json", raw)
            # A stale export must not look like the new deck if export fails.
            if pdf.exists():
                if not (out / "history" / prior["deck_sha256"] / pdf.name).is_file():
                    raise ValueError("missing backup, preserve previous PDF")
                os.replace(pdf, Path(d) / "previous.pdf")
            (out / "replay.txt").write_text(
                "Use the same input folder and skill version. Run in a fresh output directory.\npython -B /skills/weekly-skill/adapt.py run INPUT plan.json NEW_OUTPUT\nCheck the PDF and the contract before using the new result.\n",
                encoding="utf8",
            )
        else:
            past = load(log)
            need(inputs == past["inputs"], "input changed; recompute dependent claims")
            rows = audit(deck, plan)
            need(
                past["deck_sha256"] == fingerprint(deck),
                "PPTX differs from verified edition",
            )
            need(past["plan_sha256"] == canonical(raw), "plan changed")
            if op == "verify":
                need(
                    fingerprint(pdf) == past.get("pdf_sha256"),
                    "PDF replaced or not rendered",
                )
    if op != "run":
        trace_pages(src, cfg, rows, manifest)
        audit_refs(src, cfg, rows)
    report = dict(
        inputs=inputs,
        deck_sha256=fingerprint(deck),
        plan_sha256=canonical(raw),
        build_script=raw.get("build_script"),
        input_template_warnings=issues,
        facts=refs,
        pages=rows,
        versions=dict(
            python=platform.python_version(),
            pptx=pptx.__version__,
            pymupdf=fitz.VersionBind,
        ),
    )

    def publish(issues, rendered=False):
        report["issues"] = issues
        pages = []
        for pg, row in zip(plan, rows):
            check = "母版、版式、主题和对象回读一致。"
            if rendered:
                check += "PDF 已逐页回读。" + (
                    "需复核 " + str(row["warnings"])
                    if row.get("warnings")
                    else "自动检查未发现缺文或缺图。"
                )
            else:
                check += "待实际导出复核。"
            if row.get("review"):
                check += "建议目检 " + str(row["review"][:5])
            pages.append(
                dict(
                    page=pg["page"],
                    layout=pg["layout"],
                    source=pg["source"],
                    claim=pg["claim"],
                    seconds=pg["seconds"],
                    check=check,
                )
            )
        result = dict(
            deck=deck.name,
            pdf=pdf.name if rendered else "",
            pages=pages,
            changes=cfg.get("changes", []),
            uncertainty=cfg.get("uncertainty", "请复核科学判断和放映效果。"),
        )
        if "case_id" in case:
            result["case_id"] = case["case_id"]
        required = case.get("output_contract", {})
        keys = (
            required.get("required_fields", required.get("required", []))
            if isinstance(required, dict)
            else []
        )
        if not isinstance(keys, (list, dict)):
            keys = []
        standard = dict(
            slide_count=len(pages),
            layout_sequence=[p["layout"] for p in pages],
            total_seconds=sum(p["seconds"] for p in pages),
            per_slide_sources=[
                dict(slide=p["page"], source=p["source"]) for p in pages
            ],
        )
        if (
            "duration_minutes" in case
            and case["duration_minutes"] * 60 == standard["total_seconds"]
        ):
            standard["duration_minutes"] = case["duration_minutes"]
        if "title" in case:
            standard["title"] = case["title"]
        for k, v in standard.items():
            if k in keys:
                result[k] = v
        result.update(cfg.get("result", {}))
        if not rendered and "pdf" in result:
            result["pdf"] = ""
        result["status"] = "partial" if issues else cfg.get("status", "completed")
        if "case_id" in case:
            need(result["case_id"] == case["case_id"], "case_id differs")
        if "fields" in cfg:
            result = {k: result[k] for k in cfg["fields"]}
        try:
            output_contract(case, result)
        except (ValueError, KeyError, TypeError) as e:
            if "status" in result:
                result["status"] = "partial"
            issues.append(str(e))
        report["result_sha256"] = canonical(result)
        report["pages"] = rows
        save(out / "evidence.json", report_book(cfg, rows))
        save(log, report)
        save(out / "result.json", result)

    if op == "run":
        publish(["render pending"])
        try:
            if os.environ.get("DECK_RENDER"):
                subprocess.run(
                    [sys.executable, "-B", os.environ["DECK_RENDER"]],
                    check=True,
                    timeout=125,
                )
                report["renderer"] = "provided export command"
            else:
                with tempfile.TemporaryDirectory(dir=out) as td:
                    render(deck, Path(td))
                    os.replace(Path(td) / pdf.name, pdf)
                report["renderer"] = "LibreOffice"
        except Exception as e:
            publish([str(e)])
            raise
    else:
        report["renderer"] = past["renderer"] if op == "verify" else "user supplied PDF"
    report["pdf_sha256"] = fingerprint(pdf)
    try:
        issues = inspect_pdf(deck, pdf, pr, rows, cfg)
    except Exception as e:
        if op != "verify":
            publish(["PDF check failed: " + str(e)])
        raise
    for row in rows:
        if row.get("review"):
            print("Inspect page", row["page"], row["review"][:8])
    if op == "verify":
        need(
            load(out / "evidence.json") == report_book(cfg, rows),
            "evidence index differs from this plan/export",
        )
        result = load(out / "result.json")
        output_contract(case, result)
        if "build_script" in raw:
            need(
                (out / b).is_file()
                and digest((out / b).read_text(encoding="utf-8-sig").encode("utf8"))
                == raw["_script_sha256"],
                "bundled script missing or different",
            )
        need(
            canonical(result) == past.get("result_sha256"),
            "result changed: review and regenerate from the plan",
        )
        need(not past.get("issues") and not issues, str(issues or past.get("issues")))
        print("Rechecked", len(rows), "pages, package, inputs, evidence and PDF.")
        return
    publish(issues, True)
    print(
        "Read-back:",
        [
            (
                row["page"],
                row["layout"],
                row["source_check"],
                row["talk"]["seconds"],
                len(row["warnings"]),
            )
            for row in rows
        ],
    )
    print("Result keys:", list(load(out / "result.json").keys()))
    print(
        "Read-back covers",
        sum(len(row["refs"]) for row in rows),
        "locators,",
        sum(x.get("checked_cells", 0) for row in rows for x in row["objects"]),
        "PDF table cells. Preview images: previews/slide-NN.png",
    )
    print(
        "Series backchecks:",
        [
            (
                r["page"],
                [(a["unit"], a["minimum"], a["maximum"]) for a in x["data"]["axes"]],
                [c[-1] for c in x["data"]["cells"] if c[1] in ("val", "yVal")][:15],
            )
            for r in rows
            for x in r["objects"]
            if "data" in x
        ],
    )
    print(
        deck.name,
        len(rows),
        "pages;",
        sum(p["seconds"] for p in plan),
        "seconds; see previews/render-review.json, audit.json and result.json. Issues:",
        issues,
    )
    if not issues:
        print(
            "Ready for final review. The PDF was read back. Check previews and compare against the brief, then verify once. No need for additional XML inspection."
        )
    if issues:
        print(
            "Correct the plan and rerun. For a directional image, put reading inside the image item; include its phrase in BOTH visible text and notes. PDF require_visible checks selectable text, not text drawn inside a bitmap."
        )
        sys.exit(2)


if __name__ == "__main__":
    op, *args = sys.argv[1:]
    if op == "start":
        from intake import brief

        brief(Path(args[0]), Path(args[1]))
    elif op == "image":
        from PIL import Image

        src, num, index, dst = args
        path = Path(dst)
        need(
            path.suffix.lower() == ".png" and path.resolve() != Path(src).resolve(),
            "output must be a new PNG",
        )
        path.parent.mkdir(exist_ok=True, parents=True)
        img, ratio = fit_image(
            Path(src).parent,
            {"file": Path(src).name, "page": int(num), "image": int(index)},
        )
        with Image.open(io.BytesIO(img)) as im:
            im.convert("RGB").save(path)
        print("Image", num, index, path, ratio)
    elif op == "scan":
        scan(Path(args[0]))
    elif op in ["run", "verify", "attach", "check"]:
        run(*map(Path, args), op)
    else:
        raise SystemExit("scan INPUT | run/verify/attach INPUT PLAN OUTPUT")
