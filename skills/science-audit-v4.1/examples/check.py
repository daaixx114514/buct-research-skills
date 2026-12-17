"""Synthetic negative controls only. Run with python -B examples/check.py."""
from pathlib import Path
import sys, tempfile, json, copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from proof import contrast,decision,exact,axis,check_case,cover,compare_sources,load,association
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt

def main():
    hits=[]
    def reject(name,fn):
        try:fn()
        except (ValueError,KeyError):hits.append(name);return
        raise AssertionError("accepted "+name)
    lines=[contrast("B","A",v,2,"mV") for v in (3,2,1)]
    assert ["高" in lines[0],"相同" in lines[1],"低" in lines[2]]==[True]*3
    assert "0.0000 " not in contrast("B","A",2.000001,2,"mV")
    assert decision(0.05)=="不能拒绝零假设" and decision(0.049)=="拒绝零假设"
    exact(3,12,.25)
    reject("halved p",lambda:exact(3,12,.125))
    reject("invalid count",lambda:exact(5,4,1.25))
    rows=[{"group":g,"var":x,"n":5,"mean":i*.25,"unit":"mV"} for g in ["A","B","C"] for i,x in enumerate("abcde")]
    def check(a):cover(a,rows,["group","var"],numeric=["n","mean"],text=["unit"])
    check(rows[::-1])
    reject("lost rows",lambda:check(rows[:1]))
    reject("duplicate row",lambda:check(rows+[rows[2]]))
    for key,val in [('mean',999),('n',6),('group','X'),('unit','V')]:
        reject("wrong "+key,lambda:check([{**rows[0],key:val}]+rows[1:]))
    x,y=compare_sources(rows+[rows[0]],rows+[{**rows[1],"mean":3}],["group","var","mean"])
    assert sum(x.values())==sum(y.values())==1 and ("A","a",0) in x and ("A","b",3) in y
    fig,ax=plt.subplots()
    ax.scatter([0,1],[1,3])
    ax.set_xticks([0,1],['A','B']);ax.set_ylabel("Response (mV)")
    axis(ax,xlabels=['A','B'],ylabel="Response (mV)",points=[(1,3),(0,1)])
    reject("reversed labels",lambda:axis(ax,xlabels=['B','A']))
    reject("wrong axis unit",lambda:axis(ax,ylabel="Response (V)"))
    reject("swapped measurements",lambda:axis(ax,points=[(1,1),(0,3)]))
    reject("missing point",lambda:axis(ax,points=[(0,1)]))
    plt.close(fig)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'case.json').write_text('{"case_id":"T","output_contract":["value"]}',encoding='utf8')
        result=p/'result.json'
        result.write_text('{"case_id":"T","value":2}',encoding="utf8")
        (p/'report.md').write_text(lines[0],encoding="utf8")
        check_case(p,p,sentences=[lines[0]])
        reject("reversed conclusion",lambda:check_case(p,p,sentences=[lines[2]]))
        reject("missing file",lambda:check_case(p,p,files=["absent.csv"]))
        for name,obj in [("case id",'{"case_id":0,"value":2}'),("omission",'{"case_id":"T"}'),
                         ("duplicate field",'{"case_id":"T","value":2,"value":1}'),
                         ("invalid number",'{"case_id":"T","value":NaN}')]:
            result.write_text(obj,encoding="utf8")
            reject(name,lambda:check_case(p,p))
        (p/'case.json').write_text('{"case_id":"T","output_contract":{"case_id":"value","main":{"estimate":"number"}}}',encoding='utf8')
        result.write_text('{"case_id":"T","main":{"estimate":2}}',encoding='utf8')
        check_case(p,p)
        for name,body in [("nested omission",{}),("object type",[])]:
            result.write_text(json.dumps({"case_id":"T","main":body}),encoding="utf8")
            reject(name,lambda:check_case(p,p))
    assert "正相关" in association(.4,.02) and "负相关" in association(-.4,.02)
    assert "证据不足" in association(-.4,.5)
    reject("impossible correlation",lambda:association(1.1,.05))
    fig,ax=plt.subplots(figsize=(6,4),layout="constrained")
    pts=[(0,0),(1,1)]
    ax.scatter([0,1],[0,1],label="measurements")
    ax.legend(loc="upper right")
    assert axis(ax,points=pts)=="moved"
    assert axis(ax,points=pts)=="clear"
    ax.set_xlim(-.2,.8)
    reject("clipped point",lambda:axis(ax,points=pts))
    plt.close(fig)
    print(json.dumps(dict(detected=len(hits),faults=hits),ensure_ascii=False))
if __name__=="__main__":main()
