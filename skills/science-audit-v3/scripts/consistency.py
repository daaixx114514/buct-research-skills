"""Cross-artifact fault experiment. Optional argument points at an older Study scripts directory."""
from pathlib import Path
import sys,tempfile,json,shutil,inspect
if len(sys.argv)>1:sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from study import Study
from audit import save
import pandas as pd

def run(root,mode):
    src=root/mode/"in"
    src.mkdir(parents=True)
    save(src/"case.json",dict(case_id="check",output_contract=["case_id","mean"]))
    (src/"a.csv").write_text("arm,x,y\nA,1,1.250\nA,2,1.525\nB,3,10\nB,4,12\n",encoding="utf8")
    s=Study(src,root/mode/"out",__file__,"Demonstration")
    d=s.clean(s.prepare(s.load("a.csv"),["x","y"]))
    s.summary("stats",d,["arm"],["x","y"])
    v=s.claim("mu","stats",{"metric":"y","arm":"A"},"mean","mg")
    assert abs(v-1.3875)<1e-10
    if hasattr(s,"say"):
        text=s.say("Average {mu:.3f} mg.")
        if text!="Average 1.388 mg.":raise AssertionError(text)
    else:text=f"Average {v:.3f} mg."
    p=d.copy()
    if mode=="shuffle":p=p.iloc[::-1]
    if mode=="swapped groups":p["arm"]=["B","A","A","B"]
    if mode=="changed y":p.loc[0,"y"]=12.5
    if mode=="swapped x":p["x"]=p.x.iloc[::-1].tolist()
    if mode=="dropped point":p=p.iloc[:-1]
    if mode=="repeated ID":p.loc[0,"_rid"]=p.loc[1,"_rid"]
    kw={"reference":"stats"} if "reference" in inspect.signature(s.plot).parameters else {}
    s.plot("fig",p,["arm"],"y","x",**kw)
    if mode=="stale PNG":
        from matplotlib import pyplot as plt
        fig,ax=plt.subplots();ax.plot([0,1],[1,0]);fig.savefig(s.out/"fig.png");plt.close(fig)
    if mode=="changed SVG":
        p=s.out/"fig.svg"
        p.write_text(p.read_text("utf8").replace("</svg>",'<text x="10" y="10">unrelated</text></svg>'),encoding="utf8")
    if mode=="stale report":text="Average 20.000 mg."
    s.deliver({"mean":v if mode!="changed JSON" else 999},["mean"],text,["Offline example."],links={"mean":"mu"})

if __name__=="__main__":
    caught=[]
    cases=["swapped groups","changed y","swapped x","dropped point","repeated ID","stale PNG","changed SVG","stale report","changed JSON"]
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        run(root,"control");run(root,"shuffle")
        for fault in cases:
            try:run(root,fault)
            except ValueError as e:
                if not any(why in str(e) for why in ("Plot input mismatch","requires unique observation","Figure or plotting data changed","Report lacks verified statement","Contract value disconnected")):raise
                caught.append(fault)
    print(json.dumps(dict(detected=len(caught),total=len(cases),controls=2,detected_cases=caught)))
    if len(sys.argv)==1 and len(caught)!=len(cases):raise SystemExit(1)
