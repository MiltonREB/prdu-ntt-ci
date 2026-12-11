"""PRL-03: expanded native-budget router; calibrate then validate on independent seeds, without altering historical source."""
import argparse, json, pathlib, random, statistics, subprocess, sys
import numpy as np
from calibrate import resources, timed, SIZES
TRAIN=range(106010,106015)
HOLDOUT=range(106110,106121)
def main():
 p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--router",type=pathlib.Path,required=True);a=p.parse_args()
 source=a.source.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 info=resources();info["source_commit"]=subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()
 assert info["source_commit"]=="02f54e6bb4aa5805b11120a7052f0130fc25af27"
 info["cpu"]=subprocess.check_output(["lscpu"],text=True);info["train"]=list(TRAIN);info["holdout"]=list(HOLDOUT);info["sizes"]=list(SIZES)
 (out/"environment.json").write_text(json.dumps(info,indent=2))
 native=json.loads(subprocess.check_output([str(a.router.resolve()),"4"],text=True));info["native_router"]=native
 ts=[t for t in (1,2,4) if t<=min(info["eligible_threads"],native["eligible"])]
 assert ts and ts[0]==1
 (out/"environment.json").write_text(json.dumps(info,indent=2))
 for s in ("n05","n051","n089","n0921","fftw_reference"):
  subprocess.run([sys.executable,str(source/"experimental"/("build_"+s+".py"))],cwd=source,check=True)
 sys.path.insert(0,str(source/"experimental"))
 from n00_common import pattern
 from n05_common import Plan as Reference,load_n05
 from n051_common import Plan as Wide,load_n051
 from n089_common import Plan as Old,load_n089
 from n0921_common import Plan as Fast,load_n0921
 from paired_n089 import FFTW
 old=load_n089();new=load_n0921();ref=load_n05();wide=load_n051()
 import ctypes
 supports=wide.n051_simd_available;supports.restype=ctypes.c_int
 avx512=bool(supports());info["avx512"]=avx512
 (out/"environment.json").write_text(json.dumps(info,indent=2))
 def create(k,n):
  m,t=k.split(":");t=int(t)
  return Reference(ref,n) if m=="n05" else Wide(wide,n) if m=="n051" else Old(old,n) if m=="old" else Fast(new,n,t) if m=="fast" else FFTW(n,t)
 def invoke(k,p,b):
  m,t=k.split(":");return p.call(b) if m in ("fftw","n05","n051") else p.call(b,int(t))
 def close(k,p):
  p.close() if k.startswith("fftw:") else p.__exit__()
 def trial(n,seed,methods):
  b=pattern(n,"random",seed)
  with Reference(ref,n) as oracle:r=oracle.call(b)
  order=list(methods);random.Random(seed+n).shuffle(order);row={"length":n,"seed":seed,"order":order,"methods":{}}
  for k in order:
   p,setup=timed(lambda:create(k,n))
   try:
    v,first=timed(lambda:invoke(k,p,b));assert np.array_equal(v,r),(n,seed,k,"first");del v
    v,warm=timed(lambda:invoke(k,p,b));assert np.array_equal(v,r),(n,seed,k,"warm");del v
    row["methods"][k]={"setup":setup,"first":first,"warm":warm,"first_use":{"wall_ns":setup["wall_ns"]+first["wall_ns"],"cpu_ns":setup["cpu_ns"]+first["cpu_ns"]}}
   finally:close(k,p)
  row["equal"]=True;return row
 def pick(rows,methods,metric):
  return min(methods,key=lambda k:statistics.median(r["methods"][k][metric]["wall_ns"] for r in rows))
 def gain(rows,c,b,metric):
  return 100*(1-1/statistics.median(r["methods"][b][metric]["wall_ns"]/r["methods"][c][metric]["wall_ns"] for r in rows))
 methods=[m+":"+str(t) for m in ("old","fast","fftw") for t in ts]+["n05:1"]+(["n051:1"] if avx512 else [])
 frozen={}
 with (out/"train.jsonl").open("w") as f:
  for n in SIZES:
   rows=[]
   for seed in TRAIN:
    row=trial(n,seed,methods);rows.append(row);f.write(json.dumps(row)+"\n");f.flush()
   frozen[str(n)]={}
   for metric in ("first_use","warm"):
    frozen[str(n)][metric]={"candidate":pick(rows,[k for k in methods if not k.startswith("fftw:")],metric),"baseline":pick(rows,[k for k in methods if k.startswith("old:")],metric),"prl02":pick(rows,[k for k in methods if k.startswith(("old:","fast:"))],metric),"fftw":pick(rows,[k for k in methods if k.startswith("fftw:")],metric)}
 (out/"frozen-policy.json").write_text(json.dumps(frozen,indent=2))
 # No holdout timing may influence the frozen policy.
 summary=[]
 with (out/"holdout.jsonl").open("w") as f:
  for n in SIZES:
   policy=frozen[str(n)];ks=sorted(set(k for m in policy.values() for k in m.values()));rows=[]
   for seed in HOLDOUT:
    row=trial(n,seed,ks);rows.append(row);f.write(json.dumps(row)+"\n");f.flush()
   for metric,p in policy.items():
    summary.append({"length":n,"metric":metric,**p,"pairs":len(rows),"gain_vs_n089_pct":gain(rows,p["candidate"],p["baseline"],metric),"gain_vs_fftw_pct":gain(rows,p["candidate"],p["fftw"],metric),"gain_vs_prl02_pct":gain(rows,p["candidate"],p["prl02"],metric),"median_ms":{k:statistics.median(r["methods"][k][metric]["wall_ns"] for r in rows)/1e6 for k in set(p.values())}})
 # New PRL-03 gate: Tnew/Tref <= 1.1 against both N089 and PRL02 family
 # at any size/metric, and >=20% first-use reduction in >=2 of 3 large sizes.
 passed=all(r["gain_vs_n089_pct"]>=-100/11 and r["gain_vs_prl02_pct"]>=-100/11 for r in summary) and sum(r["metric"]=="first_use" and r["length"]>=100000 and r["gain_vs_n089_pct"]>=20 for r in summary)>=2
 result={"status":"PASS" if passed else "FAIL","scope":"expanded host-specific diagnostic policy; first-use excludes process launch and teardown; no historical gate changed","eligible_threads":ts,"results":summary}
 (out/"summary.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=="__main__":main()
