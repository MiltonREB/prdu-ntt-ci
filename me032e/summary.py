import sys,csv,statistics as s
from collections import defaultdict
rows=defaultdict(list)
with open(sys.argv[1]) as src:
    for r in csv.DictReader(src):
        rows[r['profile'],r['op'],int(r['seed'])].append(r)
assert len(rows)==900
print('profile,op,vsB_pct,winsB,vsC_pct,winsC,vsD_pct,winsD')
for p in ['fixed','mixed','phase']:
    for op in ['auto','poly','cross']:
        gb,gc,gd=[],[],[]
        for i in range(320400,320500):
            group=rows[p,op,i]
            assert sorted(int(r['round']) for r in group)==list(range(8))
            b,c,d,e=[s.median(float(r[k]) for r in group) for k in ['B_ns','C_ns','D_ns','E_ns']]
            gb.append(100*(1-e/b))
            gc.append(100*(1-e/c))
            gd.append(100*(1-e/d))
        print(f'{p},{op},{s.median(gb):.2f},{sum(g>0 for g in gb)},{s.median(gc):.2f},{sum(g>0 for g in gc)},{s.median(gd):.2f},{sum(g>0 for g in gd)}')
