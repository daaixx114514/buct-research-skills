"""Estimate predeclared mean contrasts at the independent-unit level, with linked conclusions."""
import sys,csv,math,collections,hashlib
from pathlib import Path
import numpy as np
from scipy import stats
import scipy
from infer import contrast,adjust,one_way
from contract import load,save

def describe(x):
    q=np.quantile(x,[.25,.5,.75])
    sd=float(np.std(x,ddof=1))
    flags=np.where((x<q[0]-1.5*(q[2]-q[0]))|(x>q[2]+1.5*(q[2]-q[0])))[0]
    return dict(n=len(x),mean=float(x.mean()),sd=sd,se=sd/math.sqrt(len(x)),q1=float(q[0]),median=float(q[1]),q3=float(q[2]),
        min=float(x.min()),max=float(x.max()),iqr_flags=flags.tolist(),
        shapiro_p=float(stats.shapiro(x).pvalue) if 3<=len(x)<=5000 and sd>0 else None)

def bootstrap(a,b,paired,seed,confidence):
    rng=np.random.default_rng(seed);est=[]
    # Resample experimental units, not technical readings. Retain paired rows together.
    for _ in range(4000):
        i=rng.integers(0,len(a),size=len(a))
        j=i if paired else rng.integers(0,len(b),size=len(b))
        x,y=a[i],b[j]
        scale=np.std(x-y,ddof=1) if paired else math.sqrt(((len(a)-1)*x.var(ddof=1)+(len(b)-1)*y.var(ddof=1))/(len(a)+len(b)-2))
        if scale>0:est.append(float((x.mean()-y.mean())/scale))
    alpha=1-confidence
    return dict(seed=seed,draws=4000,valid=len(est),method="percentile bootstrap of standardized effect",
          ci=np.quantile(est,[alpha/2,1-alpha/2]).tolist() if min(len(a),len(b))>=5 and len(est)>=3800 else None)

def run(path,plan):
    cfg=load(plan);s,g,v=(cfg[k] for k in ('id','group','value'))
    levels=cfg['levels'];paired=cfg['design']=='paired'
    if cfg['design'] not in ('paired','independent') or len(levels)<2 or len(set(levels))!=len(levels):raise ValueError("explicit design and unique levels required")
    if paired and len(levels)!=2:raise ValueError('use a repeated measures model')
    if not cfg['unit'] or not cfg['endpoint']:raise ValueError('state unit and endpoint')
    alpha=float(cfg.get('alpha',.05));policy=cfg.get("replicates","error")
    if policy not in ('mean','error'):raise ValueError("undeclared replicate policy")
    buckets=collections.defaultdict(list);omitted=[];seen=set()
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,strict=True)
        if len(set(reader.fieldnames))!=len(reader.fieldnames):raise ValueError('repeated header')
        for i,r in enumerate(reader,1):
            if None in r or None in r.values():raise ValueError('invalid row width')
            key=(r[s].strip(),r[g].strip());x=r[v].strip()
            if not key[0] or key[1] not in levels:raise ValueError(f'unknown group or ID at {i}')
            if key in seen and policy!='mean':raise ValueError(f'duplicate unit and group {key}')
            seen.add(key)
            if x in cfg['missing']:omitted.append([i,*key,'dictionary missing']);continue
            x=float(x)
            if not math.isfinite(x):raise ValueError(f'nonfinite record {i}')
            buckets[key].append([i,x])
    frames={k:{} for k in levels}
    for (uid,k),items in sorted(buckets.items()):
        frames[k][uid]=dict(records=[i for i,x in items],mean=math.fsum(x for i,x in items)/len(items))
    sets=[set(frames[k]) for k in levels]
    ids=set.intersection(*sets)
    if not paired and len({uid for uid,k in seen})!=len(seen):raise ValueError("reused subject across independent groups")
    keys={k:sorted(ids if paired else frames[k]) for k in levels}
    data={k:np.array([frames[k][uid]['mean'] for uid in keys[k]]) for k in levels}
    if any(len(x)<2 for x in data.values()):raise ValueError('insufficient independent units')
    pairs=cfg['contrasts']
    if not pairs or any(a==b or a not in levels or b not in levels for a,b in pairs) or len({frozenset(pair) for pair in pairs})!=len(pairs):raise ValueError('invalid contrast family')
    if len(pairs)>1 and 'correction' not in cfg:raise ValueError('declare Holm or BH for the family')
    info=dict(source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),plan=cfg,versions=[np.__version__,scipy.__version__],
        units=frames,ordered_ids=keys,missing=omitted,excluded_incomplete=sorted({uid for uid,k in seen}-ids) if paired else [],
        descriptions={k:describe(x) for k,x in data.items()},tests=[],assumptions="independent units by study design; finite-variance means")
    if paired:info['difference_diagnostic']=describe(data[levels[0]]-data[levels[1]])
    elif all(len(x)>=3 and np.ptp(x)>0 for x in data.values()):
        lev=stats.levene(*data.values(),center='median')
        info['brown_forsythe_p']=float(lev.pvalue) if np.isfinite(lev.pvalue) else None
    if cfg.get("ordinary_anova"):
        if paired or not cfg.get("equal_variance_justification"):raise ValueError('ordinary ANOVA requires declared equal variance rationale')
        info['omnibus']=one_way(list(data.values()))
        peer=stats.f_oneway(*data.values())
        np.testing.assert_allclose([peer.statistic,peer.pvalue],[info['omnibus']['F'],info['omnibus']['p']])
    for j,(left,right) in enumerate(pairs):
        a,b=data[left],data[right]
        x=contrast(a,b,paired,alpha)
        x.update(left=left,right=right,unit=cfg['unit'],effect_bootstrap=bootstrap(a,b,paired,int(cfg['seed'])+j,1-alpha))
        peer=stats.ttest_rel(a,b) if paired else stats.ttest_ind(a,b,equal_var=False)
        if hasattr(peer,'confidence_interval'):
            np.testing.assert_allclose(x['ci_difference'],peer.confidence_interval(1-alpha),atol=1e-10)
        info['tests'].append(x)
    q=adjust([x['p'] for x in info['tests']],cfg.get('correction','holm'))
    for x,p in zip(info['tests'],q):
        x['adjusted_p']=p;x['reject']=bool(p<alpha)
        x['conclusion']='evidence for a nonzero mean difference' if p<alpha else 'insufficient evidence for a mean difference; equivalence not established'
        x['interval_scope']='individual contrast, unadjusted'
    return info
if __name__=='__main__':
    op,path,plan,dst=sys.argv[1:]
    result=run(Path(path),Path(plan))
    if op=='run':save(dst,result)
    elif op!='verify':raise ValueError('run|verify data.csv plan.json estimates.json')
    if load(dst)!=result:raise ValueError('replayed numbers, design, or conclusion differ')
    print('verified',result['ordered_ids'],[(x['method'],x['a_minus_b'],x['ci_difference'],x['adjusted_p'],x['effect_bootstrap']['valid']) for x in result['tests']])
