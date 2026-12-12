import sys,csv,statistics as s
from collections import defaultdict
with open(sys.argv[1]) as f:rows=list(csv.DictReader(f))
ext='HEXL' in rows[0]
groups=defaultdict(lambda:defaultdict(list))
for r in rows:groups[(r.get('op','poly'),int(r['n']),r.get('used','1'))][int(r['seed'])].append(r)
assert len(groups)==(10 if ext else 30)
pairs=[('G','ACL'),('G','HEXL'),('G','FLINT')] if ext else [('Gauto','G1'),('Gauto','G2'),('Gauto','ACLmatched')]
print('op,n,threads,seeds,'+','.join(f'{a}_vs_{b}_pct,wins' for a,b in pairs))
for (op,n,t),seeds in groups.items():
    assert len(seeds)==(5 if ext else 100 if n==256 else 10 if n<=4096 else 3)
    stats=[]
    for a,b in pairs:
        ratios=[]
        for rr in seeds.values():
            assert sorted(int(r['round']) for r in rr)==list(range(4))
            x,y=[s.median(float(r[k]) for r in rr) for k in (a,b)]
            ratios.append(100*(1-x/y))
        stats.extend([f'{s.median(ratios):.2f}',sum(x>0 for x in ratios)])
    print(op,n,t,len(seeds),*stats,sep=',')
