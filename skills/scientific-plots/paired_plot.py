"""Paired change plot with source IDs linked to measured SVG paths in physical page units."""
from pathlib import Path
import csv,sys,re,hashlib,math,xml.etree.ElementTree as ET
from collections import Counter
import numpy as np
from scipy.stats import t
from plots import export,plt,COLORS
from contract import save,load
from PIL import Image

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(path,c):
    levels=c["levels"]
    if len(levels)!=2 or len(set(levels))!=2 or not c['unit'].strip():raise ValueError('two different levels and explicit unit required')
    groups={};omit=[]
    with path.open(encoding='utf-8-sig',newline='') as f:
        it=csv.DictReader(f,strict=True)
        if len(it.fieldnames)!=len(set(it.fieldnames)):raise ValueError('repeated header')
        for i,r in enumerate(it,1):
            if None in r or None in r.values():raise ValueError('wrong record width')
            k=r[c['id']].strip();g=r[c['group']].strip();v=r[c['value']].strip()
            if not k or g not in levels:raise ValueError(f'missing ID or bad level at {i}')
            pair=groups.setdefault(k,{})
            if g in pair:raise ValueError(f'duplicate visit at {i}')
            val=None if v in c['missing'] else float(v)
            if val is not None and not math.isfinite(val):raise ValueError(f'nonfinite data at {i}')
            pair[g]=(i,val)
    pairs=[]
    for k,group in sorted(groups.items()):
        absent=[g for g in levels if g not in group or group[g][1] is None]
        if absent:omit.append(dict(id=k,missing=absent));continue
        pairs.append(dict(id=k,source_rows=[group[g][0] for g in levels],values=[group[g][1] for g in levels]))
    if len(pairs)<2:raise ValueError('need two or more complete pairs')
    return pairs,omit

def summary(pairs):
    d=np.array([b-a for a,b in (x['values'] for x in pairs)])
    m=float(d.mean());e=float(d.std(ddof=1)/math.sqrt(len(d))*t.ppf(.975,len(d)-1))
    return {'n':len(pairs),'mean':m,'ci':[m-e,m+e],'delta':d.tolist()}

def make(path,c,out):
    pairs,omit=read(path,c);s=summary(pairs)
    left,right=c['levels'];unit=c['unit']
    label=c['label']+' ('+unit+')'
    fig,(a,b)=plt.subplots(1,2,figsize=(7.2,3.85),gridspec_kw={'width_ratios':[1.45,1]},layout='constrained')
    marks={}
    def line(ax,key,x,y,**kw):
        artist=ax.plot(x,y,**kw)[0];artist.set_gid(key)
        marks[key]=dict(axis=0 if ax is a else 1,x=list(x),y=list(y))
    for j,row in enumerate(pairs):
        line(a,'pair_'+str(j),[0,1],row['values'],color='#728498',lw=1.2,alpha=.72)
    for j,marker in enumerate(['o','s']):
        a.scatter([j]*len(pairs),[row['values'][j] for row in pairs],s=37,marker=marker,edgecolors='white',linewidth=.65,color=COLORS[j],zorder=3)
    a.set(xticks=[0,1],xticklabels=[left,right],xlim=(-.22,1.22),ylabel=label)
    b.axhline(0,color='#657486',ls='--',lw=.9)
    b.scatter(np.linspace(-.13,.13,len(pairs)),s['delta'],s=30,facecolor='white',edgecolor=COLORS[0],lw=1.2,zorder=3)
    line(b,'mean_ci',[1,1],s['ci'],lw=2.2,color=COLORS[1])
    line(b,'mean_bar',[.9,1.1],[s['mean']]*2,lw=3,color=COLORS[1])
    b.set(xticks=[0,1],xticklabels=['Pairs','Mean and 95% CI'],xlim=(-.42,1.55),ylabel=right+' − '+left+' ('+unit+')')
    for ax,title in [(a,'A    Matched observations'),(b,'B    Within-pair change')]:
        ax.grid(axis='y',alpha=.22);ax.set_axisbelow(True);ax.spines[['right','top']].set_visible(False)
        ax.set_title(title,loc='left',weight='bold',fontsize=11,pad=10)
        ax.margins(y=.14)
    fig.supxlabel(f"{len(pairs)} complete pairs   ·   {len(omit)} incomplete excluded",fontsize=9)
    # Freeze layout so every backend uses the recorded scale.
    fig.canvas.draw();fig.set_layout_engine('none')
    transforms=[]
    for ax in (a,b):
        x0,y0,w,h=ax.get_position().bounds
        transforms.append(dict(rect=[float(x0),float(y0),float(w),float(h)],xlim=list(ax.get_xlim()),ylim=list(ax.get_ylim())))
    q=export(fig,out,'paired',dpi=c['dpi']);plt.close(fig)
    if q['possible_clipping']:raise ValueError('review cropped labels '+str(q['possible_clipping']))
    caption=(f"A. Each line links the same {c['id']} across {left} and {right}. B. Open circles show {right} minus {left}. "
             f"Mean change {s['mean']:.4g} {unit}, two-sided 95% Student t interval [{s['ci'][0]:.4g}, {s['ci'][1]:.4g}] {unit}. "
             f"Complete pairs n = {s['n']}. Excluded incomplete pairs n = {len(omit)}. Independent pairs and approximately normal differences assumed.")
    (out/'caption.txt').write_text(caption+'\n',encoding='utf8')
    save(out/'binding.json',dict(pairs=pairs,excluded=omit,stats=s,marks=marks,transforms=transforms,source=digest(path),plan=c,
        hashes={k:digest(out/k) for k in ['paired.png','paired.svg','paired.pdf','caption.txt','paired.qa.json']}))

def verify(path,c,out):
    r=load(out/'binding.json');pairs,omit=read(path,c);s=summary(pairs)
    for key,x in [('pairs',pairs),('excluded',omit),('stats',s),('plan',c),('source',digest(path))]:
        if r[key]!=x:raise ValueError('changed '+key)
    tree=ET.parse(out/'paired.svg');root=tree.getroot()
    W,H=map(float,root.attrib['viewBox'].split()[2:])
    marks={'pair_'+str(i):(0,[0,1],row['values']) for i,row in enumerate(pairs)}
    marks.update(mean_ci=(1,[1,1],s['ci']),mean_bar=(1,[.9,1.1],[s['mean']]*2))
    if set(marks)!=set(r['marks']):raise ValueError("mark inventory mismatch")
    for key,(axis,x,y) in marks.items():
        if r['marks'][key]!=dict(axis=axis,x=x,y=y):raise ValueError("wrong binding "+key)
        nodes=root.findall(".//*[@id='"+key+"']/{http://www.w3.org/2000/svg}path")
        if len(nodes)!=1:raise ValueError('missing or ambiguous '+key)
        node=nodes[0]
        if node.get('transform') or any(k in node.get('style','') for k in ['display: none','visibility: hidden']):raise ValueError('transformed or hidden mark')
        d=node.attrib['d'];coords=re.findall(r'[-+]?(?:\d*\.)?\d+(?:[Ee][-+]?\d+)?',d)
        if len(coords)!=4 or not re.fullmatch(r'\s*M\s+[^A-Za-z]+\s*L\s+[^A-Za-z]+\s*',d):raise ValueError('unexpected path '+key)
        z=r['transforms'][axis];x0,y0,w,h=z['rect'];lo,hi=z['xlim'];bot,top=z['ylim']
        expected=[[W*(x0+w*(a-lo)/(hi-lo)),H*(1-y0-h*(b-bot)/(top-bot))] for a,b in zip(x,y)]
        if not np.allclose(np.array(coords,float).reshape(2,2),expected,rtol=0,atol=.001):raise ValueError("wrong SVG geometry "+key)
    with Image.open(out/'paired.png') as im:
        im.load()
        if any(abs(dx-c['dpi'])>.1 for dx in im.info['dpi']) or im.convert('L').getextrema()[0]>230:raise ValueError('blank image or wrong dpi')
    for name,h in r['hashes'].items():
        if h!=digest(out/name):raise ValueError('changed '+name)
    print('verified SVG endpoints',len(marks)*2,'complete pairs',s['n'],'excluded',omit,'mean and CI',s['mean'],s['ci'])
if __name__=='__main__':
    op,src,plan,dest=sys.argv[1:];args=Path(src),load(plan),Path(dest)
    if op=='run':make(*args)
    elif op!='verify':raise ValueError('run|verify observations.csv plan.json out')
    verify(*args)
