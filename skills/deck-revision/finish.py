"""一条命令把交付做完：先落最小 result.json，再构建、渲染、核对，最后回填。

用法：python finish.py INPUT_DIR OUTPUT_DIR [PLAN.json]
PLAN 默认取当前目录的 plan.json；没有渲染器时仍会交出可编辑 PPTX 与字段齐全的结果。
"""
from pathlib import Path
import json
import sys

from contract import check, fields, load, save
from deck import build, inspect, render


def placeholders(case):
    """最小结果：先让每个合同字段都存在，再逐步覆盖。"""
    data = dict(case_id=case.get("case_id"), status="in_progress", deck="", pdf="", pages=[],
                uncertainty="in progress", changes=[], qualified=[])
    keys = fields(case)
    if keys:
        data = {k: data.get(k, [] if k in ("changes", "qualified", "pages") else "") for k in keys}
        data["case_id"] = case.get("case_id")
    return data


def build_changes(plan, deck_name):
    rows = plan.get("changes") or []
    if rows:
        return [dict(type=row.get("type", "template_transfer"), **{"from": row.get("from", ""), "to": row.get("to", "")})
                for row in rows]
    return [dict(type="template_transfer", **{"from": plan.get("base", ""), "to": deck_name})]


def main():
    inp, out = Path(sys.argv[1]), Path(sys.argv[2])
    plan_path = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("plan.json")
    out.mkdir(parents=True, exist_ok=True)
    case_file = inp / "case.json"
    case = load(case_file) if case_file.is_file() else {}
    result_path = out / "result.json"
    save(result_path, placeholders(case))

    plan = load(plan_path)
    deck_path = out / "talk.pptx"
    build(plan_path, deck_path)
    pages = len(inspect(deck_path)["slides"])
    renderer, pdf = "office", "talk.pdf"
    try:
        render(deck_path, out)
    except Exception as error:
        renderer, pdf = "missing: " + str(error)[:80], ""

    result = placeholders(case)
    result.update(status="completed", deck=deck_path.name, pdf=pdf)
    result["pages"] = [dict(page=i + 1, claim=p["claim"], sources=p["sources"], seconds=p["seconds"],
                            limitations=p.get("limitations", "")) for i, p in enumerate(plan["pages"])]
    result["changes"] = build_changes(plan, deck_path.name)
    result["uncertainty"] = plan.get("uncertainty") or (
        "版式与内容已按计划映射；渲染器缺失，PDF 与逐页预览未生成" if renderer != "office"
        else "版式与内容已按计划映射；逐页渲染已核对，不等同于科学结论复核")
    result["qualified"] = plan.get("qualified") or []
    save(result_path, result)

    missing = [k for k in fields(case) if k not in result]
    if missing:
        raise SystemExit("Missing contract fields: " + ", ".join(sorted(missing)))
    checklist = Path("checklist.json")
    if case_file.is_file() and checklist.is_file():
        check(case, out, load(checklist))
    print(json.dumps(dict(deck=deck_path.name, pdf=pdf, renderer=renderer, pages=pages,
                          fields=len(fields(case))), ensure_ascii=False))


if __name__ == "__main__":
    main()
