"""Fault injection on the same fixed small table. Optional argument: another version's scripts dir."""
import sys, tempfile, json, time
from pathlib import Path
if len(sys.argv)>1:sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import audit as a
import pandas as pd

def run(root):
    src=root/"input";src.mkdir()
    a.save(src/"case.json",{"case_id":"synthetic-regression"})
    groups=["A"]*4+["B"]*3
    original=pd.DataFrame({"id":[f"{j:02}" for j in range(7)],"g":groups,"x":["1","1","2","3","4","5","7"]})
    d=original.astype({"x":float})
    stats=a.summarize(d,["g"],["x"])
    assert a.check_summary(d,["g"],["x"],stats)["match"]
    found={}
    for k in ("n","mean","maximum","sd","median","q1","q3"):
        other=stats.copy();other.loc[0,k]=99
        found[k]=not a.check_summary(d,["g"],["x"],other)["match"]
    found["lost_group"]=not a.check_summary(d,["g"],["x"],stats.iloc[:1])["match"]
    def trial(name):
        r=a.Run(src,root/name,__file__);x=r.begin(original,"fixture")
        r.numeric(x,"x")
        if name=="unlogged":x.loc[x._rid==3,"x"]=200.
        if name=="logged":x=r.edit(x,x._rid==3,"x",200.,"test-only known change")
        r.clean(x)
    trial("control");trial("logged")
    try:trial("unlogged")
    except ValueError as e:
        if "Unlogged" not in str(e):raise
        found["unlogged"]=True
    else:found["unlogged"]=False
    return dict(version=a.VERSION,detected=sum(found.values()),tests=len(found),per_fault=found,clean_controls_passed=2)
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as t:result=run(Path(t))
    print(json.dumps(result))
    if len(sys.argv)==1 and result["detected"]!=result["tests"]:sys.exit(1)
