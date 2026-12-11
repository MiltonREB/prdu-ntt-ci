"""Recompute the policy and performance from raw rows."""
import json,pathlib,statistics,sys
p=pathlib.Path(sys.argv[1]);read=lambda n:json.loads((p/n).read_text())
s=read('summary.json');c=read('contracts.json');pol=read('frozen-policy.json');hw=s['hardware']
ts=[t for t in (1,2,4) if t<=hw['eligible']];sizes=(4096,100000,500000,4194304)
assert c['status']=='PASS' and c['exact_pairs']==24*hw['eligible'] and all(c[k] for k in ('error_recovery','concurrent_calls_serialized','output_ownership','close'))
assert len(c['rows'])==c['exact_pairs']
data=[]
for file,seeds in (('train.jsonl',range(116010,116015)),('holdout.jsonl',range(116110,116121))):
 rows=[json.loads(x) for x in (p/file).read_text().splitlines()]
 expected={(n,t,seed) for n in sizes for t in ts for seed in seeds}
 assert len(rows)==len(expected) and {(r['n'],r['threads'],r['seed']) for r in rows}==expected
 assert all(r['equal'] and set(r['order'])==set(r['times'])=={'original','fresh','workspace'} and len(r['order'])==3 and all(v['wall_ns']>0 and v['cpu_ns']>=0 for v in r['times'].values()) for r in rows)
 data.append(rows)
assert len(s['results'])==len(pol)==len(sizes)*len(ts) and {(r['n'],r['threads']) for r in s['results']}=={(n,t) for n in sizes for t in ts}
for r in s['results']:
 n,t=r['n'],r['threads'];tr,te=([x for x in rows if (x['n'],x['threads'])==(n,t)] for rows in data)
 selected=min(('original','workspace'),key=lambda k:statistics.median(x['times'][k]['wall_ns'] for x in tr))
 assert selected==r['selected']==pol[f'{n}:{t}'] and r['pairs']==len(te)==11
 for key,a,b in [('ratio_vs_original',selected,'original'),('workspace_vs_original','workspace','original'),('workspace_vs_fresh','workspace','fresh')]:
  assert abs(r[key]-statistics.median(x['times'][a]['wall_ns']/x['times'][b]['wall_ns'] for x in te))<1e-12
 assert r['workspace_bytes']==4*(1<<(2*n-2).bit_length())
passed=all(r['ratio_vs_original']<=1.1 for r in s['results']) and any(r['n']==4194304 and r['selected']=='workspace' and r['ratio_vs_original']<=.95 for r in s['results'])
assert s['status']==('PASS' if passed else 'FAIL')
(p/'final-gate.json').write_text(json.dumps({'evidence':'PASS','performance':s['status']},indent=2));print('Evidence PASS; performance',s['status'])
if not passed:sys.exit(1)
