"""Region-restricted comparison of two already registered, lossless renders."""
from PIL import Image,ImageChops,ImageDraw
from pathlib import Path
from contract import load,save
import hashlib,sys
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compare(original,final,boxes,size=None,protected=()):
    with Image.open(original) as im, Image.open(final) as dst:
        a,b=im.convert("RGBA"),dst.convert("RGBA")
    if a.size!=b.size:raise ValueError("register pages at identical dimensions")
    w,h=size or a.size
    mask=Image.new("L",a.size);draw=ImageDraw.Draw(mask)
    def convert(box):
        l,t,r,d=box
        if not 0<=l<r<=w or not 0<=t<d<=h:raise ValueError("bad region "+repr(box))
        return [round(l*a.width/w),round(t*a.height/h),round(r*a.width/w)-1,round(d*a.height/h)-1]
    for box in boxes:draw.rectangle(convert(box),fill=255)
    for box in protected:draw.rectangle(convert(box),fill=0)
    if mask.getextrema()[0]==255:raise ValueError('no protected pixels')
    bands=ImageChops.difference(a,b).split()
    mx=bands[0]
    for band in bands[1:]:mx=ImageChops.lighter(mx,band)
    changed=mx.point(lambda i:255 if i else 0)
    unexpected=ImageChops.subtract(changed,mask)
    return dict(source=sha(original),output=sha(final),size=list(a.size),changed_pixels=changed.histogram()[255],
        unexpected_pixels=unexpected.histogram()[255],unexpected_bounds=unexpected.getbbox(),protected_pixels=mask.histogram()[0],
        regions=boxes,protected=protected)
if __name__=='__main__':
    a,b,plan,report=map(Path,sys.argv[1:])
    c=load(plan);r=compare(a,b,c["regions"],c.get("size"),c.get("protected",[]))
    save(report,r);print(r)
    if r["unexpected_pixels"]:raise SystemExit("outside approved regions")
