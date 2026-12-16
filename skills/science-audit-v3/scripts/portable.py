"""Optional transfer check. Use locally provided UCI zip archives, no network or published answers."""
import sys,zipfile,sqlite3,json,subprocess
from contextlib import closing
from pathlib import Path
import pandas as pd
from audit import save,read,digest

def main(cache,out):
    datasets=[
        ('iris','bezdekIris.data',['sepal_length','sepal_width','petal_length','petal_width','species'],'species',150),
        ('wine','wine.data',['class_id','alcohol','malic_acid','ash','alkalinity','magnesium','phenols','flavanoids','nonflavanoid','proanthocyanins','color','hue','od_ratio','proline'],'class_id',178),
        ('concrete','Concrete_Data.xls',None,None,1030)]
    for name,member,columns,group,n in datasets:
        root=out/name;src=root/'input';src.mkdir(parents=True)
        with zipfile.ZipFile(cache/(name+'.zip')) as z:
            (src/member).write_bytes(z.read(member))
        opts=dict(header=False,names=columns) if columns else {}
        df=read(src/member,**opts)
        if len(df)!=n:raise ValueError("check supplied dataset variant and row count")
        fields=[k for k in df if k!=group]
        for col in fields:df[col]=pd.to_numeric(df[col])
        with closing(sqlite3.connect(src/'copy.sqlite')) as db:
            df.to_sql('samples',db,index=False)
        save(src/'case.json',dict(case_id="portability-"+name,member=member,opts=opts,group=group,fields=fields,
                 output_contract={"required_fields":["case_id","status","statistics","comparison","n","sources","limitations"]}))
        files=Path(__file__).resolve().parent
        recipe=root/'recipe.py'
        recipe.write_text(RECIPE,encoding="utf8")
        import os
        env=os.environ.copy();env["PYTHONPATH"]=str(files)+os.pathsep+env.get("PYTHONPATH","")
        folder=root/"result"
        subprocess.run([sys.executable,"-B",str(recipe),str(src),str(folder)],check=True,env=env)
        result=json.loads((folder/'result.json').read_text(encoding='utf8'))
        assert result['status']=='complete' and result['comparison'] and result['n']==n
        import statistics,math
        for row in result['statistics']:
            use=df[df[group]==row[group]] if group else df
            xs=use[row["metric"]].tolist()
            assert len(xs)==row['n'] and math.isclose(statistics.fmean(xs),row['mean'],rel_tol=1e-10)
        print(name,n,len(result["statistics"]),"means and denominators reproduced, source",digest(src/member),flush=True)
        subprocess.run([sys.executable,"-B",str(files/"recheck.py"),str(folder),"--replay",str(root/"replay")],check=True)

RECIPE='''
from study import study,plain
with study(__file__,"Transfer experiment") as s:
    c=s.case;group=c['group'];fields=c['fields'];groups=[group] if group else []
    d=s.load(c['member'],**c['opts'])
    d=s.clean(s.prepare(d,fields))
    q=s.sql("from_db","copy.sqlite","SELECT * FROM samples ORDER BY rowid DESC")
    comp=s.crosscheck("difference",d,q,list(q),decimals=8)
    t=s.summary("statistics",d,groups,fields)
    x,y=fields[0],fields[-1]
    if group is None:
        s.units.update({x:"kg/m³",y:"MPa"})
        labels={x:"Cement",y:"Compressive strength"}
    elif group=="species":
        s.units.update({x:"cm",y:"cm"})
        labels={x:"Sepal length",y:"Petal width"}
    else:labels={x:"Alcohol",y:"Proline"}
    s.plot("scatter",d,groups,y,x,labels=labels,reference="statistics")
    s.model("association",d,"spearman",[x,y])
    if group:
        s.model("projection",d,"pca",fields,components=2)
    v=s.claim("overall_mean","statistics",dict(metric=y),"mean") if not group else s.claim("first_mean","statistics",{group:t[group].iloc[0],"metric":y},"mean")
    limits=["Local compatibility test. The database is a derived copy. The pooled association is descriptive."]
    result=dict(status=s.status,statistics=plain(t),n=len(d),comparison=comp['match'],sources=s.sources,limitations=limits)
    s.deliver(result,c['output_contract']['required_fields'],f"Computed {len(t)} summaries for {len(d)} records.",limits)
'''
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
