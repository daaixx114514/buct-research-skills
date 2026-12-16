"""Executable example. Adapt to the given question and contract."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here if (here/"study.py").is_file() else
                    (here.parent/"scripts" if (here.parent/"scripts/study.py").is_file() else Path("/skills/weekly-skill/scripts"))))
from study import study, one, plain, read, ratio, finite

with study(__file__,"Concentration by arm",{"readout":"mg/L"}) as s:
    raw=s.load("input.csv")
    d=s.prepare(raw,{"readout":["NA"]},keys=["id"],drop_reason="case.json: retain first identical copy")
    if d.id.duplicated().any(): raise ValueError("conflicting IDs")
    d=s.clean(d)
    stats=s.summary("stats",d,["arm"],["readout"])
    a=s.claim("mean_A","stats",{"arm":"A","metric":"readout"},"mean","mg/L")
    b=s.claim("mean_B","stats",{"arm":"B","metric":"readout"},"mean","mg/L")
    fig=s.plot("concentration",d,["arm"],"readout",reference="stats")
    text=s.say("A averaged {mean_A:.2f} mg/L and B averaged {mean_B:.2f} mg/L. ")+f"Arm B minus A was {b-a:.3g} mg/L. The means use {int(stats.n.sum())} valid measurements."
    limits=["One small descriptive comparison. Missing measurements do not enter means or SD."]
    result=dict(status=s.status,groups=plain(stats),means={"A":a,"B":b},difference=b-a,
                sources=s.sources,uncertainty=limits+s.warnings,changes="changes.json",figure=fig)
    s.deliver(result,s.case["output_contract"]["required"],text,limits,links={"means.A":"mean_A","means.B":"mean_B"})
