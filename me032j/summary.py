import sys,csv,statistics as st
with open(sys.argv[1]) as f: rows=list(csv.DictReader(f))
external=float(rows[0]['HEXL_ns'])>0
print('n,seeds,J_vs_I,winsI,J_vs_HEXL,winsHEXL,J_us,HEXL_us')
for power in range(8,23):
    n=2**power
    eligible=external and 998244352%(4*n)==0
    count=5 if n<=65536 else 3
    times=[]
    for j in range(count):
        group=[r for r in rows if int(r['n'])==n and int(r['seed'])==j]
        assert sorted(int(r['round']) for r in group)==list(range(6))
        assert all((float(r["HEXL_ns"])>0)==eligible for r in group)
        times.append([st.median(float(r[k+'_ns']) for r in group) for k in ['I','J','HEXL']])
    result=[]
    for k in [0,2]:
        gains=[100*(1-t[1]/t[k]) for t in times if t[k]]
        result.extend([round(st.median(gains),2),sum(g>0 for g in gains)] if gains else ['NA','NA'])
    print(n,count,*result,round(st.median(t[1] for t in times)/1000,2),round(st.median(t[2] for t in times)/1000,2) if eligible else 'NA',sep=',')
