"""Offline adversarial smoke tests. Generate all fixtures in a private temporary directory."""
import sys, json, sqlite3, tempfile
from pathlib import Path
from contextlib import closing
import pandas as pd
import numpy as np
from audit import Run, read, inspect, summarize, check_summary, compare, fences, ratio, verify, save

def fails(kind,func,*args):
    try: func(*args)
    except kind: return
    raise AssertionError("expected "+str(kind))

def main(root):
    src=root/"src"
    src.mkdir()
    save(src/"case.json",{"case_id":"synthetic"})
    p=src/"x.csv"
    for text in ("","a,b\n","a,a\n1,2\n","a,b\n1\n"):
        p.write_text(text,encoding="utf8")
        fails(ValueError,read,p)
    p.write_bytes(b"a,b\n1,\xff\n")
    fails(UnicodeDecodeError,read,p)
    p.write_text("id,g,x\n01,a,0\n02,a,2\n03,a,NA\n04,b,4\n05,c,NA\n",encoding="utf8")
    raw=read(p)
    assert raw.id[0]=="01"
    r=Run(src,root/"out",__file__)
    d=r.begin(raw,"x.csv")
    fails(KeyError,r.numeric,d,"unknown")
    r.numeric(d,"x",("NA",))
    r.clean(d)
    fails(ValueError,r.clean,d.iloc[:-1])
    stats=summarize(d,["g"],["x"])
    assert list(stats.n)==[2,1,0] and stats["mean"].iloc[0]==1 and pd.isna(stats.sd.iloc[1])
    assert check_summary(d,["g"],["x"],stats)["match"]
    broken=stats.copy()
    broken.loc[0,"n"]=3
    assert not check_summary(d,["g"],["x"],broken)["match"]
    assert not check_summary(d,["g"],["x"],stats.iloc[:2])["match"]
    print("Group A: valid mean 1, zero-imputed mean",round(d.x.iloc[:3].fillna(0).mean(),6))
    x=pd.DataFrame({"x":[1,1,2]})
    y=pd.DataFrame({"x":[1,2,2]})
    assert len(x)==len(y) and set(x.x)==set(y.x) and not compare(x,y,["x"])["match"]
    assert compare(x,x.iloc[::-1],["x"])["match"]
    print("Equal row counts and distinct sets, multiset difference caught")
    val,bad=ratio(pd.Series([3,0,1]),pd.Series([2,0,np.nan]))
    assert val[0]==1.5 and bad.tolist()==[False,True,True]
    assert fences(pd.DataFrame({"_rid":range(5),"x":[0,0,0,0,99]}),["x"])[0]["flagged"]==[4]
    with closing(sqlite3.connect(src/"source.db")) as db:
        raw.to_sql("measure",db,index=False)
    assert inspect(src)["source.db"]["schema"]["measure"]["n"]==5
    got=r.query("source.db","SELECT * FROM measure WHERE g=? ORDER BY id",("a",))
    assert compare(got,raw.iloc[:3],list(raw))["match"]
    fails(sqlite3.Error,r.query,"missing.db","SELECT 1",(),"absent")
    assert not (src/"missing.db").exists()
    fails(sqlite3.Error,r.query,"source.db","DELETE FROM measure",(),"readonly")
    assert inspect(src)["source.db"]["schema"]["measure"]["n"]==5
    fails(ValueError,r.finish,{"case_id":"synthetic"},["must_exist"],[])
    fails(ValueError,r.finish,{"case_id":"other"},[],[])
    fails(ValueError,r.finish,{"case_id":"synthetic"},[],["lost.csv"])
    r.finish({"case_id":"synthetic","status":"partial"},["status"],["clean.csv"])
    verify(r.out)
    (r.out/"clean.csv").write_text("changed",encoding="utf8")
    fails(ValueError,verify,r.out)
    badrun=Run(src,root/"invalid",__file__)
    junk=badrun.begin(pd.DataFrame({"x":["1","inf","broken"]}),"synthetic")
    fails(ValueError,badrun.numeric,junk,"x")
    for n in (150,178,1030,10000):
        rng=np.random.default_rng(19)
        a=pd.DataFrame({"g":rng.integers(0,4,n),"value":rng.normal(size=n),"other":rng.random(n)})
        s=summarize(a,["g"],["value","other"])
        assert check_summary(a,["g"],["value","other"],s)["match"]
        assert check_summary(a,[],["value"],summarize(a,[],["value"]))["match"]
    print("PASS: parsing, audit, aggregation, multiplicity, anomalies, SQL, contract, file integrity, scale")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as td: main(Path(td))
