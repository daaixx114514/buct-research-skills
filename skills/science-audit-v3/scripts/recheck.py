"""Verify a delivery. Optionally replay your own trusted recipe from its raw snapshots."""
import argparse,csv,json,sys,subprocess
from pathlib import Path
from audit import digest,verify
def value(p):
    return json.loads(p.read_text("utf8"),parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))

def validate(out):
    n=verify(out)
    f=value(out/"facts.json")
    r=value(out/"result.json")
    for rel,h in value(out/"execution.json")["inputs"].items():
        if digest(out/"raw"/rel)!=h:raise ValueError("source mismatch "+rel)
    if r["case_id"]!=f["case_id"]:raise ValueError("case_id mismatch")
    for item in f["claims"]:
        with (out/item["source"]).open(encoding="utf8",newline="") as fp:
            rows=[row for row in csv.DictReader(fp) if all(row[k]==str(v) for k,v in item["where"].items())]
        if len(rows)!=1:raise ValueError("claim selection "+item["label"])
        a=rows[0][item["column"]]
        if (float(a) if a else None)!=item["value"]:raise ValueError("claim mismatch "+item["label"])
    body=(out/"report.md").read_text("utf8")
    for entry in f["statements"]:
        if entry["text"] not in body: raise ValueError("stale report statement "+entry["text"])
    for path,field in f["links"].items():
        node=r
        for key in path.split("."):node=node[int(key)] if isinstance(node,list) else node[key]
        if node!=f["results"][field]:raise ValueError("broken result link "+path)
    print(f["case_id"],f["status"],n,"files, verified",len(f["claims"]),"table facts and",len(f["links"]),"result bindings")
    return f

def replay(out,fresh,inputs):
    if fresh.exists():raise ValueError("Specify a new replay directory")
    subprocess.run([sys.executable,"-B",str(out/"run_case.py"),str(inputs),str(fresh)],check=True)
    validate(fresh)
    expected=value(out/"sha256.json")
    other=value(fresh/"sha256.json")
    compare=[s for s in expected if Path(s).suffix in (".csv",".json",".sql",".md",".py",".png") and
             not s.startswith("raw/") and s not in ("steps.json","versions.json","failure.json")]
    drift=[s for s in compare if expected[s]!=other.get(s)]
    extras=set(other)-set(expected)
    if drift or extras:raise ValueError(f"nonidentical outputs {drift}, added {sorted(extras)}. Compare values, order, seeds, library and font versions")
    print("Reproduced",len(compare),"files byte-for-byte, excluding timestamps, snapshots, versions, diagnostics and SVG metadata")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--replay",type=Path)
    p.add_argument("--input",type=Path)
    args=p.parse_args()
    out=args.output.resolve()
    validate(out)
    if args.replay: replay(out,args.replay.resolve(),args.input or out/"raw")
