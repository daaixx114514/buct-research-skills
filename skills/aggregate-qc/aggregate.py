"""Canonicalize long-form aggregate transcriptions without statistical imputation."""
import csv,sys,unicodedata,re,json,collections
from decimal import Decimal as D,InvalidOperation
from pathlib import Path
from contract import load,save,inventory
def norm(s):return unicodedata.normalize("NFKC",str(s)).strip().replace("−","-")
def clean(rows,cfg):
    changes=[];buckets=collections.defaultdict(list);warnings=[]
    m,u,v=cfg["metric"],cfg["unit"],cfg["value"]
    required=set(cfg["key"]+[m,u,v])
    if not rows or not required<=rows[0].keys() or not cfg["key"]:raise ValueError("empty table or wrong mapping")
    fields=collections.Counter()
    def log(i,k,a,b,why):
        changes.append(dict(record=i,field=k,original=a,canonical=b,rule=why));fields[(k,why)]+=1
    for i,raw in enumerate(rows,1):
        if None in raw or any(x is None for x in raw.values()):raise ValueError(f"ragged record {i}")
        row=dict(raw)
        for k in cfg.get("normalize",[]):
            a=raw[k];b=norm(a)
            b=cfg.get("aliases",{}).get(k,{}).get(b,b)
            if a!=b:log(i,k,a,b,"explicit normalization")
            row[k]=b
        spec=cfg["metrics"].get(row[m]);x=norm(row[v]);unit=norm(row[u]);bad=None
        if spec and unit not in spec["units"]:log(i,u,raw[u],None,"unknown or absent unit")
        if not spec:bad="unknown metric"
        elif x in spec.get("missing",cfg.get("missing",[""])):
            bad="missing:"+x
            if unit in spec["units"]:
                row[u]=spec["canonical"]
                if row[u]!=raw[u]:log(i,u,raw[u],row[u],"unit mapping for absent value")
            else:bad="unknown unit with missing value:"+unit
        elif unit not in spec["units"]:bad="unknown unit:"+unit
        else:
            if spec.get("decimal_comma"):x=x.replace(",",".")
            try:
                if not re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?",x):raise InvalidOperation
                factor,offset=spec["units"][unit]
                value=D(x)*D(str(factor))+D(str(offset))
                if not value.is_finite():raise InvalidOperation
                row[u]=spec["canonical"];row[v]=str(value)
                if row[u]!=raw[u]:log(i,u,raw[u],row[u],"unit mapping")
                if row[v]!=raw[v]:log(i,v,raw[v],row[v],f"x*{factor}+{offset}")
                if not D(str(spec.get("min","-Infinity")))<=value<=D(str(spec.get("max","Infinity"))):
                    bad="outside canonical range"
                if spec.get("integer") and value!=value.to_integral_value():bad="nonintegral count"
            except InvalidOperation:bad="invalid numeric:"+x
        if bad:
            log(i,v,raw[v],None,bad);row[v]=""
        key=tuple(row[k] for k in cfg["key"])
        if not all(a.strip() for a in key):bad="incomplete key";log(i,"key",key,None,bad);key=(*key,i)
        buckets[key].append((i,row,bad))
    out=[];review=[];crosswalk=[]
    for key,items in buckets.items():
        def signature(t):
            _,r,err=t
            return (err,tuple((k,D(a) if k==v and not err else a) for k,a in r.items() if k not in cfg.get("ignore_for_duplicate",[])))
        conflict=len({signature(t) for t in items})>1
        for j,(i,row,err) in enumerate(items):
            if conflict or (err and (err=="incomplete key" or not err.startswith("missing:") or cfg.get("missing_action")!="retain")):
                status="conflict" if conflict else "review"
                review.append(dict(record=i,raw=rows[i-1],candidate=row,reason=err,status=status,key=key))
            elif j and cfg.get("collapse_identical",False):
                status="duplicate";log(i,"key",key,items[0][0],"identical after normalization")
            else:
                status="retain";out.append(row)
            crosswalk.append(dict(record=i,key=key,decision=status,output_record=len(out) if status=="retain" else None))
    counts=dict(collections.Counter(x["decision"] for x in crosswalk))
    assert sum(counts.values())==len(rows)
    qc=dict(input=len(rows),output=len(out),counts=counts,duplicate_groups=sum(len(g)>1 for g in buckets.values()),
            issues=[dict(field=k,reason=w,count=n) for (k,w),n in fields.items()],
            blanks_after={k:sum(not r[k].strip() for r in out) for k in rows[0]})
    return out,dict(qc=qc,changes=changes,review=review,lineage=crosswalk)
if __name__=="__main__":
    path,rules,out=map(Path,sys.argv[1:]);cfg=load(rules)
    with path.open(encoding=cfg.get("encoding","utf-8-sig"),newline="") as f:
        reader=csv.DictReader(f,delimiter=cfg.get("delimiter",","),strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames):raise ValueError("ambiguous header")
        rows=list(reader)
    data,a=clean(rows,cfg)
    save(out/"audit.json",a);save(out/"rules.json",cfg)
    with (out/"clean.csv").open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(data)
    print(json.dumps(a["qc"],ensure_ascii=False))
