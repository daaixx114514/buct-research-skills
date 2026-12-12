"""Temporary, synthetic end-to-end checks. No formal case data or expected contest answers."""
import tempfile,json,sqlite3,sys
from contextlib import closing
from pathlib import Path
import numpy as np
import pandas as pd
from audit import save,verify,digest
from flow import run

def load(p):return json.loads(p.read_text(encoding="utf8"))
def main(t):
    r=t/"input";r.mkdir()
    rng=np.random.default_rng(405);n=180
    arm=np.repeat(["G1","G2","G3"],n//3)
    x=rng.normal(size=n);z=rng.normal(size=n)
    y=2*x-z+np.repeat([0,1,2],n//3)+rng.normal(0,.2,n)
    df=pd.DataFrame(dict(sample=[f"S{j:03}" for j in range(n)],arm=arm,x=x,z=z,y=y,cluster=[j//3 for j in range(n)]))
    df.to_csv(r/"measure.csv",index=False)
    save(r/"case.json",dict(case_id="test-only",output_contract=dict(type="object",
        required=["case_id","status","counts","main","sources"],properties={"counts":{"type":"object"},"main":{"type":"array"}})))
    with closing(sqlite3.connect(r/"study.sqlite")) as db:df.to_sql("obs",db,index=False)
    jobs=[dict(name=k,kind=k,fields=["x","y"]) for k in ("pearson","spearman")]
    jobs.extend(dict(name=k,kind=k,fields=["y"],group="arm") for k in ("anova","welch_anova","kruskal"))
    jobs.extend([dict(name="contrast",kind="welch",fields=["y"],group="arm",levels=["G1","G2"]),
                dict(name="linear",kind="ols",fields=["x","z"],target="y"),dict(name="pca",kind="pca",fields=["x","z","y"]),
                dict(name="reg",kind="regression_cv",fields=["x","z"],target="y",cluster="cluster"),
                dict(name="cls",kind="classification_cv",fields=["x","z","y"],target="arm")])
    cfg=dict(input="measure.csv",numeric={k:{} for k in ("x","z","y")},values=["x","y"],groups=["arm"],keys=["sample"],
       queries=[dict(db="study.sqlite",sql="SELECT sample, arm, x,y FROM obs ORDER BY sample DESC",
                     compare="clean",columns=["sample","arm","x","y"],decimals=9)],
       analyses=jobs,plot=dict(kind="scatter",x="x",y="y"),units=dict(x="s",y="mV"),
       required=["case_id","status","main","sources","counts"],artifacts=["figure.png","query_1.csv"],
       bindings={k:{"$ref":v} for k,v in dict(status="status",main="summary",sources="sources",counts="counts",analysis="analysis",uncertainty="uncertainty").items()})
    save(t/"plan.json",cfg);out=t/"out"
    run(r,t/"plan.json",out)
    facts=load(out/"facts.json");a=facts["analysis"]
    assert not facts["errors"],facts["errors"]
    assert facts["queries"]["query_1"]["match"] and facts["checks"]["match"] and facts["status"]=="complete"
    assert len(a)==10 and a["contrast"]["n"]==120
    np.testing.assert_allclose(a["contrast"]["test"]["a_minus_b"],y[arm=="G1"].mean()-y[arm=="G2"].mean(),atol=1e-12)
    assert abs(a["pearson"]["coefficient"]-df.x.corr(df.y))<1e-12
    assert abs(sum(a["pca"]["variance_ratio"])-1)<1e-12
    assert len(pd.read_csv(out/"plot_data.csv"))==n
    assert a["reg"]["out_of_fold"]["rmse"]<a["reg"]["control"]["rmse"]
    assert pd.read_csv(out/"reg.predictions.csv").assign(cluster=df.cluster).groupby("cluster").fold.nunique().max()==1
    assert sum(map(sum,a["cls"]["out_of_fold"]["confusion_matrix"]))==n
    assert verify(out)>20
    cfg["analyses"]=[];cfg["plot"]=False;cfg["artifacts"]=[]
    with closing(sqlite3.connect(r/"study.sqlite")) as db:
        db.execute("UPDATE obs SET y=y+1 WHERE sample='S005'");db.commit()
    save(t/"plan.json",cfg)
    run(r,t/"plan.json",t/"diff")
    diff=load(t/"diff"/"query_1.diff.json")
    assert not diff["match"] and len(diff["left_only"])==len(diff["right_only"])==1
    assert diff["left_only"][0]["values"][0]=="S005"
    cfg["queries"][0]["sql"]="select * from absent"
    save(t/"plan.json",cfg);run(r,t/"plan.json",t/"bad")
    assert load(t/"bad"/"result.json")["status"]=="partial" and (t/"bad"/"statistics.csv").exists()
    print("PASS: 10 selected methods, 6 group/metric checks, real database drift and failed query, group-safe splits")
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as root: main(Path(root))
