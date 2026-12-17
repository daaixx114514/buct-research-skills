"""Scientific result checks. Standalone Python 3.10+. See SKILL.md for calls."""
import ast, hashlib, json, math, sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

def need(ok, what):
    if not ok:
        raise ValueError(what)

def load(path):
    def unique(pairs):
        obj = dict(pairs)
        need(len(obj) == len(pairs), "duplicate JSON key")
        return obj
    def invalid(value):
        raise ValueError("nonfinite JSON number: " + value)
    def finite(value):
        v = float(value)
        return v if math.isfinite(v) else invalid(value)
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=invalid, parse_float=finite)

def sha(path):
    with Path(path).open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda:f.read(1 << 18), b""):
            h.update(block)
        return h.hexdigest()

def close(x, y, tol=1e-8):
    if x is None or y is None:
        return x is None and y is None
    if isinstance(x, bool) or isinstance(y, bool):
        return type(x) == type(y) and x == y
    return math.isfinite(float(x)) and math.isfinite(float(y)) and math.isclose(
        float(x), float(y), rel_tol=0, abs_tol=tol)

def contrast(left, right, a, b, unit="", digits=4):
    """Return a single signed comparison. Arguments correspond to left minus right."""
    a, b = Decimal(str(a)), Decimal(str(b))
    need(a.is_finite() and b.is_finite(), "undefined contrast")
    d = a-b
    value = f"{abs(d):.{digits}f}"
    if d and Decimal(value) == 0:
        value = f"{abs(d):.4g}"
    return (f"{left}与{right}相同" if not d else
            f"{left}比{right}{'高' if d>0 else '低'} {value} {unit}".rstrip())

def decision(p, alpha=0.05):
    need(not isinstance(p, bool) and 0 <= p <= 1 and 0 < alpha < 1, "invalid p or alpha")
    return "拒绝零假设" if p < alpha else "不能拒绝零假设"

def exact(extreme, total, p, *, tol=1e-8):
    need(type(extreme) is int and type(total) is int and 0 <= extreme <= total and total>0,
         "invalid enumeration counts")
    need(close(p,extreme/total,tol), "probability differs from enumerated fraction")

def association(r, p=None, alpha=0.05):
    """Direction of the estimate and inferential decision are separate."""
    need(not isinstance(r,bool) and math.isfinite(r) and -1<=r<=1,"invalid correlation")
    side = "正相关" if r>0 else "负相关" if r<0 else "相关系数为零"
    if p is None:return side
    decision(p,alpha)
    if p>=alpha:return "关联证据不足（点估计为"+side+"）"
    need(r!=0,"zero correlation and significant p: review method")
    return "有"+side+"证据"

def layout_scatter(ax, points, margin=5):
    """Move an obstructing legend, keeping the original scatter coordinates and bounds."""
    import numpy as np
    fig=ax.figure
    leg=ax.get_legend()
    points=np.asarray(list(points),dtype=float).reshape((-1,2))
    if not len(points):return "empty"
    def check():
        fig.canvas.draw()
        xy=ax.transData.transform(points)
        need(np.isfinite(xy).all() and all(ax.bbox.contains(*x) for x in xy),"points outside axes: inspect scaling and limits")
        if leg is None:return True
        box=leg.get_window_extent()
        return all(fig.bbox.contains(*corner) for corner in box.get_points()) and not any(
            box.padded(margin*fig.dpi/72).contains(*x) for x in xy)
    if check():return "clear"
    if not hasattr(leg,"set_loc"):
        need(False,"move legend outside axes and render again (Matplotlib <3.8)")
    leg.set_in_layout(True)
    leg.set_loc("center left")
    leg.set_bbox_to_anchor((1.015,.5),transform=ax.transAxes)
    if check():return "moved"
    if len(fig.axes)==1 and not fig.get_layout_engine():
        width=leg.get_window_extent().width/fig.bbox.width
        right=1-width-.06
        if right>ax.get_position().x0+.25:
            p=ax.get_position()
            ax.set_position([p.x0,p.y0,right-p.x0,p.height])
    need(check(),"unresolved legend: enlarge canvas, set constrained layout and render again")
    return "moved"

def keyed(rows, keys):
    if hasattr(rows,"to_dict"):
        rows=rows.to_dict("records")
    keys=list(keys)
    need(keys and len(set(keys))==len(keys),"distinct keys required")
    def make(row):
        key=tuple(row[k] for k in keys)
        need(all(x is not None and str(x).strip() and not isinstance(x,bool)
                 and (not isinstance(x,float) or math.isfinite(x)) for x in key),"empty or invalid key")
        return key
    out={}
    for row in rows:
        k=make(row)
        need(k not in out,"duplicate result key "+str(k))
        out[k]=row
    return out

def cover(rows, expected, keys, numeric=(), text=(), tol=1e-8):
    """Use a separately computed expected grid. Preserve ID types, normalize them before calling."""
    a,b=keyed(rows,keys),keyed(expected,keys)
    need(a.keys()==b.keys(),f"different key sets missing={list(b.keys()-a.keys())[:4]} extra={list(a.keys()-b.keys())[:4]}")
    for k in b:
        for col in numeric:
            need(close(a[k][col],b[k][col],tol),f"{k} {col}: {a[k][col]} != {b[k][col]}")
        for col in text:
            need(type(a[k][col])==type(b[k][col]) and a[k][col]==b[k][col],f"{k} {col}: wrong label")
    return len(a)

def compare_sources(left,right,columns):
    """Two-sided multiset difference after explicit type, precision and unit conversion."""
    columns=list(columns)
    need(columns,"choose comparison columns")
    def records(rows):
        if hasattr(rows,"to_dict"): rows=rows.to_dict("records")
        return Counter(tuple(row[c] for c in columns) for row in rows)
    a,b=records(left),records(right)
    return a-b,b-a

def axis(ax, *, xlabels=None, ylabel=None, xlabel=None, points=None, tol=1e-8):
    """Inspect a Matplotlib axis before saving; points is a list of data-coordinate (x,y) pairs."""
    if xlabels is not None:
        need([t.get_text() for t in ax.get_xticklabels()]==list(xlabels),"category order or labels")
    if xlabel is not None: need(ax.get_xlabel()==xlabel,"x label or unit")
    if ylabel is not None: need(ax.get_ylabel()==ylabel,"y label or unit")
    if points is not None:
        from matplotlib.collections import PathCollection
        import numpy as np
        found=[(float(x),float(y)) for c in ax.collections if isinstance(c,PathCollection) and c.get_visible()
               for x,y in c.get_offsets()]
        want=list(map(tuple,points))
        need(len(found)==len(want) and np.isfinite(found).all() and np.isfinite(want).all()
             and np.allclose(sorted(found),sorted(want),atol=tol,rtol=0),"scatter points or counts differ")

        return layout_scatter(ax,found)

def check_case(src, out, *, required=(), files=(), sentences=(), report="report.md"):
    src,out=Path(src),Path(out).resolve()
    case,r=load(src/"case.json"),load(out/"result.json")
    need(isinstance(r,dict) and type(r.get("case_id"))==type(case["case_id"]) and
         r.get("case_id")==case["case_id"],"case_id")
    spec=case.get("output_contract")
    fields=list(required)
    if isinstance(spec,list) and all(isinstance(k,str) and k.isidentifier() for k in spec):fields+=spec
    if isinstance(spec,dict):
        for k in ("required","required_fields","required_keys"):
            v=spec.get(k)
            if isinstance(v,list) and all(isinstance(x,str) for x in v):fields+=v
        # A field tree is checked only when the task explicitly describes a result object.
        if "case_id" in spec and "properties" not in spec and "required" not in spec:
            def check_keys(obj,template,path):
                need(isinstance(obj,dict),"expected object "+path.rstrip("."))
                for key in template:
                    need(isinstance(obj,dict) and key in obj,"missing "+path+key)
                    if isinstance(template[key],dict) and template[key] and "type" not in template[key]:
                        check_keys(obj[key],template[key],path+key+".")
            check_keys(r,spec,"")
        if spec.get("type")=="object" and "properties" in spec:
            import jsonschema
            def local(obj):
                if isinstance(obj,dict):
                    for k,v in obj.items():
                        if k in ("$ref","$dynamicRef","$recursiveRef"):need(str(v).startswith("#"),"nonlocal schema reference")
                        local(v)
                elif isinstance(obj,list):
                    for child in obj:local(child)
            local(spec)
            jsonschema.validate(r,spec)
    need(not set(fields)-set(r),"missing top-level keys "+str(set(fields)-set(r)))
    def artifact(rel):
        p=(out/rel).resolve()
        need(out in p.parents and p.is_file() and p.stat().st_size>0,"missing or external "+str(rel))
        return p
    hashes={}
    for rel in files:
        p=artifact(rel)
        hashes[str(rel)]=sha(p)
        if p.suffix.lower()==".py":ast.parse(p.read_text("utf-8-sig"))
    if sentences:
        body=artifact(report).read_text("utf-8-sig")
        for s in sentences:need(s and s in body,"missing verified sentence "+s)
    return dict(case_id=r["case_id"],explicit_keys=sorted(set(fields)),files=hashes)

if __name__=="__main__":
    if len(sys.argv)<3:raise SystemExit("proof.py INPUT OUTPUT [required relative files ...]")
    print(json.dumps(check_case(sys.argv[1],sys.argv[2],files=sys.argv[3:]),ensure_ascii=False))
