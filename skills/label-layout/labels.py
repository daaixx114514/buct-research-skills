"""Fit supplied exact lines to approved slots using browser measurements. Never abbreviate."""
from pathlib import Path
from svgtools import run,patch,preview,ET,static,index,geo,tag,sha
from regions import compare
from contract import load,save
import math,sys,copy

def inside(b,slot,margin=0):
    return b[0]>=slot[0]+margin and b[1]>=slot[1]+margin and b[2]<=slot[2]-margin and b[3]<=slot[3]-margin
def overlap(a,b):
    return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])
def process(plan,out,fit):
    d=load(plan);out.mkdir(exist_ok=True,parents=True);results=[]
    if len(set(z['name'] for z in d['figures']))!=len(d['figures']):raise ValueError('repeated output')
    for item in d['figures']:
        src=plan.parent/item['input'];dst=out/item['name']
        if not dst.resolve().is_relative_to(out.resolve()) or dst.resolve()==src.resolve():raise ValueError('unsafe output')
        base=ET.parse(src).getroot();static(base)
        cfg=copy.deepcopy(item);labels=cfg['labels']
        if len({x['id'] for x in labels})!=len(labels):raise ValueError('repeated target')
        original=out/(dst.stem+'-source.png');old=preview(src,original)
        size=[old['width'],old['height']]
        if list(map(float,base.get('viewBox','').replace(',',' ').split()))!=[0.,0.,*size]:raise ValueError('map slot coordinates to CSS pixels first')
        for x in labels:
            if x.get('text-anchor','middle')!='middle':raise ValueError('centered text only')
            if x['id'] not in index(base) or ''.join(index(base)[x['id']].itertext())!=x['before']:raise ValueError('source mismatch')
            if len(x['lines'])!=len(x['languages']) or not all(line.strip() for line in x['lines']):raise ValueError('each supplied line needs a language')
            if any(line!=line.strip() or '  ' in line for line in x['lines']):raise ValueError('preserve explicit spaces with custom layout')
            if not inside(x['slot'],[0,0,*size]):raise ValueError('slot outside page')
            if fit:
                l,t,r,b=x['slot'];x['x']=(l+r)/2;x['y']=(t+b)/2;x['text-anchor']='middle'
                x['font-size']=x['max_size'];x['leading']='1.25em'
        dest=dst.with_suffix('.png');problems=[]
        for step in range(6 if fit else 1):
            if fit:patch(src,cfg,dst)
            cur=preview(dst,dest);objects={x['id']:x for x in cur['text']};problems=[]
            if [cur['width'],cur['height']]!=size:raise ValueError("resized")
            if cur['clipped'] or cur['collisions']:problems.append(['page',cur['clipped'],cur['collisions']])
            for x in labels:
                curtext=objects[x['id']];box=curtext['b'];l,t,r,b=x['slot']
                if curtext['text']!=''.join(x['lines']):raise ValueError('rendered text mismatch')
                if not x['min_size']<=float(curtext['size'].removesuffix('px'))<=x['max_size']:raise ValueError('font outside limits')
                if not inside(box,x['slot'],1):
                    problems.append([x['id'],'slot',box])
                    if fit:
                        k=min(1.,(r-l-4)/(box[2]-box[0]),(b-t-4)/(box[3]-box[1]))
                        new=max(x['min_size'],math.floor(x['font-size']*k*10)/10)
                        x['y']=(t+b)/2-((box[1]+box[3])/2-x['y'])*new/x['font-size']
                        x['font-size']=new
                if any(overlap(box,area) for area in item.get('protected',[])):problems.append([x['id'],'protected'])
            if fit and item.get('uniform_size'):
                common=min(x['font-size'] for x in labels)
                for x in labels:
                    if common<x['min_size']:raise ValueError('shared size below allowed minimum')
                    if x['font-size']!=common:
                        prev=objects[x['id']]['b'];l,t,r,b=x['slot']
                        x['y']=(t+b)/2-((prev[1]+prev[3])/2-x['y'])*common/x['font-size']
                        x['font-size']=common
                        problems.append('remeasure shared size')
            if not fit and item.get('uniform_size') and len({objects[x['id']]['size'] for x in labels})!=1:problems.append("inconsistent size")
            if not problems:break
        final=ET.parse(dst).getroot();static(final)
        if geo(final)!=geo(base):problems.append('nontext geometry')
        expected={x['id']:x['lines'] for x in labels};before=index(base);after=index(final)
        if set(before)!=set(after):problems.append('object inventory')
        for k,a in before.items():
            if tag(a)!='text':continue
            b=after[k]
            if k in expected:
                lines=[''.join(v.itertext()) for v in b] if list(b) else [b.text]
                if lines!=expected[k]:problems.append([k,'wrong line content or order'])
            elif ''.join(a.itertext())!=''.join(b.itertext()):problems.append([k,'unauthorized change'])
        px=compare(original,dest,[x['slot'] for x in labels],size,item.get('protected',[]))
        if px['unexpected_pixels']:problems.append(['outside',px['unexpected_pixels']])
        results.append(dict(file=dst.name,source_sha256=sha(src),output_sha256=sha(dst),measurements=cur['text'],
             targets=[dict(id=x['id'],original=x['before'],lines=x['lines'],languages=x['languages'],slot=x['slot']) for x in labels],
             raster=px,problems=problems))
        save(out/'label-check.json',results)
        if problems:raise ValueError(problems)
        print(dst.name,'labels',[(x['id'],x['size'],x['b']) for x in cur['text']],'outside',px['unexpected_pixels'])
if __name__=='__main__':
    op,plan,out=sys.argv[1:]
    if op not in ('run','verify'):raise ValueError('run|verify plan.json output')
    process(Path(plan),Path(out),op=='run')
