"""Compare declared roles with the browser's computed styles and the immutable baseline."""
import sys,copy,json,math
from pathlib import Path
from PIL import ImageColor
from svgtools import patch,preview,index,ET,static,geo,tag,sha,run
from contract import load,save
from regions import compare

def inspect(plan,out):
    spec=load(plan);rules=spec["styles"];report=[];masters={};issues=[]
    if len(set(x["name"] for x in spec["figures"]))!=len(spec["figures"]):raise ValueError("duplicate figure")
    for item in spec["figures"]:
        src=plan.parent/item["input"];dst=out/item["name"];png=dst.with_suffix(".png")
        f=ET.parse(src).getroot();g=ET.parse(dst).getroot();static(f);static(g)
        if geo(f)!=geo(g):issues.append([dst.name,"source geometry changed"])
        nodes=index(g);before=index(f)
        if set(nodes)!=set(before):issues.append([dst.name,"object inventory changed"])
        expected={x['id']:''.join(x['lines']) for x in item.get('labels',[])}
        for k,v in before.items():
            if tag(v)=='text' and ''.join(nodes[k].itertext())!=expected.get(k,''.join(v.itertext())):issues.append([dst.name,"changed text",k])
        mapped={}
        for role,ids in item["assets"].items():
            if role not in rules or len(ids)!=item["counts"][role]:raise ValueError("missing style or wrong role count")
            for k in ids:
                if k in mapped:raise ValueError("ambiguous asset "+k)
                mapped[k]=role
        if mapped!=item['apply']:issues.append([dst.name,'apply and role map disagree'])
        view=preview(dst,png);sizes=[view['width'],view['height']]
        orig=out/(dst.stem+'-original.png');old=preview(src,orig)
        if [old["width"],old["height"]]!=sizes:raise ValueError("canvas changed")
        if view["clipped"] or view["collisions"]:issues.append([dst.name,"label clipping or collision"])
        computed={x["id"]:x for x in view["objects"]};sample={}
        for k,role in mapped.items():
            data=computed[k];style=rules[role]
            if data["b"][2]<=data["b"][0] and data["b"][3]<=data["b"][1]:issues.append([dst.name,k,"invisible"])
            for field,want in style.items():
                if field in ('fill','stroke') and want!='none':
                    ok=ImageColor.getrgb(data[field])==ImageColor.getrgb(want)
                elif field=="stroke-width":ok=math.isclose(float(str(want).removesuffix('px')),float(data["weight"].removesuffix('px')))
                else:ok=nodes[k].get(field)==str(want)
                if not ok:issues.append([dst.name,k,"property mismatch",field])
            # Optional exact icon families require the same nonpositional shape signature.
            geom=[tag(nodes[k])]+[nodes[k].get(x) for x in ('r','rx','ry','width','height','d','points')]
            if role in spec.get('fixed_shape_roles',[]):
                if masters.setdefault(role,geom)!=geom:issues.append([dst.name,k,"master shape changed"])
            sample[k]=dict(role=role,geometry=geom,rendered=data)
        pixels=compare(orig,png,item["regions"],sizes,item.get("protected",[]))
        if pixels["unexpected_pixels"]:issues.append([dst.name,"outside regions",pixels["unexpected_pixels"]])
        report.append(dict(figure=dst.name,source=sha(src),output=sha(dst),assets=sample,pixels=pixels))
    save(out/'series-check.json',dict(issues=issues,figures=report,styles=rules,masters=masters))
    if issues:raise ValueError(issues)
    print('verified figures',len(report),'roles',list(rules),'outside pixels',[x['pixels']['unexpected_pixels'] for x in report])
if __name__=='__main__':
    op,plan,out=sys.argv[1:];plan,out=Path(plan),Path(out)
    if op=='run':run(plan,out)
    elif op!='verify':raise ValueError('run|verify plan.json output')
    inspect(plan,out)
