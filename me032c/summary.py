import sys,csv,statistics as s
from collections import defaultdict
rows=defaultdict(list)
with open(sys.argv[1]) as src:
    for r in csv.DictReader(src):
        rows[r['profile'],r['op'],int(r['seed'])].append(r)
assert len(rows)==600
print('profile,op,seeds,reduction_pct,wins,min_pct,max_pct')
for p in ['fixed','mixed']:
    for op in ['auto','poly','cross']:
        gains=[]
        for i in range(320300,320400):
            group=rows[p,op,i]
            assert sorted(int(r['round']) for r in group)==list(range(6))
            b,c=[s.median(float(r[k]) for r in group) for k in ['B_ns','C_ns']]
            gains.append(100*(1-c/b))
        print(f'{p},{op},100,{s.median(gains):.2f},{sum(g>0 for g in gains)},{min(gains):.2f},{max(gains):.2f}')
