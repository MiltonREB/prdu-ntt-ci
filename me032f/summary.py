import csv,statistics as s,sys
from collections import defaultdict
data=defaultdict(list)
with open(sys.argv[1]) as src:
    for r in csv.DictReader(src):
        data[r['op'],int(r['seed'])].append(r)
assert len(data)==300
print('op,n,seeds,F2_vs_E1,wins,F2_vs_F1,wins,F1_vs_E1,wins,F1_vs_ACL1,wins,F2_vs_ACL2,wins')
for op in ('auto','poly','cross'):
    for n in (256,512,1024,2048,4096,0):
        metrics=[[] for _ in range(5)]
        for i in range(100):
            rows=data[op,320600+i]
            assert sorted(int(r['round']) for r in rows)==list(range(5))
            assert all(int(r['n'])==(256<<(i%5)) for r in rows)
            if n and n!=int(rows[0]['n']):continue
            e,f,g,a,b=[s.median(float(r[k]) for r in rows) for k in ['E1','F1','F2','ACL1','ACL2']]
            for z,ratio in zip(metrics,[g/e,g/f,f/e,f/a,g/b]):z.append(100*(1-ratio))
        print(op,n or 'all',len(metrics[0]),*(f'{s.median(z):.2f},{sum(x>0 for x in z)}' for z in metrics),sep=',')
