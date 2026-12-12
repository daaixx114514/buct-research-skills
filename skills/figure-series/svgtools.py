"""Targeted SVG patches with preserved editability, source hashes and browser measurement."""
from pathlib import Path
import sys,re,hashlib,copy,math,shutil,subprocess
import xml.etree.ElementTree as ET
from contract import load,save
NS="http://www.w3.org/2000/svg"
ET.register_namespace("",NS);ET.register_namespace("xlink","http://www.w3.org/1999/xlink")
def tag(x):return x.tag.rsplit("}",1)[-1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def styleprop(node,k,v):
    node.set(k,str(v))
    css=[a for a in node.get("style","").split(";") if a.split(":")[0].strip()!=k and a.strip()]
    if k in ("font-size","stroke-width") and re.fullmatch(r"[\d.]+",str(v)):v=str(v)+"px"
    node.set("style",";".join(css+[k+":"+str(v)+" !important"]))
def index(root):
    pairs=[(n.get("id"),n) for n in root.iter() if n.get("id")]
    if len(dict(pairs))!=len(pairs):raise ValueError("nonunique SVG ids")
    return dict(pairs)
def static(root):
    for n in root.iter():
        if tag(n) in ("script","foreignObject","animate","set"):raise ValueError("static SVG only")
        for k,v in n.attrib.items():
            if k.lower().startswith("on") or (k.endswith("href") and not v.startswith(("#","data:image/"))):raise ValueError("inline approved assets first")
def geo(root):
    keys="id x y x1 y1 x2 y2 width height r rx ry cx cy d points transform marker-start marker-end viewBox".split()
    return [[tag(n)]+[n.get(k) for k in keys] for n in root.iter() if tag(n) not in ("text","tspan")]
def patch(path,spec,dest):
    root=ET.parse(path).getroot();static(root)
    before=geo(root);elements=index(root);edits=[];defined=spec.get("styles",{})
    for key,style in spec.get("apply",{}).items():
        node=elements[key];old=dict(node.attrib)
        for k,v in defined[style].items():
            if k not in ("fill","stroke","stroke-width","stroke-linecap","stroke-linejoin","font-family","font-size","font-weight","opacity","stroke-dasharray"):raise ValueError("style only "+k)
            styleprop(node,k,v)
        edits.append(dict(id=key,role=style,before=old,after=dict(node.attrib)))
    for change in spec.get("labels",[]):
        n=elements[change["id"]]
        if tag(n)!="text":raise ValueError("expected text node")
        old="".join(n.itertext())
        if old!=change["before"]:raise ValueError("unexpected original: "+old)
        lines=change["lines"]
        if not lines or any(not line for line in lines):raise ValueError("empty replacement")
        if list(n) and not change.get("rebuild"):raise ValueError("nested tspan: approve explicit rebuild or patch individual runs")
        for ch in list(n):n.remove(ch)
        n.text=None
        for k in ("x","y","font-size","font-family","text-anchor"):
            if k in change:
                if k in ("x","y"):n.set(k,str(change[k]))
                else:styleprop(n,k,change[k])
        if len(lines)==1:n.text=lines[0]
        else:
            for j,line in enumerate(lines):
                span=ET.SubElement(n,"{"+NS+"}tspan",x=n.get("x","0"),dy="0" if not j else str(change.get("leading","1.22em")))
                span.text=line
        edits.append(dict(id=change["id"],before=old,after=lines))
    if geo(root)!=before:raise ValueError("geometry changed")
    dest.parent.mkdir(exist_ok=True,parents=True)
    ET.ElementTree(root).write(dest,encoding="utf-8",xml_declaration=True)
    actual=ET.parse(dest).getroot();lookup=index(actual)
    if geo(actual)!=before:raise ValueError("serialized geometry mismatch")
    for ch in spec.get("labels",[]):
        if "".join(lookup[ch["id"]].itertext())!="".join(ch["lines"]):raise ValueError(ch["id"])
    return dict(input_sha256=sha(path),output_sha256=sha(dest),geometry_unchanged=True,changes=edits)
def preview(src,png):
    """Use installed Chromium for actual style and label bounding boxes."""
    root=ET.parse(src).getroot();static(root)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        exe=next((shutil.which(a) for a in ("chromium","google-chrome","chromium-browser","chrome") if shutil.which(a)),None)
        if not exe and Path("C:/Program Files/Google/Chrome/Application/chrome.exe").exists():exe="C:/Program Files/Google/Chrome/Application/chrome.exe"
        browser=pw.chromium.launch(headless=True,executable_path=exe)
        page=browser.new_page(viewport={"width":1600,"height":1100},device_scale_factor=2,offline=True)
        page.route("**/*",lambda route:route.abort())
        page.set_content('<body style="margin:0">'+ET.tostring(root,encoding="unicode")+'</body>')
        page.evaluate("document.fonts.ready")
        result=page.evaluate("""() => {
        const svg=document.querySelector("svg"),box=svg.getBoundingClientRect();
        function bounds(n) {const b=n.getBoundingClientRect();return [b.left-box.left,b.top-box.top,b.right-box.left,b.bottom-box.top]}
        const text=[...svg.querySelectorAll("text")].filter(n=>n.getBoundingClientRect().width>0).map(n=>({id:n.id,text:n.textContent,b:bounds(n),family:getComputedStyle(n).fontFamily,size:getComputedStyle(n).fontSize}));
        const objects=[...svg.querySelectorAll("[id]")].map(n=>({id:n.id,b:bounds(n),fill:getComputedStyle(n).fill,stroke:getComputedStyle(n).stroke,weight:getComputedStyle(n).strokeWidth}));
        let collisions=[],clipped=[];
        for(let i=0;i<text.length;i++){let a=text[i].b;
         if(a[0]<0||a[1]<0||a[2]>box.width||a[3]>box.height)clipped.push(text[i].id);
         for(let j=0;j<i;j++){let b=text[j].b;
         if(Math.min(a[2],b[2])-Math.max(a[0],b[0])>0.5 && Math.min(a[3],b[3])-Math.max(a[1],b[1])>0.5)collisions.push([text[i].id,text[j].id]);}}
        return {width:box.width,height:box.height,text,objects,collisions,clipped}
        }""")
        page.locator("svg").first.screenshot(path=str(png),omit_background=True)
        browser.close();return result
def run(plan,out):
    d=load(plan);out.mkdir(parents=True,exist_ok=True);audit={};master={}
    for item in d["figures"]:
        name=item["name"];src=plan.parent/item["input"]
        if Path(name).name!=name or not name.endswith(".svg") or name in audit:raise ValueError(name)
        dst=out/name
        if dst.resolve()==src.resolve():raise ValueError("keep source")
        spec={"styles":d.get("styles",{}),**item}
        rec=audit[name]=patch(src,spec,dst)
        if item.get("preview",True):
            try:rec["render"]=preview(dst,dst.with_suffix(".png"))
            except Exception as e:rec["preview_error"]=str(e)
        if set(item.get("assets",{}))!=set(item.get("counts",{})):raise ValueError("asset/count roles disagree")
        for role,ids in item.get("assets",{}).items():
            if any(i not in index(ET.parse(dst).getroot()) for i in ids):raise ValueError("missing asset")
            if len(set(ids))!=len(ids):raise ValueError("repeated asset ID")
            if len(ids)!=item["counts"][role]:raise ValueError("count mismatch")
            master.setdefault(role,[]).append(dict(file=name,objects=ids,source=item["input"],count=len(ids)))
    save(out/"style-map.json",dict(styles=d.get("styles",{}),figures=d["figures"],assets=master))
    save(out/"audit.json",audit)
    for name,r in audit.items():
        v=r.get("render",{})
        print(name,len(r["changes"]),"changes",r.get("preview_error",""),"bounds",v.get("clipped"),v.get("collisions"))
if __name__=="__main__":run(*map(Path,sys.argv[1:]))
