"""Reproducible points and intervals, plus an independent renderer audit for other figures."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.text import Text
from PIL import Image
import csv, math
from contract import save
COLORS=["#146581","#C15229","#437449","#7A4E96","#AF741A","#50545F"]
def export(fig,out,stem="figure",dpi=300,formats=("png","svg","pdf")):
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    fig.canvas.draw();renderer=fig.canvas.get_renderer()
    checks=[];axes=[]
    # Axis artists retain unused ticks outside the display interval.
    ticks=set()
    for a in fig.axes:
        for axis in (a.xaxis,a.yaxis):
            low,high=sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks()+axis.get_minor_ticks():
                if tick.get_loc()<low or tick.get_loc()>high: ticks.update([tick.label1,tick.label2])
    for t in fig.findobj(Text):
        if t in ticks:continue
        if not t.get_visible() or not t.get_text().strip():continue
        box=t.get_window_extent(renderer)
        if box.width and box.height and not all(fig.bbox.padded(1).contains(*p) for p in (box.min,box.max)):
            checks.append(t.get_text())
    for ax in fig.axes:
        leg=ax.get_legend()
        axes.append(dict(x=ax.get_xlabel(),y=ax.get_ylabel(),xlim=list(ax.get_xlim()),ylim=list(ax.get_ylim()),
          scales=[ax.get_xscale(),ax.get_yscale()],legend=[x.get_text() for x in leg.get_texts()] if leg else [],
          color_limits=[list(x.get_clim()) for x in [*ax.images,*ax.collections] if x.get_array() is not None]))
    meta=dict(axes=axes,possible_clipping=checks,files={},matplotlib=matplotlib.__version__)
    with matplotlib.rc_context({"svg.fonttype":"none","pdf.fonttype":42,"svg.hashsalt":"data-figure"}):
        for ext in formats:
            p=out/(stem+"."+ext)
            fig.savefig(p,dpi=dpi,facecolor="white")
            detail=dict(bytes=p.stat().st_size)
            if ext=="png":
                with Image.open(p) as im:
                    im.load();detail.update(pixels=list(im.size),dpi=im.info.get("dpi"))
                    if abs(im.width-fig.get_figwidth()*dpi)>1 or abs(im.height-fig.get_figheight()*dpi)>1:raise ValueError("unexpected pixel dimensions")
            meta["files"][ext]=detail
    save(out/(stem+".qa.json"),meta)
    return meta
def interval(rows,out,ylabel,kind="95% CI",stem="interval"):
    """rows = [dict(label=..., ids=[...], values=[...])]. Independent units only."""
    from scipy.stats import t
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if not rows or len({g["label"] for g in rows})!=len(rows):raise ValueError("need distinct groups")
    identifiers=[i for r in rows for i in r["ids"]]
    if len(set(identifiers))!=len(identifiers):raise ValueError("IDs must identify independent units across groups")
    fig,ax=plt.subplots(figsize=(max(5,len(rows)*1.3),3.6),layout="constrained")
    data=[];marks=[]
    for j,g in enumerate(rows):
        v=np.asarray(g["values"],float);n=len(v);ids=[i.item() if isinstance(i,np.generic) else i for i in g["ids"]]
        if not n or not np.isfinite(v).all() or n!=len(ids) or len(set(ids))!=n:raise ValueError("check observation IDs and finite values")
        color=COLORS[j%len(COLORS)]
        x=j+np.random.default_rng(721+j).uniform(-.155,.095,n)
        for val in np.unique(v):
            mask=v==val
            if mask.sum()>1:x[mask]=j+np.linspace(-.165,.10,mask.sum())
        artist=ax.scatter(x,v,color=color,marker="os^DPX"[j%6],s=20,alpha=.58,linewidths=0)
        np.testing.assert_allclose(artist.get_offsets()[:,1],v)
        data.extend((i,g["label"],a,b) for i,a,b in zip(ids,x,v))
        avg=v.mean();err=None
        if n>1:
            sd=v.std(ddof=1);se=sd/np.sqrt(n)
            err={"SD":sd,"SE":se,"95% CI":t.ppf(.975,n-1)*se}[kind]
        mark=ax.errorbar(j+.21,avg,yerr=err,fmt="D",ms=5,color=color,capsize=4)
        if err is not None:np.testing.assert_allclose(mark[2][0].get_segments()[0][:,1],[avg-err,avg+err])
        marks.append(dict(group=g["label"],n=n,mean=float(avg),error=kind,half_width=err,ids=ids))
    ax.set(xticks=range(len(rows)),xticklabels=[f"{r['group']}\n(n={r['n']})" for r in marks],
           xlim=(-.45,len(rows)-.45),ylabel=ylabel)
    ax.grid(axis="y",alpha=.25);ax.set_axisbelow(True)
    ax.spines[["right","top"]].set_visible(False)
    fig.supxlabel("Points: observations     Diamonds: mean ± "+kind+" (intervals for n ≥ 2)",fontsize=9)
    with (out/(stem+".csv")).open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f);w.writerow(["id","group","display_x","measurement"]);w.writerows(data)
    save(out/(stem+".marks.json"),marks)
    meta=export(fig,out,stem);plt.close(fig)
    return meta
if __name__=="__main__":
    import sys
    m=interval([dict(label="Control",ids=["a","b","c"],values=[1,2,3]),dict(label="Treated",ids=["d","e","f"],values=[3,5,7])],sys.argv[1],"Concentration (mg/L)")
    print(m)
