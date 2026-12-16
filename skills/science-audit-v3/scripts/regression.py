"""Compare the same public API on v1, v2 or v3. Run in separate Python processes."""
from pathlib import Path
import json,tempfile,sys
import pandas as pd
if len(sys.argv)>1:sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import audit as a

def checks(base):
    original=pd.DataFrame({"id":["01","02","03","04","05","06","07"],"arm":["A"]*4+["B"]*3,"x":["1","1","2","3","4","5","7"]})
    d=original.astype({"x":float})
    stats=a.summarize(d,["arm"],["x"])
    ok=lambda s:a.check_summary(d,["arm"],["x"],s)["match"]
    assert ok(stats)
    found={}
    for k in ("n","mean","maximum","sd","median","q1","q3"):
        bad=stats.copy();bad.loc[0,k]=99
        found[k]=not ok(bad)
    found["missing group"]=not ok(stats.iloc[:1])
    def trial(name):
        root=base/name
        src=root/"input";src.mkdir(parents=True)
        data=src/"lab.csv"
        original.to_csv(data,index=False)
        contract={"required_fields":["case_id","total"]} if name=="missing required field" else ["case_id","total"]
        a.save(src/"case.json",dict(case_id="offline",output_contract=contract))
        out=root/"out"
        s=a.Run(src,out,__file__)
        t=s.begin(a.read(s.snapshot("lab.csv")),"lab.csv")
        s.numeric(t,"x")
        if name=="unlogged edit":t.loc[t._rid==3,"x"]=200.
        if name=="documented correction":t=s.edit(t,t._rid==3,"x",200.,"documented synthetic correction")
        t=s.clean(t)
        s.table("group.csv",a.summarize(t,["arm"],["x"]))
        if name=="modified source":data.write_text("id,arm,x\n01,A,999\n",encoding="utf8")
        if name=="modified snapshot":(out/"raw/lab.csv").write_text("id,arm,x\n01,A,999\n",encoding="utf8")
        if name=="modified statistic file":(out/"group.csv").write_text("arm,mean\nA,999\n",encoding="utf8")
        result={"case_id":"offline","total":len(t)}
        if name.startswith("missing "):del result["total"]
        s.finish(result,["case_id"],["clean.csv","group.csv"])
    trial("control");trial("documented correction")
    for name in ["unlogged edit","modified source","modified snapshot","modified statistic file","missing field list","missing required field"]:
        try:trial(name)
        except ValueError as e:
            if not any(v in str(e) for v in ("Unlogged","Source drift","Table changed","Missing case fields")):raise
            found[name]=True
        else:found[name]=False
    return dict(version=a.VERSION,detected=sum(found.values()),total=len(found),controls=2,details=found)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as td:
        result=checks(Path(td))
        print(json.dumps(result))
        if len(sys.argv)==1 and result["detected"]!=result["total"]:raise SystemExit(1)
