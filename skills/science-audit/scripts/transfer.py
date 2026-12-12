"""Optional offline portability checks using the installed scikit-learn datasets, never official inputs."""
import sys,json,sqlite3,subprocess
from contextlib import closing
from pathlib import Path
from sklearn.datasets import load_iris, load_wine
import numpy as np
from audit import save,verify,digest
from flow import run

def main(base):
    for key,source in [("iris",load_iris),("wine",load_wine)]:
        root=base/key
        src=root/"input";src.mkdir(parents=True,exist_ok=True)
        data=source(as_frame=True)
        df=data.data.copy();fields=df.columns.tolist()
        df["label"]=[str(data.target_names[i]) for i in data.target]
        df.insert(0,"record",np.arange(1,len(df)+1))
        df.to_csv(src/"values.csv",index=False)
        with closing(sqlite3.connect(src/"copy.sqlite")) as db:df.to_sql("samples",db,index=False,if_exists="replace")
        save(src/"case.json",dict(case_id="local-"+key,source="installed sklearn.datasets."+source.__name__))
        columns=list(df)
        plan=dict(input="values.csv",sources=[],groups=["label"],keys=["record"],values=fields,numeric={x:{} for x in fields+["record"]},
            queries=[dict(db="copy.sqlite",sql="SELECT * FROM samples ORDER BY record DESC",columns=columns,compare="clean",decimals=8)],
            analyses=[dict(name="projection",kind="pca",fields=fields,components=2),
                      dict(name="benchmark",kind="classification_cv",fields=fields,target="label",folds=5,seed=721)],
            plot=dict(kind="scatter",x=fields[0],y=fields[1]),required=["case_id","status","statistics","comparison","models","sources","figure","limits"],
            artifacts=["statistics.csv","figure.png","plot_data.csv","query_1.csv","benchmark.predictions.csv"],
            bindings={k:{"$ref":v} for k,v in dict(status="status",statistics="summary",comparison="queries",models="analysis",sources="sources",figure="figure",limits="uncertainty").items()},
            limits=["Offline compatibility test. SQLite copy is derived from the same dataframe."])
        save(root/"plan.json",plan)
        out=root/"output";run(src,root/"plan.json",out)
        r=json.loads((out/"result.json").read_text(encoding="utf8"))
        assert r["status"]=="complete" and r["comparison"]["query_1"]["match"]
        assert len(r["statistics"])==len(fields)*df.label.nunique()
        assert sum(map(sum,r["models"]["benchmark"]["out_of_fold"]["confusion_matrix"]))==len(df)
        for s in r["statistics"]:
            subset=df.loc[df.label==s["label"],s["metric"]]
            assert s["n"]==len(subset) and np.isclose(s["mean"],subset.mean())
        subprocess.run([sys.executable,"-B",str(out/"run_case.py"),str(src),str(root/"replay")],check=True,timeout=120)
        for filename in ["statistics.csv","plot_data.csv","result.json","clean.csv","benchmark.predictions.csv"]:
            assert digest(out/filename)==digest(root/"replay"/filename),filename
        print(key,len(df),len(r["statistics"]),"matched summaries, 5 identical replay files,",verify(out),"hashed outputs")
if __name__=="__main__":main(Path(sys.argv[1]))
