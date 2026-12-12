"""Dictionary-directed wide/long import, reversible cell map, and independent accounting."""
import sys, csv, hashlib, json, platform, statistics, collections
from decimal import Decimal as D, localcontext
from pathlib import Path
from datetime import datetime,timezone
from contract import load, save
from aggregate import clean,norm

def table(path,encoding='utf-8-sig',sep=','):
    with path.open(encoding=encoding,newline='') as f:
        rr=csv.DictReader(f,delimiter=sep,strict=True)
        h=rr.fieldnames
        if not h or len(set(h))!=len(h) or not all(k.strip() for k in h):raise ValueError("empty or ambiguous header")
        rows=list(rr)
        if not rows or any(None in r or None in r.values() for r in rows):raise ValueError("empty or ragged table")
    return h,rows

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def prepare(raw,c):
    m,u,v=c["metric"],c["unit"],c["value"]
    wide=c.get("wide",{})
    rows=[];loc=[];issues=[]
    for i,r in enumerate(raw,1):
        base={k:x for k,x in r.items() if k not in wide}
        edits={}
        for k in c.get("casefold",[]):
            x=norm(base[k]).casefold()
            if x!=base[k]:edits[k]=[base[k],x,"NFKC, trim, casefold"]
            base[k]=x
        for k,fmt in c.get("timestamps",{}).items():
            dt=datetime.strptime(base[k],fmt)
            if dt.tzinfo is None:raise ValueError(f"record {i} missing UTC offset in {k}")
            new=dt.astimezone(timezone.utc).isoformat()
            if new!=base[k]:edits[k]=[base[k],new,"UTC"]
            base[k]=new
        for col,spec in (wide or {v:None}).items():
            row=base.copy()
            if spec is not None:
                if set(base)&{m,u,v}:raise ValueError("ambiguous wide mapping")
                row.update({m:spec["metric"],u:spec["unit"],v:r[col]})
            token=norm(r[col])
            metric=c.get("aliases",{}).get(m,{}).get(norm(row[m]),norm(row[m]))
            rules=c["metrics"].get(metric,{})
            kinds=rules.get("missing_kinds",c.get("missing_kinds",{}))
            category=kinds.get(token)
            if token in rules.get("missing",c.get("missing",[""])):category=category or "unspecified"
            if category is not None:
                if token not in rules.get("missing",c.get("missing",[""])):raise ValueError("missing kind outside declared tokens")
                row[v]=token
            loc.append(dict(record=len(rows)+1,source_record=i,source_field=col,original=r[col],missing_kind=category,key_edits=edits))
            rows.append(row)
    return rows,loc

def quality(rows,c,links):
    v=c["value"];m=c["metric"];out={}
    for metric in c["metrics"]:
        pairs=[(i,D(x[v])) for i,x in enumerate(rows,1) if x[m]==metric and x[v]!=""]
        values=[x for i,x in pairs]
        item=dict(n=len(values),zeros=sum(x==0 for x in values),iqr_flags=[],rule="linear quantiles, 1.5 IQR, warning only")
        if len(values)>=4:
            lo,med,hi=statistics.quantiles(values,n=4,method='inclusive')
            low=lo-D("1.5")*(hi-lo);high=hi+D("1.5")*(hi-lo)
            item.update(fences=[str(low),str(high)],iqr_flags=[i for i,x in pairs if x<low or x>high])
        else:item["rule"]="n < 4, skipped"
        out[metric]=item
    return dict(by_metric=out,by_field={k:dict(blank=sum(not a[k].strip() for a in rows),denominator=len(rows),
        rate=sum(not a[k].strip() for a in rows)/len(rows) if rows else None) for k in c["_fields"]},
        source_missing=dict(collections.Counter(x["missing_kind"] for x in links if x["missing_kind"] is not None)))

def build(path,rules):
    c=load(rules)
    header,raw=table(path,c.get('encoding','utf-8-sig'),c.get("delimiter",","))
    expanded,links=prepare(raw,c)
    fields=list(expanded[0])
    if set(c.get("ignore_for_duplicate",[]))&set(c["key"]+[c["metric"],c["unit"],c["value"]]):raise ValueError("cannot ignore values, units or keys")
    with localcontext() as ctx:
        ctx.prec=100
        rows,a=clean(expanded,c)
        seen=set()
        for line in a["lineage"]:
            x=links[line["record"]-1];x.update(line)
            if line["decision"]=="retain":
                j=line["output_record"]
                if j in seen:raise ValueError("non-unique output locator")
                seen.add(j)
                x["canonical"]=rows[j-1][c["value"]]
        if seen!=set(range(1,len(rows)+1)):raise ValueError("lineage gaps")
        qa=quality(rows,dict(c,_fields=fields),links)
    a.update(source_records=len(raw),source_fields=header,source_sha256=digest(path),rules_sha256=digest(rules),
             cells=links,profile=qa,python=platform.python_version())
    return fields,rows,a
def run(path,rules,out,check=False):
    fields,rows,a=build(path,rules)
    cleanfile=out/"clean.csv";report=out/"audit.json"
    if not check:
        if path.resolve() in (cleanfile.resolve(),report.resolve()) or rules.resolve() in (cleanfile.resolve(),report.resolve()):raise ValueError("would overwrite input")
        out.mkdir(exist_ok=True,parents=True)
        with cleanfile.open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
        save(report,a)
    with cleanfile.open(encoding='utf8',newline='') as f:
        rd=csv.DictReader(f);actual=list(rd)
        if rd.fieldnames!=fields or actual!=rows:raise ValueError("table differs from rule replay")
    audit=load(report)
    if audit!=json.loads(json.dumps(a,allow_nan=False)):raise ValueError("audit differs from source replay")
    totals=collections.Counter(x["decision"] for x in audit["cells"])
    if sum(totals.values())!=a["source_records"]*max(1,len(load(rules).get("wide",{}))) or totals["retain"]!=len(actual):raise ValueError("independent count failed")
    if audit["qc"]["blanks_after"]!={k:sum(not r[k].strip() for r in actual) for k in fields}:raise ValueError("blank counts disagree")
    print("verified",a["source_records"],"records",len(a["cells"]),"cells",dict(totals),a["profile"]["source_missing"])
if __name__=='__main__':
    op,*args=sys.argv[1:]
    if op not in ('run','verify') or len(args)!=3:raise SystemExit("pipeline.py run|verify SOURCE RULES OUT")
    run(*map(Path,args),check=op=='verify')
