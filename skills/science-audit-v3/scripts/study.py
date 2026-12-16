"""One Python recipe per question. All methods use actual frames and preserve row identity."""
from pathlib import Path
from contextlib import contextmanager
import json, shutil, sys, re
import numpy as np
import pandas as pd
from audit import Run, read, plain, compare, summarize, check_summary, fences, ratio, digest, verify
from display import picture, describe

def one(frame, **filters):
    """A scalar row selected by keys; never rely on group order."""
    out=frame
    for key,value in filters.items():
        out=out.loc[out[key].isna() if pd.isna(value) else out[key].eq(value)]
    if len(out)!=1: raise ValueError(f"Expected exactly one row for {filters}, got {len(out)}")
    return plain(out.to_dict("records")[0])

def finite(x):
    if x is None or pd.isna(x): return "—"
    return f"{x:.6g}"

def md(v):
    return str(v).replace("|","\\|").replace("\n"," ")

def require_columns(frame,columns):
    missing=set(columns)-set(frame)
    if missing: raise ValueError(f"Unknown fields {sorted(missing)}. Available {list(frame)}")

class Study(Run):
    def __init__(self,root,out,recipe,title,units=None):
        if Path(out).exists() and any(Path(out).iterdir()):
            raise ValueError("Use a fresh output directory")
        super().__init__(root,out,recipe)
        self.title=title
        self.units=units or {}
        self.sources=[]
        self.warnings=[]
        self.errors=[]
        self.blocks=[]
        self.artifacts=[]
        self.results={}
        self.labels=set(["clean","raw_records","profile_before","profile_after","report","result","facts","steps","rules","changes","versions","reconciliation","sha256","case","coverage","progress","execution","run_case"])
        self.proofs={}
        self.figures=[]
        self.figure_hashes={}
        self.frames={}
        self.statements=[]
        self.claims=[]
        self.n_recorded=0
        for mod in ("study.py","display.py","analysis.py","infer.py"):
            shutil.copyfile(Path(__file__).with_name(mod),self.out/mod)
        self.source("case.json")
        if (self.root/"task.md").is_file(): self.source("task.md")
        self.json("rules.json",dict(units=self.units,case_dictionary=self.case.get("dictionary"),recipe="run_case.py"))
        self.checkpoint()

    def named(self,label):
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]*",label) or label in self.labels:
            raise ValueError("Use distinct simple file stems: "+str(label))
        self.labels.add(label)

    @property
    def status(self):
        return "partial" if self.errors else "review" if self.warnings else "complete"

    def source(self,rel):
        rel=(self.root/rel).resolve().relative_to(self.root).as_posix()
        if rel not in self.sources:
            self.snapshot(rel)
            self.sources.append(rel)
        return self.out/"raw"/rel

    def checkpoint(self):
        self.json("result.json",dict(case_id=self.id,status="partial",sources=self.sources,
                 available=self.artifacts,uncertainty=self.errors+self.warnings+["Contract not finalized"]))
        self.json("progress.json",dict(case_id=self.id,ready=self.artifacts,issues=self.errors+self.warnings))

    @contextmanager
    def optional(self,label):
        """Continue independent steps and retain real failures."""
        try:
            with self.stage(label): yield
        except Exception as exc:
            self.errors.append(f"{label}: {type(exc).__name__}: {exc}")
            self.checkpoint()

    def align(self,frame,aliases,name="fields"):
        """Resolve declared alternatives one-to-one. Never infer units or fuzzy matches."""
        self.named(name)
        if not frame.columns.is_unique:raise ValueError("Duplicate source header")
        def norm(x):return " ".join(str(x).split())
        candidates={}
        rename={}
        errors=[]
        for dest,allowed in aliases.items():
            if isinstance(allowed,str):allowed=[allowed]
            permitted={norm(v) for v in [dest,*allowed]}
            matches=[col for col in frame if norm(col) in permitted]
            candidates[dest]=matches
            if len(matches)!=1:
                errors.append(f"{dest}: expected one source, found {matches}")
            elif matches[0] in rename:
                errors.append(f"{matches[0]} maps to multiple fields")
            else:rename[matches[0]]=dest
        mapping=dict(candidates=candidates,resolved=rename,unmapped=[k for k in frame if k not in rename],errors=errors)
        self.json(name+".mapping.json",mapping)
        self.artifacts.append(name+".mapping.json")
        if errors:raise ValueError("Field dictionary mismatch: "+" | ".join(errors))
        result=frame.rename(columns=rename)
        if not result.columns.is_unique:raise ValueError("Ambiguous target names")
        self.event("align",file=name+".mapping.json",resolved=rename)
        return result

    def load(self,rel,aliases=None,**opts):
        with self.stage("import"):
            frame=read(self.source(rel),**opts)
            self.event("reader",file=str(rel),options=opts,columns=list(frame))
            if aliases:frame=self.align(frame,aliases)
            return self.begin(frame,str(rel))

    def sql(self,name,db,sql,params=()):
        self.named(name)
        db=str(db)
        self.source(db)
        frame=self.query(db,sql,params,name)
        self.results[name]=dict(n=len(frame),file=name+".csv",sql=name+".sql",params=name+".params.json",source=db)
        self.artifacts.extend([name+".sql",name+".params.json",name+".csv"])
        if frame.empty:self.warnings.append(name+" returned zero rows")
        self.blocks.append(f"### SQL · {name}\n\n`{db}` → [{name}.sql]({name}.sql) · {len(frame)} rows · [{name}.csv]({name}.csv)")
        return frame

    def crosscheck(self,name,left,right,cols,decimals=None):
        self.named(name)
        require_columns(left,cols);require_columns(right,cols)
        diff=compare(left,right,cols,decimals)
        diff["unmatched_counts"]=[sum(i["copies"] for i in diff[side]) for side in ("left_only","right_only")]
        self.json(name+".json",diff)
        self.artifacts.append(name+".json")
        self.results[name]={k:v for k,v in diff.items() if k not in ("left_only","right_only")}
        self.results[name]["details"]=name+".json"
        if not diff["match"]:self.warnings.append(name+" mismatch; inspect "+name+".json")
        self.blocks.append(f"**{name}** · {len(left)} vs {len(right)} records including multiplicities, left/right excess copies {diff['unmatched_counts']}. [Differences]({name}.json)")
        return diff

    def enrich(self,name,d,right,on,source,require_match=True):
        """Attach an annotated lookup. Do not turn unmatched keys into row loss."""
        self.named(name)
        keys=[on] if isinstance(on,str) else list(on)
        require_columns(d,keys+["_rid"]);require_columns(right,keys)
        overlaps=(set(right)&set(d))-set(keys)
        if overlaps:raise ValueError(f"Rename ambiguous lookup columns {overlaps}")
        invalid=right[keys].isna().any(axis=1)|right[keys].astype(str).apply(lambda x:x.str.strip().eq("")).any(axis=1)
        duplicated=right.duplicated(keys,keep=False)
        ledger=dict(keys=keys,left=len(d),right=len(right),source=source,
                    invalid_keys=plain(right.loc[invalid,keys]),conflicts=plain(right.loc[duplicated,keys]))
        self.json(name+".join.json",ledger)
        if (invalid|duplicated).any():raise ValueError(name+": invalid or repeated lookup key; inspect join ledger")
        joined=d.merge(right,on=keys,how="left",sort=False,validate="many_to_one",indicator=True)
        if not joined._rid.equals(d.reset_index(drop=True)._rid):raise ValueError("join changed observation IDs")
        rem=right[keys].merge(d[keys].drop_duplicates(),on=keys,how="left",indicator=True)
        ledger.update(unmatched_rids=joined.loc[joined._merge=="left_only","_rid"].tolist(),
                      unused_keys=plain(rem.loc[rem._merge=="left_only",keys]),retained=len(joined))
        self.json(name+".join.json",ledger)
        self.results[name]=ledger
        self.artifacts.append(name+".join.json")
        if ledger["unmatched_rids"]:
            msg=f"{name}: {len(ledger['unmatched_rids'])} unmatched rows"
            if require_match:raise ValueError(msg)
            self.warnings.append(msg)
        return joined.drop(columns="_merge").set_axis(d.index)

    def prepare(self,d,numeric,keys=(),drop_reason=None,bounds=None):
        """Use a mapping field -> missing codes or a list of measured fields."""
        with self.stage("clean"):
            require_columns(d,list(numeric)+list(keys))
            exact=d.duplicated([k for k in d if k!="_rid"],keep="first")
            if drop_reason:
                d=self.edit(d,exact,None,None,drop_reason,"exclude")
            else:self.edit(d,exact,None,None,"extra exact copy; retain absent exclusion rule","flag")
            if isinstance(numeric,(list,tuple)): numeric={k:[""] for k in numeric}
            for k,missing in numeric.items(): self.numeric(d,k,missing=tuple(missing))
            for k,(lo,hi) in (bounds or {}).items():
                mask=d[k].notna()&~d[k].between(lo,hi)
                self.edit(d,mask,k,None,f"outside [{lo}, {hi}], retained","flag")
                if mask.any():self.warnings.append(f"{k}: {int(mask.sum())} outside stated bounds")
            if keys:
                ks=list(keys)
                mask=d.duplicated(ks,keep=False)|d[ks].isna().any(axis=1)|d[ks].astype(str).apply(lambda x:x.str.strip().eq("")).any(axis=1)
                self.edit(d,mask,None,None,"blank or repeated business key","flag")
                if mask.any(): self.warnings.append(f"{int(mask.sum())} blank or repeated keys in {ks}")
            self.results["exact_extra"]=int(exact.sum())
            return d

    def clean(self,d):
        super().clean(d)
        self.n_recorded=len(self.changes)
        self.results["counts"]=dict(raw=len(self.raw),retained=len(d),excluded=len(self.raw)-len(d))
        self.artifacts.extend(["clean.csv","raw_records.csv","changes.json","reconciliation.json","profile_before.csv","profile_after.csv"])
        self.checkpoint()
        return d.copy()

    def derive(self,d,name,values,formula,unit=""):
        if name in d or not formula.strip() or not values.index.equals(d.index):raise ValueError("check derived column or index")
        if pd.api.types.is_numeric_dtype(values) and not np.isfinite(values.dropna().astype(float)).all():
            raise ValueError("nonfinite derived values; handle undefined observations explicitly")
        d=d.copy();d[name]=values
        self.units[name]=unit
        self.event("derive",column=name,formula=formula,unit=unit,undefined_rids=d.loc[values.isna(),"_rid"].tolist())
        return d

    def frame(self,name,d,rule):
        self.named(name)
        if "_rid" not in d or not d._rid.is_unique or not d._rid.isin(self._clean._rid).all():raise ValueError("check retained IDs")
        filename=name+".csv"
        self.table(filename,d)
        removed=self._clean.loc[~self._clean._rid.isin(d._rid),"_rid"].tolist()
        self.event("analysis_frame",name=name,rule=rule,removed_rids=removed,n=len(d))
        self.artifacts.append(filename)
        return d

    def summary(self,name,d,groups,values,iqr=1.5):
        self.named(name)
        groups=list(groups);values=list(values)
        with self.stage("describe-"+name):
            if d.empty:raise ValueError("empty analysis frame")
            require_columns(d,groups+values+["_rid"])
            if any(not pd.api.types.is_numeric_dtype(d[k]) for k in values):
                raise ValueError("parse each measure using numeric before summarizing")
            s=summarize(d,groups,values)
            check=check_summary(d,groups,values,s)
            self.json(name+".check.json",check)
            if not check["match"]:raise ValueError("independent aggregation mismatch")
            self.table(name+".csv",s)
            self.artifacts.extend([name+".csv",name+".check.json"])
            self.results[name]=plain(s)
            # Keep the actual population, including rows with missing measurements.
            self.frames[name]=(list(groups),d[["_rid"]+groups+values].copy())
            self.proofs[name]=dict(checked=check["checked"],fields=check["fields"],records=len(d),groups=groups,measures=values)
            tags=[]
            if iqr is not None:
                tags=fences(d,values,groups,iqr)
                for t in tags:
                    part=d
                    for k,v in t["group"].items():part=part.loc[part[k].isna() if pd.isna(v) else part[k].eq(v)]
                    z=part[t["field"]]
                    without=z[~part._rid.isin(t["flagged"])]
                    t.update(mean=z.mean(),valid_without=without.count(),mean_without=without.mean())
                self.json(name+".iqr.json",tags)
                self.artifacts.append(name+".iqr.json")
                bad={rid for t in tags for rid in t["flagged"]}
                self.proofs[name]["flagged_rows"]=len(bad)
            head=[f"### {name} · {len(d)} records",f"[Table]({name}.csv) · [SQL reaggregation]({name}.check.json) · {len(s)} group/measure combinations"]
            if tags:head.append(f"{len(bad)} distinct rows flagged using {iqr} × IQR within the specified groups, retained. [Fences, IDs and sensitivity]({name}.iqr.json)")
            text=["| "+" / ".join(groups or ["Group"])+" | Measure | Unit | Valid / total | Missing | Mean | Sample SD | Median [Q1, Q3] | Min … max |","|---|---|---|---:|---:|---:|---:|---:|---:|"]
            for row in plain(s)[:20]:
                g=" / ".join(md(row[k]) for k in groups) or "All"
                f=row["metric"]
                text.append(f"| {g} | {md(f)} | {md(self.units.get(f,''))} | {row['n']} / {row['rows']} | {row['missing']} | {finite(row['mean'])} | {finite(row['sd'])} | {finite(row['median'])} [{finite(row['q1'])}, {finite(row['q3'])}] | {finite(row['minimum'])} … {finite(row['maximum'])} |")
            if len(s)>20:text.append("\nFirst 20 rows shown. Full table linked above.")
            self.blocks.append("\n\n".join(head)+"\n\n"+"\n".join(text))
            self.checkpoint()
            return s

    def model(self,name,d,kind,fields,**opts):
        from analysis import analyze
        self.named(name)
        with self.stage("model-"+name):
            res=analyze(d,dict(name=name,kind=kind,fields=fields,**opts),self)
            self.results[name]=res
            self.json(name+".json",res)
            self.artifacts.append(name+".json")
            self.blocks.append(f"### {name}\n\n"+describe(res)+f"\n\n[Method, estimates and sample IDs]({name}.json)")
            return res

    def plot(self,name,d,groups,y,x=None,labels=None,reference=None):
        self.named(name)
        with self.stage("plot-"+name):
            if reference is not None:
                original_groups,frame=self.frames[reference]
                cols=["_rid"]+list(groups)+[y]+([x] if x else [])
                if original_groups!=list(groups):raise ValueError("Plot grouping differs from "+reference)
                require_columns(frame,cols)
                if not frame._rid.is_unique or not d._rid.is_unique:raise ValueError("Plot reference requires unique observation IDs")
                diff=compare(frame,d,cols)
                self.json(name+".alignment.json",diff)
                if not diff["match"]:raise ValueError("Plot input mismatch with "+reference+"; check IDs, groups and values")
                self.artifacts.append(name+".alignment.json")
            s=summarize(d,groups,[y])
            caption=picture(self,d,s,dict(groups=groups,values=[y],labels=labels or {},units=self.units,
                          plot=dict(kind="scatter" if x else "interval",x=x,y=y)),stem=name)
            files=[name+ext for ext in (".png",".svg","_data.csv")]
            self.artifacts.extend(files)
            self.results[name]=dict(caption=caption,files=files,reference=reference)
            self.figure_hashes.update({f:digest(self.out/f) for f in files})
            self.blocks.append(f"![{name}]({name}.png)\n\n{caption} [Data]({files[-1]}) · [SVG]({files[1]})")
            self.figures.extend(files[:2])
            return files[0]

    def claim(self,label,frame,where,field,unit=""):
        """Bind a named fact to a persisted row, later check it again from disk."""
        source=self.out/(frame+".csv")
        if not source.exists():raise ValueError("No source table "+frame)
        if label in self.results or label in self.labels:raise ValueError("Repeated fact name "+label)
        tab=pd.read_csv(source,dtype={k:str for k in where},keep_default_na=False,float_precision="round_trip")
        row=one(tab,**{k:str(v) for k,v in where.items()})
        v=row[field]
        if v=="":v=None
        elif not isinstance(v,(int,float)):v=float(v)
        self.labels.add(label)
        self.results[label]=v
        self.claims.append(dict(label=label,value=v,unit=unit,source=source.name,where=where,column=field))
        return v

    def say(self,template):
        """Render a checked sentence from numeric table facts, e.g. 'Mean {m:.3f} MPa.'"""
        from string import Formatter
        from decimal import Decimal,ROUND_HALF_UP,localcontext
        fields=[k for _,k,_,_ in Formatter().parse(template) if k is not None]
        allowed={c["label"]:c["value"] for c in self.claims}
        if not fields or not all(k in allowed and allowed[k] is not None for k in fields):
            raise ValueError("Use nonmissing named numeric claims for each sentence")
        with localcontext() as ctx:
            ctx.rounding=ROUND_HALF_UP
            values={k:(allowed[k] if isinstance(allowed[k],int) else Decimal(str(allowed[k]))) for k in fields}
            sentence=template.format_map(values)
        self.statements.append(dict(text=sentence,fields=fields,template=template,rounding="decimal half up"))
        return sentence

    def deliver(self,result,required,conclusion,limits,files=(),report=None,links=None):
        """Match original case fields. Optional links map output key paths to named numeric facts."""
        with self.stage("verify"):
            if not conclusion.strip() or not limits or isinstance(limits,str):raise ValueError("Provide interpretation and limitations")
            result=plain(result)
            result.setdefault("case_id",self.id)
            if result.get("status") in ("success","ok","complete","completed") and self.errors:
                raise ValueError("Unresolved execution errors cannot be reported as success")
            for path,fact in (links or {}).items():
                node=result
                for k in path.split("."):node=node[int(k)] if isinstance(node,list) else node[k]
                v=self.results[fact]
                if node!=v or type(node)==bool:raise ValueError("Contract value disconnected from fact "+path)
            if self.n_recorded!=len(self.changes) and hasattr(self,"_clean"):
                raise ValueError("Finish cleaning before creating analysis frames")
            for filename,expected in self.figure_hashes.items():
                if digest(self.out/filename)!=expected:raise ValueError("Figure or plotting data changed: "+filename)
            for filename in [str(x) for x in files]:
                if filename.lower().endswith((".svg",".png")) and filename not in self.figures:
                    self.figures.append(filename)
            if self.figures:
                import matplotlib.image as mpimg
                from xml.etree import ElementTree
                for f in self.figures:
                    f=str(f)
                    if f.lower().endswith(".png"):
                        im=mpimg.imread(self.out/f)
                        if min(im.shape[:2])<100 or not np.ptp(im[:,:,:3]):raise ValueError("blank or tiny figure")
                    else:ElementTree.parse(self.out/f)
            if hasattr(self,"_clean"):
                self.reconcile(self._clean)
            self.artifacts=list(dict.fromkeys(self.artifacts+[str(x) for x in files]))
            self.json("execution.json",dict(case_id=self.id,status=self.status,
                environment=json.loads((self.out/"versions.json").read_text(encoding="utf8")),
                inputs={k:digest(self.out/"raw"/k) for k in self.sources},
                counts=self.results.get("counts",{}),aggregates=self.proofs,
                queries=[{k:x[k] for k in ("source","name","n")} for x in self.log if x["step"]=="sql"],
                stages=[{k:v for k,v in x.items() if k!="seconds"} for x in self.log if x["step"] in ("rule","cast","derive","analysis_frame","row_balance","query_failed")],
                issues=self.errors+self.warnings,table_links=links or {},
                recipe="python -B run_case.py raw FRESH_OUTPUT",steps="steps.json"))
            self.json("facts.json",dict(case_id=self.id,status=self.status,results=self.results,checks=self.proofs,
                 sources=self.sources,units=self.units,claims=self.claims,links=links or {},statements=self.statements,conclusion=conclusion,
                 limits=limits,errors=self.errors,warnings=self.warnings,artifacts=self.artifacts))
            body=["# "+self.title,conclusion]
            if "counts" in self.results:
                c=self.results["counts"]
                body.append(f"{c['raw']} source records · {c['retained']} retained · {c['excluded']} excluded. [Changes](changes.json) · [Rules](rules.json)")
            for item in self.claims:
                body.append(f"- {item['label']} = {finite(item['value'])} {item['unit']} · [{item['source']}]({item['source']}) · {item['where']} / {item['column']}")
            body+=self.blocks+["## Interpretation limits and issues","\n".join("- "+x for x in list(limits)+self.warnings+self.errors),
                  "## Reproduce","Inputs in raw/ · [Recipe](run_case.py) · [Versions](versions.json) · [Log](steps.json) · [Results](facts.json)"]
            (self.out/"report.md").write_text((report if report else "\n\n".join(body))+"\n",encoding="utf8")
            rendered=(self.out/"report.md").read_text(encoding="utf8")
            for fragment in self.statements:
                if fragment["text"] not in rendered:raise ValueError("Report lacks verified statement: "+fragment["text"])
            self.json("coverage.json",dict(case_id=self.id,declared=list(required),present=list(result),
                      verified_links=links or {},artifacts=self.artifacts,review=self.warnings+self.errors))
        self.json("progress.json",dict(case_id=self.id,status=self.status,completed=self.artifacts,issues=self.errors+self.warnings))
        self.finish(result,required,self.artifacts+["report.md","facts.json","coverage.json","run_case.py","execution.json"])
        print(self.id,self.status,"verified files",verify(self.out),self.errors+self.warnings)

@contextmanager
def study(recipe,title,units=None,paths=None):
    args=paths or sys.argv[1:]
    if len(args)!=2:raise SystemExit("python run_case.py INPUT FRESH_OUTPUT")
    s=Study(*map(Path,args),recipe,title,units)
    try:
        yield s
        if not (s.out/"sha256.json").exists():raise ValueError("Call deliver after computing the case result")
    except Exception as exc:
        why=type(exc).__name__+": "+str(exc)
        s.errors.append(why)
        s.json("failure.json",dict(error=why,latest_step=s.log[-1],available=s.artifacts))
        s.json("changes.json",s.changes)
        s.checkpoint()
        raise
