"""Page-bound excerpts and visual crops from an actual PDF. Pages start at one."""
from pathlib import Path
import sys,hashlib
from contract import load,save
import fitz
import re
def extract(pdf,out,crops):
    names=[item["name"].casefold() for item in crops]
    if len(set(names))!=len(names) or any(re.fullmatch(r"page-\d+\.png",name) for name in names):
        raise ValueError("crop names must be unique and separate from page previews")
    out.mkdir(parents=True,exist_ok=True)
    pages=[];refs=[]
    with fitz.open(pdf) as doc:
        for i,page in enumerate(doc,1):
            blocks=[dict(bbox=list(b[:4]),text=b[4],block=b[5]) for b in page.get_text("blocks",sort=True) if b[6]==0]
            pages.append(dict(page=i,rect=list(page.rect),blocks=blocks,needs_visual_read=sum(len(b["text"]) for b in blocks)<75))
            page.get_pixmap(matrix=fitz.Matrix(.9,.9)).save(str(out/f"page-{i:03}.png"))
        for x in crops:
            if not 1<=x["page"]<=len(doc):raise ValueError("page index")
            p=doc[x["page"]-1];r=fitz.Rect(x["bbox"])
            if r.is_empty or not p.rect.contains(r):raise ValueError("outside page")
            name=x["name"]
            if Path(name).name!=name or not name.endswith(".png"):raise ValueError("name")
            p.get_pixmap(clip=r,matrix=fitz.Matrix(3,3),alpha=False).save(str(out/name))
            refs.append(dict(**x,crop_sha256=hashlib.sha256((out/name).read_bytes()).hexdigest()))
    save(out/"source-index.json",dict(source=pdf.name,sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),pages=pages,crops=refs))
if __name__=="__main__":extract(Path(sys.argv[1]),Path(sys.argv[2]),load(sys.argv[3]) if len(sys.argv)>3 else [])
