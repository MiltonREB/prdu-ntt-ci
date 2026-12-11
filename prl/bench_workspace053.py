"""Train and freeze same-host allocation policy. Holdout independently checks every full vector."""
import argparse,json,pathlib,random,statistics,subprocess,sys,time,ctypes as C
import numpy as np
from workspace053 import WorkspacePlan
SIZES=(4096,100000,500000,4194304)
TRAIN=range(116010,116015)
TEST=range(116110,116121)
def main():
 p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--router',required=True);p.add_argument('--out',required=True);a=p.parse_args()
 out=pathlib.Path(a.out);out.mkdir(exist_ok=True,parents=True)
 sys.path.insert(0,str(pathlib.Path(a.source).resolve()/'experimental'))
 from n00_common import pattern
 from n05_common import Plan,load_n05
 from n093_common import Plan as FrozenPlan,load_n093
 ref=load_n05();frozen=load_n093()
 hw=json.loads(subprocess.check_output([str(pathlib.Path(a.router).resolve()),'4'],text=True));ts=[t for t in (1,2,4) if t<=hw['eligible']]
 raw=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_char_p,C.c_int,C.c_void_p,C.c_int)(('n093_execute',frozen))
 summary=[];policy={}
 with (out/'train.jsonl').open('w') as tr,(out/'holdout.jsonl').open('w') as te:
  for n in SIZES:
   with WorkspacePlan(a.source,n,hw['eligible']) as w,FrozenPlan(frozen,n,hw['eligible']) as base,Plan(ref,n) as oracle:
    def original(b,t):
     result=np.empty(2*len(b)-1,np.uint32);rc=raw(base.ptr,b,len(b),result.ctypes.data,t)
     if rc:raise ValueError(rc)
     return result
    for t in ts:
     methods={'original':lambda b:original(b,t),'fresh':lambda b:w.call(b,t,False),'workspace':lambda b:w.call(b,t,True)}
     b=pattern(n,'random',116000+t)
     for f in methods.values():f(b)
     def trial(seed,keys):
      b=pattern(n,'random',seed);expected=oracle.call(b);order=list(keys);random.Random(n+t+seed).shuffle(order)
      r={'n':n,'threads':t,'seed':seed,'order':order,'times':{}}
      for k in order:
       start=time.perf_counter_ns();cpu=time.process_time_ns();v=methods[k](b)
       r['times'][k]={'wall_ns':time.perf_counter_ns()-start,'cpu_ns':time.process_time_ns()-cpu}
       assert np.array_equal(v,expected),(n,t,seed,k)
       del v
      r['equal']=True;return r
     rr=[]
     for seed in TRAIN:
      r=trial(seed,methods);rr.append(r);tr.write(json.dumps(r)+'\n');tr.flush()
     chosen=min(('original','workspace'),key=lambda k:statistics.median(r['times'][k]['wall_ns'] for r in rr))
     policy[f'{n}:{t}']=chosen;(out/'frozen-policy.json').write_text(json.dumps(policy,indent=2))
     rr=[]
     for seed in TEST:
      r=trial(seed,methods);rr.append(r);te.write(json.dumps(r)+'\n');te.flush()
     ratio=lambda x,y:statistics.median(r['times'][x]['wall_ns']/r['times'][y]['wall_ns'] for r in rr)
     summary.append({'n':n,'threads':t,'selected':chosen,'pairs':len(rr),'ratio_vs_original':ratio(chosen,'original'),'workspace_vs_original':ratio('workspace','original'),'workspace_vs_fresh':ratio('workspace','fresh'),'median_ms':{k:statistics.median(r['times'][k]['wall_ns'] for r in rr)/1e6 for k in methods},'workspace_bytes':4*w.size})
 passed=all(r['ratio_vs_original']<=1.1 for r in summary) and any(r['n']==4194304 and r['selected']=='workspace' and r['ratio_vs_original']<=.95 for r in summary)
 result={'status':'PASS' if passed else 'FAIL','scope':'new single-operation workspace gate; not batch, no historical gate changed','hardware':hw,'results':summary}
 (out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
