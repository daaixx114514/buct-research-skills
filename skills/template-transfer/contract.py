"""Read a case, inventory source files, check a finished result. No external dependencies."""
import json,sys,hashlib,math,platform,os
from pathlib import Path
def load(p):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError("Repeated key "+k)
            d[k]=v
        return d
    return json.loads(Path(p).read_text(encoding="utf-8-sig"),object_pairs_hook=unique,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
def save(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    q=p.with_name(p.name+".tmp")
    q.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
    os.replace(q,p)
def inventory(root):
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts: continue
        h=hashlib.sha256()
        with p.open("rb") as f:
            for b in iter(lambda:f.read(1048576),b""): h.update(b)
        yield dict(path=p.relative_to(root).as_posix(),bytes=p.stat().st_size,sha256=h.hexdigest())
def validate(x,s,k="$"):
    if s is False: raise ValueError(k+" forbidden")
    if isinstance(x,float) and not math.isfinite(x): raise ValueError(k+" not finite")
    if not isinstance(s,dict): s={}
    t=s.get("type")
    actual={int:"integer",float:"number",str:"string",list:"array",dict:"object",bool:"boolean",type(None):"null"}[type(x)]
    types=t if isinstance(t,list) else [t]
    if t and actual not in types and not (actual=="integer" and "number" in types): raise ValueError(f"{k}: expected {t}, got {actual}")
    if "enum" in s and x not in s["enum"]: raise ValueError(k+" invalid enum")
    if "const" in s and x!=s["const"]: raise ValueError(k+" wrong constant")
    if isinstance(x,dict):
        for key in s.get("required",[]):
            if key not in x: raise ValueError(f"{k}.{key} missing")
        for key,v in x.items(): validate(v,s.get("properties",{}).get(key,s.get("additionalProperties",True)),k+"."+key)
    if isinstance(x,list):
        if not s.get("minItems",0)<=len(x)<=s.get("maxItems",math.inf): raise ValueError(k+" wrong length")
        for j,v in enumerate(x): validate(v,s.get("items"),f"{k}[{j}]")
def fields(case):
    """本例要求的结果字段：合同可以是字段→说明，也可以是 required_fields 子表。"""
    oc=case.get("output_contract")
    if not isinstance(oc,dict) or not oc or oc.get("type")=="object": return []
    inner=oc.get("required_fields")
    if isinstance(inner,dict) and inner: return list(inner)
    if all(isinstance(v,str) for v in oc.values()): return list(oc)
    return []
def check(case,out,spec):
    r=load(out/"result.json")
    if r.get("case_id")!=case["case_id"]: raise ValueError("case_id mismatch")
    required=spec["keys"]
    if not required or not isinstance(required,list): raise ValueError("List original contract keys explicitly")
    for field in required:
        v=r
        for part in field.split("."): v=v[int(part)] if isinstance(v,list) else v[part]
    missing=[k for k in fields(case) if k not in r]
    if missing: raise ValueError("Missing contract fields: "+", ".join(sorted(missing)))
    for rel in spec["files"]:
        p=(out/rel).resolve()
        p.relative_to(out.resolve())
        if not p.is_file() or not p.stat().st_size: raise ValueError("Missing or empty "+rel)
    validate(r,{})
    schema=case.get("output_contract",{})
    mode="check semantic contract manually"
    if isinstance(schema,dict) and schema.get("type")=="object" and "properties" in schema:
        try: import jsonschema
        except ImportError: validate(r,schema);mode="partial JSON Schema, review other constraints"
        else:
            jsonschema.validate(r,schema)
            mode="JSON Schema"
    return dict(case_id=r["case_id"],review=mode,keys=required,hashes=list(inventory(out)))
if __name__=="__main__":
    action,src,dst,*rest=sys.argv[1:]
    src,dst=Path(src),Path(dst)
    c=load(src/"case.json")
    if action=="scan":
        result=dict(case_id=c["case_id"],contract=c.get("output_contract"),keys=list(c),python=platform.python_version(),files=list(inventory(src)))
        save(dst,result)
        print(json.dumps(result,ensure_ascii=False)[:4500])
    elif action=="check":
        result=check(c,dst,load(rest[0]))
        save(rest[1],result)
        print(result["review"],len(result["hashes"]),"files")
    else: raise ValueError("scan INPUT manifest.json | check INPUT OUTPUT checklist.json verified.json")
