import numpy as np
import pandas as pd

def picture(r,d,s,c,stem="figure"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    groups=c["groups"];field=c.get("plot",{}).get("y",c["values"][0])
    kind=c.get("plot",{}).get("kind","interval")
    x=c.get("plot",{}).get("x")
    if kind=="scatter" and not x: raise ValueError("scatter needs an x field")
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
        points=ax.scatter(xx,y,s=23,color=col,marker=("os^DPX"[j%6] if kind=="scatter" else "o"),alpha=.67,label=f"{label} (n={len(g)})")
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
    r.table(stem+"_data.csv",pd.DataFrame(marks))
    if len(marks)!=len(d.dropna(subset=[field]+([x] if kind=="scatter" else []))):
        raise ValueError("scatter coverage failed")
    if kind=="interval" and (len(legend)>6 or max(map(len,legend))>25):
        plt.setp(ax.get_xticklabels(),rotation=30,ha="right")
    import warnings
    with warnings.catch_warnings(), matplotlib.rc_context({"svg.fonttype":"none","pdf.fonttype":42}):
        warnings.filterwarnings("error",message="Glyph .* missing.*")
        for fmt in ("png","svg"):
            fig.savefig(r.out/(stem+"."+fmt),dpi=300)
    plt.close(fig)
    return caption

def describe(a):
    """Return interpretable estimates, leaving the full numeric record in each model JSON file."""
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
    return "See model output."
