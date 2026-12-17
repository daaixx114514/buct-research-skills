"""A small demonstration. Use a fresh destination for every call."""
from pathlib import Path
import csv, json, platform, shutil, sqlite3, statistics, sys
base = Path(__file__).resolve().parent
helper = base if (base/'proof.py').is_file() else base.parent/'scripts'
sys.path.insert(0,str(helper))
from proof import axis, contrast, cover, check_case, sha, load
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt

def main(src,out):
    case=load(src/'case.json')
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):raise ValueError("choose an empty output directory")
    with (src/'input.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    order=case["arms"]
    if len(order)!=2 or {r["arm"] for r in rows}!=set(order):raise ValueError("unexpected comparison groups")
    ids=set()
    for i,r in enumerate(rows,1):
        if not r["id"] or r["id"] in ids:raise ValueError("empty or repeated observation ID")
        ids.add(r["id"])
        r["source_row"]=i
        r["included"]=r["mv"]!="NA"
        r["value"]=float(r["mv"]) if r["included"] else None
    with (out/'audit.csv').open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]));writer.writeheader();writer.writerows(rows)
    def values(label):return [r["value"] for r in rows if r["arm"]==label and r["included"]]
    stats=[dict(arm=g,n=len(values(g)),mean=statistics.fmean(values(g))) for g in order]
    with sqlite3.connect(":memory:") as db:
        db.row_factory=sqlite3.Row
        db.execute("CREATE TABLE obs (arm TEXT, raw TEXT)")
        db.executemany("INSERT INTO obs VALUES (?,?)",[(r["arm"],r["mv"]) for r in rows])
        expected=[dict(r) for r in db.execute("SELECT arm,count(*) n,avg(cast(raw as real)) mean FROM obs WHERE raw <> 'NA' GROUP BY arm")]
    ref={r['arm']:r['mean'] for r in expected}
    y,x=order
    line=contrast(x,y,ref[x],ref[y],"mV")
    fig,ax=plt.subplots(figsize=(5,3.5),layout="constrained")
    points=[(j,v) for j,g in enumerate(order) for v in values(g)]
    ax.scatter(*zip(*points),color="#146352")
    ax.set_xticks([0,1],order)
    ax.set(xlim=(-.45,1.45),ylabel="Response (mV)",xlabel="Arm")
    axis(ax,xlabels=order,ylabel="Response (mV)",points=[(order.index(r['arm']),r['value']) for r in rows if r["included"]])
    fig.savefig(out/'response.png',dpi=140);plt.close(fig)
    body=["# 分组响应",line+"。"]+[f"{r['arm']} 组有效 n={r['n']}，平均 {r['mean']:.4f} mV。" for r in stats]
    body+=["每个点代表一条独立记录。有效观测较少，比较仅作描述。","![响应](response.png)"]
    (out/'report.md').write_text("\n\n".join(body)+"\n",encoding="utf8")
    for path in [helper/'proof.py',Path(__file__)]:shutil.copyfile(path,out/path.name)
    result=dict(case_id=case['case_id'],status="complete",groups=stats,
                difference=stats[1]['mean']-stats[0]['mean'],sources={"input.csv":sha(src/'input.csv')},
                changes={"excluded_na":sum(not r['included'] for r in rows)},uncertainty="Descriptive only")
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')
    actual=load(out/'result.json')
    cover(actual['groups'],expected,['arm'],numeric=['n','mean'])
    if abs(actual['difference']-(ref[x]-ref[y]))>1e-10:raise ValueError("signed difference")
    log=check_case(src,out,files=['result.json','audit.csv','report.md','response.png','proof.py','run_case.py'],sentences=[line])
    log.update(python=platform.python_version(),matplotlib=matplotlib.__version__,rows=len(rows),groups_checked=len(expected))
    (out/'checks.json').write_text(json.dumps(log,indent=2),encoding='utf8')
if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
