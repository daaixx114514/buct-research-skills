"""Independent Welch and paired mean contrasts. Keep sign, denominators and units explicit."""
import numpy as np
from scipy import stats
import math
def contrast(a,b,paired=False,alpha=.05):
    a,b=[np.asarray(x,float) for x in (a,b)]
    if not 0<alpha<1 or any(x.ndim!=1 or not np.isfinite(x).all() or len(x)<2 for x in (a,b)):raise ValueError("need finite vectors n>=2 and 0<alpha<1")
    if paired and len(a)!=len(b):raise ValueError("align complete pairs on unique key first")
    n,m=len(a),len(b)
    va,vb=a.var(ddof=1),b.var(ddof=1)
    delta=a.mean()-b.mean()
    if paired:
        d=a-b;delta=d.mean();se=d.std(ddof=1)/math.sqrt(n);df=n-1
        scale=d.std(ddof=1);effect="Cohen dz"
    else:
        u,v=va/n,vb/m
        se=math.sqrt(u+v)
        if not se:raise ValueError("both variances zero")
        df=(u+v)**2/(u*u/(n-1)+v*v/(m-1))
        scale=math.sqrt(((n-1)*va+(m-1)*vb)/(n+m-2));effect="Cohen d (pooled SD)"
    if not se:raise ValueError("constant paired differences")
    t=delta/se;p=2*stats.t.sf(abs(t),df)
    margin=stats.t.ppf(1-alpha/2,df)*se
    peer=stats.ttest_rel(a,b) if paired else stats.ttest_ind(a,b,equal_var=False)
    if not np.allclose([t,p],[peer.statistic,peer.pvalue],rtol=1e-9,atol=1e-12):raise ArithmeticError("failed scipy cross-check")
    return dict(method="paired t" if paired else "Welch t",alternative="two-sided",n=[n,m],
        means=[a.mean(),b.mean()],sd=[math.sqrt(va),math.sqrt(vb)],a_minus_b=delta,
        se=se,t=t,df=df,p=p,confidence=1-alpha,ci_difference=[delta-margin,delta+margin],
        effect_name=effect,effect=delta/scale)
def adjust(ps,method="holm"):
    p=np.asarray(ps,float)
    if p.ndim!=1 or not len(p) or not (np.isfinite(p)&(p>=0)&(p<=1)).all():raise ValueError("incomplete test family")
    order=np.argsort(p);s=p[order];k=len(p)
    if method=="holm":q=np.maximum.accumulate(s*np.arange(k,0,-1))
    elif method=="bh":q=np.minimum.accumulate((s*k/np.arange(1,k+1))[::-1])[::-1]
    else:raise ValueError(method)
    return np.minimum(q,1)[np.argsort(order)].tolist()
def one_way(samples):
    groups=[np.asarray(x,float) for x in samples]
    if len(groups)<2 or any(x.ndim!=1 or len(x)<2 or not np.isfinite(x).all() for x in groups):raise ValueError("need finite one-dimensional groups, n>=2")
    full=np.concatenate(groups);df1=len(groups)-1;df2=len(full)-len(groups)
    ssb=sum(len(x)*(x.mean()-full.mean())**2 for x in groups)
    ssw=sum(((x-x.mean())**2).sum() for x in groups)
    if not ssw:raise ValueError("no within-group variation")
    F=(ssb/df1)/(ssw/df2)
    return dict(test="ordinary one-way ANOVA",F=F,df=[df1,df2],p=stats.f.sf(F,df1,df2),
        ss_between=ssb,ss_within=ssw,eta_squared=ssb/(ssb+ssw),omega_squared=(ssb-df1*ssw/df2)/(ssb+ssw+ssw/df2))
if __name__=="__main__":
    import json
    a=[1,2,3];b=[3,4,5];c=[2,3,6]
    w=contrast(a,b)
    assert np.isclose(w["df"],4) and np.isclose(w["t"],-math.sqrt(6))
    assert np.isclose(contrast(a,c,True)["a_minus_b"],-5/3)
    assert np.allclose(adjust([.04,.01,.03]),[.06,.03,.06])
    assert np.allclose(adjust([.04,.01,.03],"bh"),[.04,.03,.04])
    assert np.isclose(one_way([a,b,c])["F"],stats.f_oneway(a,b,c).statistic)
    print(json.dumps(w))
