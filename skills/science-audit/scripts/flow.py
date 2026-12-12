"""python flow.py INPUT PLAN.json OUTPUT. Use run_case.py INPUT OUTPUT for replay."""
import json,re,sys,shutil,math
from pathlib import Path
import pandas as pd
import numpy as np
from audit import Run,read,summarize,check_summary,compare,fences,save,plain,verify,digest

def bind(node,data,unresolved):
    """A JSON object {"$ref":"summary.0.mean"} resolves to a typed computed value."""
    if isinstance(node,dict):
        if set(node)=={"$ref"}:
            v=data
            try:
                for k in node["$ref"].split("."):v=v[int(k)] if isinstance(v,list) else v[k]
            except (KeyError,IndexError,TypeError,ValueError):
                unresolved.append("Unavailable binding: "+str(node["$ref"]))
                return None
            return v
        return {k:bind(v,data,unresolved) for k,v in node.items()}
    if isinstance(node,list):return [bind(v,data,unresolved) for v in node]
    return node

def picture(r,d,s,c):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    groups=c["groups"];field=c.get("plot",{}).get("y",c["values"][0])
    unit=c.get("units",{}).get(field,"")
    kind=c.get("plot",{}).get("kind","interval")
    x=c.get("plot",{}).get("x")
    if kind not in ("interval","scatter"):raise ValueError("specify interval or scatter")
    marks=[];legend=[]
    summary=s[s.metric==field]
    if summary.empty or len(summary)>18:raise ValueError("choose one summarized metric and <=18 groups, or facet explicitly")
    fig,ax=plt.subplots(figsize=(max(6,min(16,len(summary)*1.65)),4.4),layout="constrained")
    for j,(_,row) in enumerate(summary.iterrows()):
        mask=pd.Series(True,index=d.index)
        for k in groups:mask &= d[k].isna() if pd.isna(row[k]) else d[k].eq(row[k])
        g=d.loc[mask].dropna(subset=[field]+([x] if kind=="scatter" else []))
        label=", ".join(str(row[k]) for k in groups) or "All"
        y=g[field].to_numpy(float)
        if kind=="scatter":xx=g[x].to_numpy(float)
        else:
            xx=np.full(len(g),float(j))
            for v in np.unique(y):
                sel=y==v
                if sel.sum()>1:xx[sel]+=np.linspace(-.17,.09,sel.sum())
        col=["#16677A","#B44D29","#537038","#76509B","#7A5230","#1F4D87"][j%6]
        points=ax.scatter(xx,y,s=23,color=col,marker="os^DPX"[j%6],alpha=.67,label=f"{label} (n={len(g)})")
        np.testing.assert_allclose(points.get_offsets(),np.column_stack([xx,y]))
        for rid,a,b in zip(g["_rid"],xx,y):marks.append(dict(rid=rid,group=label,display_x=a,value=b))
        if kind=="interval":
            if len(g)!=row["n"]:raise ValueError("plot denominator mismatch")
            legend.append(f"{label}\n(n={len(g)})")
            if len(g):
                mean=row["mean"];err=row["sd"] if len(g)>1 else None
                mark=ax.errorbar(j+.23,mean,yerr=err,fmt="D",capsize=5,color="#162A3D")
                if err is not None:np.testing.assert_allclose(mark[2][0].get_segments()[0][:,1],[mean-err,mean+err])
    if not marks:raise ValueError("no finite points")
    def axis(k):
        suffix=c.get("units",{}).get(k,"")
        return c.get("labels",{}).get(k,k)+(f" ({suffix})" if suffix else "")
    if kind=="scatter":
        ax.set_xlabel(axis(x))
        if groups:ax.legend(fontsize=8,bbox_to_anchor=(1.02,1),loc="upper left")
        caption=f"{axis(field)} versus {axis(x)}. Each point is one complete observation. N={len(marks)}."
    else:
        ax.set(xticks=range(len(legend)),xticklabels=legend,xlim=(-.45,len(legend)-.45))
        caption=f"{axis(field)}. Points are observations. Diamonds show means ±1 sample SD for n ≥ 2. Horizontal offsets separate ties."
        ax.set_xlabel(" / ".join(groups) if groups else "Observations")
        ax.set_title("Observations and means ±1 sample SD",loc="left",fontsize=12)
    ax.set_ylabel(axis(field));ax.grid(axis="y",alpha=.22);ax.set_axisbelow(True)
    ax.spines[["top","right"]].set_visible(False)
    r.table("plot_data.csv",pd.DataFrame(marks))
    with matplotlib.rc_context({"svg.fonttype":"none","pdf.fonttype":42}):
        for fmt in ("png","svg"):
            fig.savefig(r.out/("figure."+fmt),dpi=300)
    plt.close(fig)
    return caption

def describe(a):
    """Return interpretable estimates, leaving the full numeric record in analyses.json."""
    if "error" in a:return "Unavailable: "+a["error"]
    k=a["method"];n=a["n"];fields=", ".join(a["fields"])
    def f(x):return "undefined" if x is None else f"{x:.5g}"
    if k in ("pearson","spearman"):
        ci=a.get("fisher_ci95")
        interval=f", 95% CI [{f(ci[0])}, {f(ci[1])}]" if ci else ""
        return f"{k} ({fields}), n={n}, coefficient {f(a['coefficient'])}{interval}, two-sided p={f(a['p'])}. Association alone does not identify a causal effect."
    if k=="welch":
        t=a["test"];l,h=t["ci_difference"]
        return f"{fields}, {a['levels'][0]} minus {a['levels'][1]}, n={t['n']}, mean difference {f(t['a_minus_b'])}, 95% CI [{f(l)}, {f(h)}], Welch t({f(t['df'])})={f(t['t'])}, two-sided p={f(t['p'])}, pooled-SD d={f(t['effect'])}."
    if k in ("anova","welch_anova","kruskal"):
        t=a["test"];stat="H" if k=="kruskal" else "F"
        return f"{k} on {fields}, n={n} across {len(a['levels'])} levels. {stat}={f(t[stat])}, df={t['df']}, p={f(t['p'])}. This omnibus test does not identify specific pairs."
    if k=="ols":
        slopes=", ".join(f"{p['term']} {f(p['estimate'])} [{f(p['ci95'][0])}, {f(p['ci95'][1])}]" for p in a["parameters"])
        return f"OLS for {a['target']}, n={n}, R²={f(a['r2'])}. Coefficients and 95% confidence intervals ({a['covariance']}): {slopes}."
    if k=="pca":
        return f"Standardized PCA, n={n}. Variance explained by retained components in order: "+", ".join(f"{v:.2%}" for v in a["variance_ratio"])+"."
    if k.endswith("_cv"):
        metrics=["accuracy","macro_f1"] if k.startswith("class") else ["mae","rmse","r2"]
        return f"{a['folds']}-fold out-of-fold predictions, n={n}. Model versus same-fold baseline: "+", ".join(f"{m} {f(a['out_of_fold'][m])} vs {f(a['control'][m])}" for m in metrics)+"."
    return "See analyses.json."

def run(root,plan,out):
    c=json.loads(plan.read_text(encoding="utf-8-sig"))
    if out.exists() and any(out.iterdir()):raise ValueError("Select a fresh output directory to avoid stale or overwritten evidence")
    r=Run(root,out,__file__)
    out=r.out
    for f in ("analysis.py","infer.py"):
        p=Path(__file__).with_name(f)
        if p.resolve()!=out/f:shutil.copyfile(p,out/f)
    r.json("plan.json",c)
    r.snapshot("case.json")
    for rel in c.get("sources",[]):r.snapshot(rel)
    groups=c.get("groups",[]);c["groups"]=groups;values=c["values"]
    warnings=[];errors=[];queries={};analyses={}
    with r.stage("read"):
        if "input" in c:
            rel=c["input"];raw=read(r.snapshot(rel),**c.get("reader",{}))
        else:
            q=c["primary_sql"];rel=q["db"];r.snapshot(rel)
            raw=r.query(rel,q["sql"],q.get("params",[]),"primary")
        d=r.begin(raw,rel)
        r.json("rules.json",dict(fields=c.get("dictionary",r.case.get("dictionary",{})),settings=c))
    with r.stage("clean"):
        exact=d.duplicated(list(raw.columns),keep="first")
        r.edit(d,exact,None,None,"candidate exact repeat","flag")
        if c.get("drop_identical"):
            if not c.get("duplicate_reason"):raise ValueError("exclusion requires a source rule")
            d=r.edit(d,exact,None,None,c["duplicate_reason"],"exclude")
        for key,opts in c["numeric"].items():
            r.numeric(d,key,missing=tuple(opts.get("missing",[""])),strict=opts.get("strict",True))
            if "factor" in opts or "offset" in opts:
                if not opts.get("rule"):raise ValueError("conversion requires a dictionary reference")
                d=r.edit(d,d[key].notna(),key,d[key]*opts.get("factor",1)+opts.get("offset",0),opts["rule"])
            invalid=(d[key]<opts.get("min",-np.inf))|(d[key]>opts.get("max",np.inf))
            if invalid.any():
                r.edit(d,invalid,key,None,"outside supplied range","flag")
                warnings.append(f"{key}: {int(invalid.sum())} outside supplied bounds retained for review")
        if set(values)-set(c["numeric"]):raise ValueError("declare all measurements in numeric")
        keys=c.get("keys",[])
        if keys:
            collision=d.duplicated(keys,keep=False)
            empty=d[keys].isna().any(axis=1)|d[keys].astype(str).apply(lambda col:col.str.strip().eq("")).any(axis=1)
            r.edit(d,collision|empty,None,None,"repeated or blank business key","flag")
            if (collision|empty).any():warnings.append(f"{int((collision|empty).sum())} records with repeated or blank key, retained")
        fl=fences(d,values,by=groups if c.get("within_group",True) else [],k=c.get("iqr_k",1.5))
        r.json("outliers.json",fl)
        flagged={rid for f in fl for rid in f["flagged"]}
        r.edit(d,d._rid.isin(flagged),None,None,"IQR flag only, see outliers.json","flag")
        r.clean(d)
    with r.stage("independent-check"):
        s=r.table("statistics.csv",summarize(d,groups,values))
        check=check_summary(d,groups,values,s)
        r.json("aggregate_check.json",check)
        if not check["match"]:raise ValueError("independent verification failed")
        influence=[]
        for f in fl:
            if not f["count"]:continue
            v=f["field"];part=d
            for col,val in f["group"].items():part=part[part[col].isna() if pd.isna(val) else part[col].eq(val)]
            without=part.loc[~part._rid.isin(f["flagged"]),v]
            influence.append(dict(field=v,group=f["group"],ids=f["flagged"],mean_all=part[v].mean(),
                                  mean_without_flags=without.mean(),n_without=int(without.count())))
        r.json("sensitivity.json",influence)
    for j,q in enumerate(c.get("queries",[]),1):
        label="query_"+str(j)
        try:
            r.snapshot(q["db"])
            frame=r.query(q["db"],q["sql"],q.get("params",[]),label)
            record=dict(source=q["db"],sql=label+".sql",file=label+".csv",rows=len(frame),preview=plain(frame.head(12)))
            queries[label]=record
            if not len(frame):warnings.append(label+" returned zero rows")
            if "compare" in q:
                columns=q["columns"]
                left={"raw":raw,"clean":d,"summary":s}[q["compare"]][columns].copy()
                right=frame.rename(columns=q.get("rename",{}))[columns].copy()
                for k in q.get("cast_numeric",[]):
                    for table in (left,right):table[k]=pd.to_numeric(table[k],errors="raise")
                diff=compare(left,right,columns,q.get("decimals"))
                r.json(label+".diff.json",diff)
                record.update(match=diff["match"],difference_file=label+".diff.json")
                if not diff["match"]:warnings.append(label+" source mismatch, inspect multiplicities and values")
        except Exception as exc:
            errors.append(label+": "+str(exc));queries.setdefault(label,{})["error"]=str(exc)
    for job in c.get("analyses",[]):
        name=job["name"]
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]*",name) or name in analyses:raise ValueError("use distinct analysis names")
        try:
            from analysis import analyze
            analyses[name]=analyze(d,job,r)
        except Exception as exc:
            errors.append(name+": "+str(exc));analyses[name]=dict(error=str(exc))
    r.json("analyses.json",analyses);r.json("queries.json",queries)
    caption=None
    if c.get("plot",True) is not False:
        try:caption=picture(r,d,s,c)
        except Exception as exc:errors.append("figure: "+str(exc))
    r.reconcile(d)
    state="partial" if errors or not c.get("bindings") else ("review" if warnings else "complete")
    caveats=warnings+errors+c.get("limits",[])
    facts=plain(dict(case_id=r.id,status=state,summary=s,queries=queries,checks=check,
        units=c.get("units",{}),sources=list(dict.fromkeys(e["file"] for e in r.log if e["step"]=="snapshot")),
        analysis=analyses,uncertainty=caveats,errors=errors,changes="changes.json",figure="figure.png" if caption else None,
        caption=caption,counts=dict(input=len(raw),clean=len(d),exact_extra=int(exact.sum()),iqr_flagged=len(flagged)),
        sensitivity=influence))
    unresolved=[]
    if c.get("bindings"):
        bind(c["bindings"],facts,unresolved)
    if unresolved:
        state="partial"
        facts["status"]=state
        facts["errors"].extend(unresolved)
        facts["uncertainty"].extend(unresolved)
        caveats.extend(unresolved)
    r.json("facts.json",facts)
    r.json("result.json",dict(case_id=r.id,status="partial",completed=["clean.csv","statistics.csv","facts.json"],
                              uncertainty=caveats+["Final output contract not yet verified"]))
    lines=["# "+c.get("title","Analysis "+str(r.id)),"",f"{len(raw)} raw rows, {len(d)} retained. {int(exact.sum())} exact repeats beyond first. {len(flagged)} distinct rows flagged by IQR.","",
           "| Group | Measure | Unit | Valid / total | Mean | Sample SD | Median [Q1, Q3] | Range |",
           "|---|---|---|---:|---:|---:|---:|---:|"]
    def fmt(z):return "NA" if z is None else f"{z:.6g}"
    for row in facts["summary"]:
        name=row["metric"];group=" / ".join(str(row[g]) for g in groups) or "All"
        lines.append(f"| {group} | {name} | {facts['units'].get(name,'')} | {row['n']} / {row['rows']} | {fmt(row['mean'])} | {fmt(row['sd'])} | {fmt(row['median'])} [{fmt(row['q1'])}, {fmt(row['q3'])}] | {fmt(row['minimum'])} – {fmt(row['maximum'])} |")
    if caption:lines+=["","![Measurements](figure.png)","",caption]
    for name,a in facts["analysis"].items():
        lines+=["","## "+name,"",describe(a),"",f"Evidence: analyses.json → {name}. See included and excluded observation IDs."]
    for label,q in queries.items():lines+=["",f"- {label} | {q.get('rows','unavailable')} rows | comparison: {q.get('match','not run')}"]
    lines+=["","## Verification","",f"All ten statistics independently checked across {check['checked']} group–measure pairs. See statistics.csv, aggregate_check.json and reconciliation.json."]
    if influence:lines+=["","## Sensitivity"]+["- "+str(f["group"])+" / "+f["field"]+f": mean {fmt(f['mean_all'])} with all observations, {fmt(f['mean_without_flags'])} without flagged observations." for f in facts["sensitivity"]]
    if caveats:lines+=["","## Limitations",""]+["- "+v for v in caveats]
    (out/"report.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    if c.get("bindings"):
        result=bind(c["bindings"],facts,[])
        result["case_id"]=r.id
        if "status" in result and state!="complete" and result["status"] in ("ok","success","complete"):raise ValueError("cannot hide unresolved issues")
        required=c["required"]
    else:
        result=dict(case_id=r.id,status="partial",sources=facts["sources"],uncertainty=caveats+["Map facts to the case output contract"])
        r.json("result.json",result);print("Evidence ready. Bind original contract fields and rerun.");return
    try:
        r.finish(result,required,["report.md","clean.csv","statistics.csv","reconciliation.json","aggregate_check.json","facts.json"]+c.get("artifacts",[]))
    except Exception as exc:
        r.json("contract_failure.json",dict(error=str(exc),candidate=result,unresolved=unresolved))
        r.json("result.json",dict(case_id=r.id,status="partial",sources=facts["sources"],
                completed=["statistics.csv","facts.json","report.md"],uncertainty=caveats+[str(exc)]))
        raise
    print("case",r.id,"status",state,"QC",check["checked"],"groups x measures, files",verify(out),"issues",caveats)
if __name__=="__main__":
    root=Path(sys.argv[1]);out=Path(sys.argv[-1])
    if len(sys.argv) not in (3,4):raise SystemExit("flow.py INPUT PLAN.json OUTPUT | run_case.py INPUT OUTPUT")
    plan=Path(sys.argv[2]) if len(sys.argv)==4 else Path(__file__).with_name("plan.json")
    run(root,plan,out)
