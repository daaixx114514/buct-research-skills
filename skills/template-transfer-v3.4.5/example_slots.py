from contract import load, save
from pathlib import Path
import sys

d = Path(sys.argv[1])
v = load(d / "plan.json")
v["min_pt"] = 14
a, b = v["pages"]
for p in [a, b]:
    for k in ["master", "layout"]:
        p.pop(k)
    p["slots"] = []
    for j, act in enumerate(p.pop("actions")):
        act.pop("idx", None)
        act.pop("box", None)
        role = ["title", "subtitle"][j] if p is a else ["title", "chart", "body"][j]
        if role == "body":
            act = {"op": "text", "text": act["text"], "pt": 16}
        p["slots"].append({"role": role, "action": act})
b["slots"][0]["action"].update(text="B exceeds A\nby 2\u00a0mV", pt=27)
b["allowed_layouts"] = ["Content with Caption"]
save(d / "roles.json", v)
