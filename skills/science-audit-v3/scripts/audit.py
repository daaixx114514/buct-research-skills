"""Scientific table audit. Run inspect first, then import from a case-specific recipe."""
from __future__ import annotations
import csv, hashlib, json, math, platform, shutil, sqlite3, sys, time
from pathlib import Path
from collections import Counter
from contextlib import closing, contextmanager
from importlib import metadata
import numpy as np
import pandas as pd

VERSION = "3.2.0"
def plain(x):
    if isinstance(x, pd.DataFrame): return plain(x.to_dict("records"))
    if isinstance(x, pd.Series): return plain(x.to_dict())
    if isinstance(x, dict): return {str(k):plain(v) for k,v in x.items()}
    if isinstance(x, (list,tuple,np.ndarray)): return [plain(v) for v in x]
    if isinstance(x, np.generic): return plain(x.item())
    if x is None or x is pd.NA or x is pd.NaT: return None
    if isinstance(x, float) and math.isnan(x): return None
    if isinstance(x, (Path,pd.Timestamp)): return str(x)
    return x

def save(p, x):
    p = Path(p)
    p.parent.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(plain(x), ensure_ascii=False, indent=2, allow_nan=False)
    tmp = p.with_suffix(p.suffix+".tmp")
    tmp.write_text(raw+"\n", encoding="utf8")
    tmp.replace(p)

def digest(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""): h.update(b)
    return h.hexdigest()

def read(p, sep=None, encoding="utf-8-sig", header=True, names=None, skip_blank=True, sheet=0, records=None, skiprows=0):
    """Retain original text including NA-like strings and leading zeroes."""
    p = Path(p)
    if not isinstance(skiprows,int) or skiprows<0: raise ValueError("skiprows must be nonnegative")
    if p.suffix.lower() in (".xlsx",".xls",".xlsm"):
        x=pd.read_excel(p,sheet_name=sheet,skiprows=skiprows,header=None,dtype=object,keep_default_na=False)
        if x.empty: raise ValueError(f"{p.name}: empty sheet")
        columns=list(map(str,x.iloc[0])) if header else names
        if not columns or len(set(columns))!=len(columns) or any(not c.strip() for c in columns):
            raise ValueError("Need unique nonblank spreadsheet fields")
        x=x.iloc[int(header):].copy()
        if x.empty: raise ValueError("No observations on sheet")
        x.columns=columns
        return x.reset_index(drop=True)
    if p.suffix.lower() in (".json",".jsonl",".ndjson"):
        if skiprows:raise ValueError("use records for JSON, skiprows for table headers")
        if p.suffix.lower()==".json":
            rows=json.loads(p.read_text(encoding=encoding))
            for key in records or []: rows=rows[key]
        else:
            rows=[json.loads(line) for line in p.read_text(encoding=encoding).splitlines() if line.strip()]
        if not isinstance(rows,list) or not rows or not all(isinstance(x,dict) for x in rows):
            raise ValueError("Provide the records=[...] key path to a nonempty list of objects")
        return pd.DataFrame.from_records(rows)
    sep = sep or ("\t" if p.suffix.lower()==".tsv" else ",")
    with p.open(encoding=encoding,newline="") as f:
        it = csv.reader(f, delimiter=sep, strict=True)
        for _ in range(skiprows):next(it,None)
        cols = next(it,[]) if header else names
        if not cols or any(not c.strip() for c in cols) or len(set(cols))!=len(cols):
            raise ValueError(f"{p.name}: absent, blank or repeated header; inspect file")
        rows = []
        for r in it:
            if not r and skip_blank: continue
            if len(r)!=len(cols): raise ValueError(f"{p.name}: width mismatch ending line {it.line_num}, got {len(r)} expected {len(cols)}")
            rows.append(r)
    if not rows: raise ValueError(f"{p.name}: empty table")
    return pd.DataFrame(rows, columns=cols)

def connect(p):
    db=sqlite3.connect(Path(p).resolve().as_uri()+"?mode=ro",uri=True,timeout=4)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return db

def quote(s): return '"'+s.replace('"','""')+'"'

def inspect(root):
    root=Path(root)
    if not root.is_dir(): raise FileNotFoundError(root)
    files={}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink(): continue
        d=files[p.relative_to(root).as_posix()]={}
        try:
            d.update(bytes=p.stat().st_size,sha256=digest(p))
            with p.open("rb") as f: head=f.read(4096)
            if head.startswith(b"SQLite format 3") or p.suffix.lower() in (".db",".sqlite",".sqlite3"):
                with closing(connect(p)) as db:
                    d["schema"]={}
                    for t,ddl in db.execute("SELECT name,sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'"):
                        d["schema"][t]={"ddl":ddl,"columns":db.execute("PRAGMA table_info("+quote(t)+")").fetchall()}
                        try: d["schema"][t]["n"]=db.execute("SELECT COUNT(*) FROM "+quote(t)).fetchone()[0]
                        except sqlite3.Error as e: d["schema"][t]["error"]=str(e)
            elif p.suffix.lower() in (".xls",".xlsx",".xlsm"):
                with pd.ExcelFile(p) as book:
                    d["sheets"]={name:book.parse(sheet_name=name,nrows=8,header=None,keep_default_na=False).astype(str).values.tolist() for name in book.sheet_names}
            elif p.suffix.lower() in (".csv",".tsv",".data",".txt",".json",".md",".yaml",".sql"):
                d["preview"]=head.decode("utf-8-sig",errors="replace")[:350]
                if p.name=="case.json":
                    c=json.loads(p.read_text(encoding="utf-8-sig"))
                    d.update(case_id=c.get("case_id"),contract=c.get("output_contract"),keys=list(c))
        except Exception as e: d["error"]=f"{type(e).__name__}: {e}"
    return files

def profile(df):
    rows=[]
    for col,s in df.items():
        v=pd.to_numeric(s,errors="coerce").astype(float)
        good=v[np.isfinite(v)]
        rows.append(dict(field=col,type=str(s.dtype),n=len(s),null=int(s.isna().sum()),
            blank=int(s.astype(str).str.strip().eq("").sum()),distinct=s.nunique(dropna=True),
            finite=len(good),min=good.min(),max=good.max(),mean=good.mean(),median=good.median(),sd=good.std(ddof=1)))
    return pd.DataFrame(rows)

def compare(a,b,cols,decimals=None):
    """Multiset equality keeps multiplicity, tolerates row reordering. Normalize types first."""
    def counter(df):
        v=df[cols].copy()
        if decimals is not None: v=v.round(decimals)
        return Counter(tuple(plain(list(r))) for r in v.itertuples(index=False,name=None))
    x,y=counter(a),counter(b)
    def diff(c): return [dict(values=list(k),copies=n) for k,n in c.items()]
    return dict(match=x==y,columns=cols,decimals=decimals,n_left=len(a),n_right=len(b),
                left_only=diff(x-y),right_only=diff(y-x))

def summarize(frame, groups, values):
    """Tidy descriptive statistics. No implicit complete-case filter."""
    groups=list(groups)
    parts=frame.groupby(groups[0] if len(groups)==1 else groups,dropna=False,sort=True,observed=True) if groups else [((),frame)]
    rows=[]
    for key,g in parts:
        keys=dict(zip(groups,key if isinstance(key,tuple) else (key,)))
        for field in values:
            x=pd.to_numeric(g[field],errors="raise").dropna().astype(float)
            if not np.isfinite(x).all(): raise ValueError("Non-finite value in "+field)
            n=len(x)
            rows.append(dict(**keys,metric=field,rows=len(g),n=n,missing=len(g)-n,
                mean=x.mean(),sd=x.std(ddof=1),median=x.median(),q1=x.quantile(.25),
                q3=x.quantile(.75),minimum=x.min(),maximum=x.max()))
    return pd.DataFrame(rows)

def fences(d,fields,by=(),k=1.5):
    """Per-column flags. Do not mutate or discard unusual observations."""
    rows=[]
    if not math.isfinite(k) or k<=0: raise ValueError("Require a positive IQR multiplier")
    parts=d.groupby(list(by),dropna=False,observed=True) if by else [((),d)]
    for _,g in parts:
        for col in fields:
            x=pd.to_numeric(g[col],errors="raise").dropna().astype(float)
            if not np.isfinite(x).all(): raise ValueError("Nonfinite "+col)
            a,b=x.quantile([.25,.75])
            lo,hi=a-k*(b-a),b+k*(b-a)
            ids=g.loc[x.index[(x<lo)|(x>hi)],"_rid"].tolist()
            rows.append(dict(group={s:g[s].iloc[0] for s in by},field=col,n=len(x),
                       q1=a,q3=b,k=k,lower=lo,upper=hi,flagged=ids,count=len(ids),
                       caution="small n" if len(x)<4 else "IQR zero" if a==b else None))
    return rows

def ratio(numer,denom):
    if not numer.index.equals(denom.index): raise ValueError("Misaligned ratio")
    a,b=numer.astype(float),denom.astype(float)
    bad=~np.isfinite(a)|~np.isfinite(b)|b.eq(0)
    y=a/b.mask(bad)
    bad=bad|~np.isfinite(y)
    return y.mask(bad),bad

def _stat(kind):
    """SQLite aggregate, independent of pandas quantile and std implementations."""
    import statistics
    class Metric:
        def __init__(self): self.v=[]
        def step(self,v):
            if v is not None:self.v.append(float(v))
        def finalize(self):
            if not self.v:return None
            if kind=="sd":return statistics.stdev(self.v) if len(self.v)>1 else None
            if kind=="avg":return statistics.fmean(self.v)
            x=sorted(self.v)
            h=(len(x)-1)*kind
            a,b=math.floor(h),math.ceil(h)
            return x[a]+(x[b]-x[a])*(h-a)
    return Metric

def check_summary(d,groups,values,stats):
    """Independent SQL reaggregation of cleaned values. Fail on omitted groups or changed denominators."""
    if not values or len(set(groups+values))!=len(groups+values): raise ValueError("Check dimensions")
    with closing(sqlite3.connect(":memory:")) as db:
        for name,kind in [("stdev_s","sd"),("p25",.25),("p50",.5),("p75",.75),("ref_mean","avg")]:
            db.create_aggregate(name,1,_stat(kind))
        keys=["g"+str(i) for i in range(len(groups))]
        table=d[groups+values].copy()
        table.columns=keys+["v"+str(i) for i in range(len(values))]
        table.to_sql("obs",db,index=False)
        prefix=",".join(keys)+"," if keys else ""
        suffix=" GROUP BY "+",".join(keys) if keys else ""
        rows=[]
        for i,col in enumerate(values):
            sql=f"SELECT {prefix} COUNT(*),COUNT(v{i}),ref_mean(v{i}),MIN(v{i}),MAX(v{i}),stdev_s(v{i}),p25(v{i}),p50(v{i}),p75(v{i}) FROM obs"+suffix
            for rec in db.execute(sql):
                n,valid,avg,low,high,sd,q1,median,q3=rec[len(keys):]
                rows.append(dict(zip(groups,rec),metric=col,rows=n,n=valid,missing=n-valid,
                                 mean=avg,minimum=low,maximum=high,sd=sd,q1=q1,median=median,q3=q3))
    ref=pd.DataFrame(rows)
    keys=groups+["metric"]
    fields=["rows","n","missing","mean","minimum","maximum","sd","median","q1","q3"]
    absent=[c for c in keys+fields if c not in stats]
    if absent or stats.duplicated(keys).any():
        return dict(match=False,checked=0,differences=[{"missing_fields":absent,"reason":"missing columns or duplicate key"}])
    both=ref.merge(stats[keys+fields],on=keys,how="outer",validate="1:1",indicator=True,suffixes=("_sql","_reported"))
    bad=both["_merge"].ne("both")
    for field in fields:
        left,right=(both[field+"_"+s].astype(float) for s in ["sql","reported"])
        bad|=~np.isclose(left,right,rtol=1e-10,atol=1e-12,equal_nan=True)
    return dict(match=not bad.any(),checked=len(both),fields=fields,differences=both.loc[bad].to_dict("records"))

class Run:
    def __init__(self,root,output,recipe):
        self.root=Path(root).resolve()
        self.out=Path(output).resolve()
        if self.out==self.root or self.root in self.out.parents: raise ValueError("Keep output outside input")
        self.out.mkdir(parents=True,exist_ok=True)
        self.start=time.monotonic()
        self.log=[]
        self.changes=[]
        self.raw=None
        self.case=json.loads((self.root/"case.json").read_text(encoding="utf-8-sig"))
        self.id=self.case["case_id"]
        self.code=Path(recipe)
        for src,target in [(Path(__file__),"audit.py"),(self.code,"run_case.py")]:
            if src.resolve()!=(self.out/target).resolve(): shutil.copyfile(src,self.out/target)
        versions={"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,"audit":VERSION}
        for m in ["numpy","pandas","scipy","matplotlib","scikit-learn","statsmodels","openpyxl","xlrd","jsonschema"]:
            try: versions[m]=metadata.version(m)
            except metadata.PackageNotFoundError: pass
        self.json("versions.json",versions)
        self.event("init",case_id=self.id)
        self.json("result.json",dict(case_id=self.id,status="partial",uncertainty=["analysis in progress"],sources=["case.json"]))

    def json(self,name,data): save(self.out/name,data)

    def table(self,name,frame):
        if not frame.columns.is_unique: raise ValueError("Duplicate columns: "+name)
        p=self.out/name
        p.parent.mkdir(parents=True,exist_ok=True)
        frame.to_csv(p,index=False,encoding="utf-8",lineterminator="\n")
        self.event("table",path=name,n=len(frame),fields=list(frame.columns),sha256=digest(p))
        return frame

    def event(self,step,**info):
        self.log.append(dict(step=step,seconds=round(time.monotonic()-self.start,4),**info))
        self.json("steps.json",self.log)

    @contextmanager
    def stage(self,name):
        self.event(name,state="started")
        try: yield
        except Exception as exc:
            why=f"{type(exc).__name__}: {exc}"
            self.event(name,state="failed",error=why)
            self.json("failure.json",dict(stage=name,error=why,case_id=self.id))
            raise
        self.event(name,state="done")

    def snapshot(self,rel):
        src=(self.root/rel).resolve()
        path=src.relative_to(self.root)
        dest=self.out/"raw"/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest)
        if digest(dest)!=digest(src): raise IOError("Snapshot mismatch")
        self.event("snapshot",file=str(path),sha256=digest(src))
        return dest

    def query(self,rel,sql,params=(),name="query"):
        """One read-only statement. Save SQL and bindings even on failure."""
        (self.out/(name+".sql")).write_text(sql,encoding="utf8")
        self.json(name+".params.json",params)
        try:
            with closing(connect(self.root/rel)) as db:
                deadline=time.monotonic()+30
                db.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
                cur=db.execute(sql,params)
                if not cur.description: raise ValueError("Expected tabular results")
                df=pd.DataFrame.from_records(cur.fetchall(),columns=[v[0] for v in cur.description])
            self.event("sql",source=rel,name=name,n=len(df),sha256=digest(self.root/rel))
            return self.table(name+".csv",df)
        except Exception as e:
            self.event("query_failed",source=rel,name=name,error=str(e))
            raise

    def begin(self,df,source):
        if self.raw is not None:raise ValueError("Use one Run per observation table")
        if df.empty or not df.columns.is_unique or "_rid" in df: raise ValueError("Need nonempty frame, unique fields and free _rid")
        data=df.copy().reset_index(drop=True)
        data.insert(0,"_rid",np.arange(1,len(data)+1))
        self.raw=data.copy()
        self.event("source",file=source,locator="_rid = 1-based data record excluding header",n=len(df))
        self.table("raw_records.csv",data)
        self.table("profile_before.csv",profile(df))
        return data

    def edit(self,d,mask,col,new,rule,action="replace"):
        if col=="_rid" or not rule.strip(): raise ValueError("Protected ID or missing reason")
        if not mask.index.equals(d.index) or mask.isna().any(): raise ValueError("Unresolved or misaligned mask")
        sel=d.loc[mask]
        if action=="replace":
            if isinstance(new,pd.Series): new=new.loc[mask]
            old=sel[col].tolist()
            d.loc[mask,col]=new
            after=d.loc[mask,col].tolist()
        elif action in ("exclude","flag"):
            old=sel[col].tolist() if col else [None]*len(sel)
            after=old if action=="flag" else [None]*len(sel)
        else: raise ValueError(action)
        for rid,a,b in zip(sel["_rid"],old,after):
            self.changes.append(dict(rid=rid,action=action,field=col,before=a,after=b,rule=rule))
        result=d.loc[~mask].copy() if action=="exclude" else d
        self.event("rule",rule=rule,action=action,field=col,affected=len(sel),before=len(d),after=len(result))
        if len(sel): self.json("changes.json",self.changes)
        return result

    def numeric(self,d,col,missing=("",),strict=True):
        text=d[col].astype("string").str.strip()
        null=text.isna()|text.isin(missing)
        x=pd.to_numeric(text.mask(null),errors="coerce").astype(float)
        bad=(~null & ~np.isfinite(x)).fillna(False)
        if not pd.api.types.is_object_dtype(d[col].dtype):
            d[col]=d[col].astype(object)
        self.edit(d,null,col,np.nan,"dictionary missing tokens "+repr(missing))
        if bad.any():
            self.edit(d,bad,col,None,"invalid or nonfinite numeric","flag")
            if strict: raise ValueError(f"{col}: inspect invalid values in changes.json")
            self.edit(d,bad,col,np.nan,"explicit invalid-to-null policy")
        target=x.mask(bad)
        for rid,a,b in zip(d["_rid"],d[col],target):
            if plain(a) is not None:
                self.changes.append(dict(rid=rid,action="cast",field=col,before=a,after=b,rule="numeric float64"))
        d[col]=target
        self.event("cast",field=col,datatype="float64",missing=int(null.sum()),invalid=int(bad.sum()))
        if bad.any(): self.json("changes.json",self.changes)
        return d

    def reconcile(self,d):
        """Replay from the immutable source by data-record ID. Check old and new values."""
        if self.raw is None:raise ValueError("begin() required")
        def same(a,b):
            a,b=plain(a),plain(b)
            if isinstance(a,bool)!=isinstance(b,bool):return False
            return a==b
        expected={row["_rid"]:row for row in self.raw.to_dict("records")}
        failures=[]
        for j,c in enumerate(self.changes):
            rid=c["rid"];col=c["field"];kind=c["action"]
            if rid not in expected:raise ValueError("Unknown or already excluded record "+str(rid))
            row=expected[rid]
            if col is not None and not same(row[col],c["before"]):
                failures.append(dict(rid=rid,field=col,event=j,expected=row[col],actual=c["before"]))
            if kind=="exclude":del expected[rid]
            elif kind in ("cast","replace"):row[col]=c["after"]
            elif kind!="flag":raise ValueError(kind)
        if not d.columns.is_unique or set(d)!=set(self.raw):
            raise ValueError("Original fields only. Join or derive in a separate analysis table")
        if not d["_rid"].is_unique or set(d["_rid"])!=set(expected):raise ValueError("Row accounting failed")
        for row in d.to_dict("records"):
            rid=row["_rid"]
            for col,v in expected[rid].items():
                if not same(v,row[col]):failures.append(dict(rid=rid,field=col,expected=v,actual=row[col]))
        self.json("reconciliation.json",dict(match=not failures,records=len(expected),cells=len(expected)*(len(d.columns)-1),
                                             events=len(self.changes),differences=failures))
        if failures:raise ValueError("Unlogged edits detected: "+str(failures[:3]))
        return True

    def clean(self,d):
        if d.empty: raise ValueError("No observations after cleaning")
        removed={c["rid"] for c in self.changes if c["action"]=="exclude"}
        if d._rid.duplicated().any() or set(d._rid)!=set(self.raw._rid)-removed:
            raise ValueError("Row accounting failed, check exclusions or join cardinality")
        self.reconcile(d)
        self.table("clean.csv",d)
        self._clean=d
        self._clean_hash=digest(self.out/"clean.csv")
        self.table("profile_after.csv",profile(d.drop(columns="_rid")))
        self.json("changes.json",self.changes)
        self.event("row_balance",raw=len(self.raw),excluded=len(removed),retained=len(d))
        return d

    def finish(self,result,required,artifacts):
        if hasattr(self,"_clean"):
            self.reconcile(self._clean)
            if self._clean_hash!=digest(self.out/"clean.csv"):raise ValueError("Clean table changed after reconciliation")
        for e in self.log:
            if e["step"]=="snapshot":
                if digest(self.out/"raw"/e["file"])!=e["sha256"] or digest(self.root/e["file"])!=e["sha256"]:
                    raise ValueError("Source drift: "+e["file"])
            elif e["step"]=="table" and digest(self.out/e["path"])!=e["sha256"]:
                raise ValueError("Table changed since generation: "+e["path"])
        if result.get("case_id")!=self.id: raise ValueError("case_id mismatch")
        missing=[k for k in required if k not in result]
        if missing: raise ValueError(f"Missing contract fields {missing}")
        for rel in artifacts:
            p=(self.out/rel).resolve()
            p.relative_to(self.out)
            if not p.is_file() or not p.stat().st_size: raise ValueError(f"Missing artifact {rel}")
        contract=self.case.get("output_contract",{})
        declared=[]
        if isinstance(contract,list) and all(isinstance(k,str) and k.isidentifier() for k in contract):
            declared=contract
        if isinstance(contract,dict):
            for key in ("required","required_fields","required_keys"):
                keys=contract.get(key)
                if isinstance(keys,list) and all(isinstance(k,str) for k in keys): declared.extend(keys)
        omitted=sorted(set(declared)-set(result))
        if omitted: raise ValueError(f"Missing case fields {omitted}")
        if isinstance(contract,dict) and (contract.get("type")=="object" or isinstance(contract.get("properties"),dict) and all(isinstance(v,(bool,dict)) for v in contract["properties"].values())):
            try: import jsonschema
            except ImportError:
                basic_schema(plain(result),contract)
                self.event("schema",status="offline subset only, review remaining constraints")
            else: jsonschema.validate(plain(result),contract)
        self.event("finalize",contract_fields=required,checked_files=artifacts)
        self.json("result.json",result)
        self.json("sha256.json",{p.relative_to(self.out).as_posix():digest(p) for p in sorted(self.out.rglob("*"))
                                if p.is_file() and p!=self.out/"sha256.json" and "__pycache__" not in p.parts})

def basic_schema(value,schema,path="$"):
    """Offline subset for simple contracts. Other constraints still need review."""
    if schema is False: raise ValueError(path+" disallowed")
    if not isinstance(schema,dict): return
    actual={dict:"object",list:"array",int:"integer",float:"number",str:"string",
            bool:"boolean",type(None):"null"}.get(type(value))
    expected=schema.get("type")
    allowed=expected if isinstance(expected,list) else [expected]
    if expected and actual not in allowed and not (actual=="integer" and "number" in allowed):
        raise ValueError(f"{path}: {actual} vs {expected}")
    if "const" in schema and value!=schema["const"]: raise ValueError(path+" unexpected constant")
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        if not schema.get("minimum",-math.inf)<=value<=schema.get("maximum",math.inf): raise ValueError(path+" outside range")
    if isinstance(value,str) and not schema.get("minLength",0)<=len(value)<=schema.get("maxLength",math.inf):
        raise ValueError(path+" invalid string length")
    if "enum" in schema and value not in schema["enum"]: raise ValueError(path+" outside enum")
    if isinstance(value,dict):
        for key in schema.get("required",[]):
            if key not in value: raise ValueError(path+" missing "+key)
        for key,v in value.items():
            child=schema.get("properties",{}).get(key,schema.get("additionalProperties",True))
            basic_schema(v,child,path+"."+key)
    if isinstance(value,list):
        if not schema.get("minItems",0)<=len(value)<=schema.get("maxItems",math.inf):
            raise ValueError(path+" invalid length")
        for i,v in enumerate(value): basic_schema(v,schema.get("items"),f"{path}[{i}]")

def verify(out):
    out=Path(out)
    hashes=json.loads((out/"sha256.json").read_text(encoding="utf8"))
    for rel,h in hashes.items():
        p=(out/rel).resolve()
        p.relative_to(out.resolve())
        if digest(p)!=h: raise ValueError("Changed artifact: "+rel)
    return len(hashes)

if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="inspect":
        data=inspect(sys.argv[2])
        save(sys.argv[3],data)
        if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf8",errors="backslashreplace")
        print(json.dumps(plain(data),ensure_ascii=False,indent=2)[:7000])
    elif len(sys.argv)==3 and sys.argv[1]=="verify":
        print("Verified files:",verify(sys.argv[2]))
    else: sys.exit("audit.py inspect INPUT INVENTORY.json | verify OUTPUT")
