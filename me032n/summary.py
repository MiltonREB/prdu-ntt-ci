import csv,statistics as st,sys
with open(sys.argv[1]) as f:data=list(csv.DictReader(f))
print("n,op,M_us,N2_us,N4_us,gain2,gain4,wins2,wins4")
methods=3 if float(data[0]['N4_us']) else 2
assert len(data)==63*methods
for p in range(16,23):
    for op in range(3):
        n=1<<p
        times=[]
        for seed in range(3):
            rows=[r for r in data if int(r['n'])==n and int(r['op'])==op and int(r['seed'])==seed]
            assert sorted(int(r['round']) for r in rows)==list(range(methods))
            times.append([st.median(float(r[k+'_us']) for r in rows) for k in ['M','N2','N4']])
        gs=[[100*(1-t[j]/t[0]) for t in times if t[j]] for j in [1,2]]
        print(n,op,*(round(st.median(a),3) if all(a) else 'NA' for a in zip(*times)),
              *(round(st.median(a),3) if a else 'NA' for a in gs),
              *(sum(v>0 for v in a) if a else 'NA' for a in gs),sep=',')
