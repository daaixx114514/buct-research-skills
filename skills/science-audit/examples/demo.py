"""Synthetic teaching example. Arguments: input_directory output_directory."""
import sys, sqlite3, math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit import Run, read, summarize, compare, verify, save, digest

root,out=map(Path,sys.argv[1:3])
r=Run(root,out,__file__)
r.snapshot("case.json")
d=r.begin(read(r.snapshot("input.csv")),"input.csv")
r.json("rules.json",r.case["dictionary"])
identical=d.duplicated(["id","arm","readout"],keep="first")
d=r.edit(d,identical,"id",None,"single observation per id, exact copy, first retained","exclude")
if d.id.duplicated().any(): raise ValueError("Conflicting records for same sample")
r.numeric(d,"readout",missing=("NA",))
r.clean(d)
stats=r.table("statistics.csv",summarize(d,["arm"],["readout"]))
# Demonstration database derived locally from the table, not an independent source.
with sqlite3.connect(":memory:") as db:
    d.to_sql("obs",db,index=False)
    sql="SELECT arm, COUNT(*) AS rows, COUNT(readout) AS n, AVG(readout) AS mean FROM obs GROUP BY arm ORDER BY arm"
    check=pd.read_sql_query(sql,db)
(out/"crosscheck.sql").write_text(sql,encoding="utf8")
r.table("sql.csv",check)
diff=compare(stats,check,["arm","rows","n","mean"],decimals=10)
r.json("diff.json",diff)
if not diff["match"]: raise ValueError("SQL/Python mismatch")
fig,ax=plt.subplots(figsize=(5,3.6),layout="constrained")
lines=["# Example | Concentration by group","","Points show observations. Diamonds show means with ±1 sample SD.",""]
for i,row in stats.iterrows():
    y=d.loc[d.arm==row.arm,"readout"].dropna()
    ax.scatter([i]*len(y),y,facecolors="none",edgecolors="#317982",s=48)
    ax.errorbar(i+.09,row["mean"],yerr=row.sd,fmt="D",color="#9b441f",capsize=5)
    lines.append(f"- {row.arm}: mean {row['mean']:.3f} mg/L, SD {row.sd:.3f}, valid {row.n}/{row.rows}.")
ax.set(xticks=range(len(stats)),xticklabels=stats.arm,xlim=(-.5,len(stats)-.5),xlabel="Group",ylabel="Concentration (mg/L)")
fig.savefig(out/"plot.png",dpi=160)
plt.close(fig)
lines+=["","Descriptive only. One missing measurement in the example limits comparison. SQL re-aggregates the same cleaned records."]
(out/"report.md").write_text("\n".join(lines),encoding="utf8")
result=dict(case_id=r.id,status="complete",groups=stats.to_dict("records"),sources=["raw/input.csv","raw/case.json","raw_records.csv","clean.csv","statistics.csv","report.md"],
            uncertainty=["Small samples; no inference. Missing measurement excluded only from numeric summaries."],
            changes=r.changes,figure="plot.png",sql_check=diff["match"])
r.finish(result,r.case["output_contract"]["required"],["plot.png","statistics.csv","clean.csv","report.md","diff.json","crosscheck.sql"])
print("Example only:",stats[["arm","n","mean","sd"]].to_dict("records"),"verified files",verify(out))
