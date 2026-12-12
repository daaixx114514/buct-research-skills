"""Text-only, explicitly scoped editing. Preserve every non-target part including workbooks."""
from pathlib import Path
import sys,copy,os,tempfile
from zipfile import ZipFile
from lxml import etree as ET
from pptx import Presentation
from contract import load,save
from deck import digest
NS={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main'}

def parts(p):
    with ZipFile(p) as z:
        if z.testzip() or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("invalid package")
        if any(n.startswith('_xmlsignatures/') for n in z.namelist()):raise ValueError("cannot preserve signatures")
        return {k:z.read(k) for k in z.namelist()}

def replace(trees,op):
    shape=trees.xpath('.//p:sp[p:nvSpPr/p:cNvPr[@id=$target]]',namespaces=NS,target=str(op['shape_id']))
    if len(shape)!=1:raise ValueError("missing or ambiguous text shape")
    paras=shape[0].xpath('./p:txBody/a:p',namespaces=NS)
    if not 1<=op['paragraph']<=len(paras):raise ValueError('paragraph index')
    p=paras[op['paragraph']-1]
    if p.xpath('./a:br|./a:fld',namespaces=NS):raise ValueError("manual review for line breaks or fields")
    nodes=p.xpath('./a:r/a:t',namespaces=NS)
    raw=[n.text or '' for n in nodes];full=''.join(raw)
    src,dst=op['before'],op['after']
    if not src or src==dst or any(k in dst for k in '\r\n\t') or full!=op['paragraph_before'] or full.count(src)!=1:raise ValueError("stale or ambiguous source")
    start=full.index(src);end=start+len(src)
    offset=0;affected=[]
    for j,txt in enumerate(raw):
        lo=max(0,start-offset);hi=min(len(txt),end-offset)
        if lo<hi:affected.append((j,lo,hi))
        offset+=len(txt)
    chunks=op.get('replacement_runs')
    if chunks is None:
        if len(affected)!=1:raise ValueError("map replacement_runs explicitly across style boundaries")
        chunks=[dst]
    if len(chunks)!=len(affected) or ''.join(chunks)!=dst:raise ValueError('replacement run mismatch')
    for (j,lo,hi),chunk in zip(affected,chunks):
        nodes[j].text=raw[j][:lo]+chunk+raw[j][hi:]
    new=''.join(n.text or '' for n in nodes)
    if new!=full[:start]+dst+full[end:]:raise ValueError('bad edit')
    return dict(before=full,after=new,runs=[j+1 for j,_,_ in affected])

def expected(old,plan):
    data=parts(old);prs=Presentation(old);events=[];roots={}
    if digest(old.read_bytes())!=plan['source_sha256']:raise ValueError('wrong original')
    if not plan['edits']:raise ValueError('empty request')
    for op in plan['edits']:
        if not 1<=op['slide']<=len(prs.slides):raise ValueError('slide index')
        slide=prs.slides[op['slide']-1];name=str(slide.part.partname).lstrip('/')
        if slide.slide_id!=op['slide_id']:raise ValueError('slide order changed')
        if name not in roots:roots[name]=ET.fromstring(data[name],ET.XMLParser(resolve_entities=False,no_network=True))
        events.append(dict(slide=op['slide'],part=name,shape_id=op['shape_id'],paragraph=op['paragraph'],**replace(roots[name],op)))
    for name,root in roots.items():data[name]=ET.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
    return data,events

def verify(old,new,plan,report):
    want,events=expected(old,plan);actual=parts(new)
    if set(want)!=set(actual):raise ValueError('part inventory changed')
    mismatch=[n for n in want if want[n]!=actual[n]]
    if mismatch:raise ValueError('unexpected changes '+repr(mismatch))
    prs=Presentation(new)
    original=parts(old)
    changes={k:[digest(original[k]),digest(actual[k])] for k in original if original[k]!=actual[k]}
    save(report,dict(source=digest(old.read_bytes()),result=digest(new.read_bytes()),events=events,changed_parts=changes,
        slides=len(prs.slides),untouched=len(original)-len(changes)))
    print("checked",len(actual),"parts; changed",list(changes),"edits",events)

def run(old,new,plan,report):
    if new.resolve()==old.resolve() or new.exists():raise ValueError('use a new output name')
    expected_data,_=expected(old,plan)
    new.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=new.parent) as temp:
        tmp=Path(temp)/'candidate.pptx'
        with ZipFile(old) as src, ZipFile(tmp,'w') as dst:
            for info in src.infolist():dst.writestr(info,expected_data[info.filename])
        verify(old,tmp,plan,report)
        os.replace(tmp,new)
if __name__=='__main__':
    op,old,new,plan,report=sys.argv[1:]
    if len({Path(k).resolve() for k in [old,new,plan,report]})<4:raise ValueError('paths must be distinct')
    {'run':run,'verify':verify}[op](Path(old),Path(new),load(plan),Path(report))
