"""Test one recipe against several physical layouts with known measurands. No external data."""
from pathlib import Path
import sys,json,tempfile,sqlite3,csv,math
from contextlib import closing
if len(sys.argv)>1:sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from study import Study,plain,ratio
from audit import save,verify
import pandas as pd

def evaluate(root,mode):
    source=root/mode/"src"
    source.mkdir(parents=True)
    save(source/"case.json",dict(case_id=mode,output_contract=["case_id","mean_A","n"]))
    rows=[["01","001","4","2"],["02","001","0","1"],["03","002","7","0"],["04","002","NA","2"]]
    cols=["id","lot","mass","volume"]
    if mode=="revised":rows[0][2]="12"
    if mode in ("reordered","translated","extra"):
        rows=[[r[j] for j in (1,3,2,0)] for r in reversed(rows)]
        cols=["lot","volume","mass","id"]
    if mode=="translated":cols=["批次","体积 mL","质量 mg","试样号"]
    if mode=="extra":cols.append("note");rows=[r+["monitor"] for r in rows]
    if mode=="wrong unit":cols[2]="质量 g"
    if mode=="ambiguous":cols.append("质量 mg");rows=[r+["99"] for r in rows]
    if mode=="unknown":cols[2]="MASS"
    if mode=="blank line":rows.insert(2,[])
    with (source/"input.csv").open("w",encoding="utf-8-sig",newline="") as fp:
        w=csv.writer(fp);w.writerow(cols);w.writerows(rows)
    with closing(sqlite3.connect(source/"keys.sqlite")) as db:
        db.execute("CREATE TABLE groups1(lot text, arm text)")
        db.executemany("INSERT INTO groups1 values (?,?)",[("001","A"),("002","B"),("003","C")])
        if mode=="duplicate key":db.execute("INSERT INTO groups1 values ('001','D')")
        db.commit()
    s=Study(source,root/mode/"out",__file__,"Synthetic layout test")
    aliases={"id":["试样号"],"lot":["批次"],"mass":["质量 mg"],"volume":["体积 mL"]}
    d=s.load("input.csv",**({"aliases":aliases} if hasattr(s,"align") else {}))
    d=s.clean(s.prepare(d,{"mass":["NA"],"volume":[""]},keys=["id"]))
    aux=s.sql("lookup","keys.sqlite","SELECT * FROM groups1 ORDER BY lot")
    d=s.enrich("joins",d,aux,"lot","lookup")
    x,bad=ratio(d.mass,d.volume)
    d=s.derive(d,"conc",x,"mass / volume, no zero denominator","mg/mL")
    s.frame("cohort",d,"all merged rows")
    t=s.summary("stats",d,["arm"],["conc"])
    v=s.claim("A","stats",{"arm":"A","metric":"conc"},"mean")
    result=dict(mean_A=v,n=int(t.n.sum()))
    s.deliver(result,["case_id","mean_A","n"],f"Mean of A = {v}",["Synthetic observations"],links={"mean_A":"A"})
    actual=json.loads((s.out/"result.json").read_text("utf8"))
    assert actual["n"]==2 and actual["mean_A"]==(3 if mode=="revised" else 1)
    assert int(bad.sum())==2 and set(d.id)=={"01","02","03","04"}
    assert s.results["joins"]["unused_keys"]==[{"lot":"003"}] and len(d)==4
    verify(s.out)

if __name__=="__main__":
    good=["original","reordered","translated","extra","revised","blank line"]
    reject=["ambiguous","wrong unit","unknown","duplicate key"]
    passed=[];fail={}
    with tempfile.TemporaryDirectory() as td:
        for m in good+reject:
            error=None
            try:evaluate(Path(td),m)
            except (ValueError,KeyError) as exc:error=str(exc)
            if (m in good and error is None) or (m in reject and error and any(s in error for s in ["Field dictionary mismatch","Unknown fields","lookup key"])):passed.append(m)
            else:fail[m]=error or "accepted ambiguous data"
    print(json.dumps(dict(passed=passed,fail=fail),ensure_ascii=False))
    if len(sys.argv)==1 and fail:raise SystemExit(1)
