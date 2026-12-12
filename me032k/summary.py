import csv,statistics as st,sys,math
with open(sys.argv[1]) as f: rows=list(csv.DictReader(f))
external=float(rows[0]['HEXL_ns'])>0
print('n,seeds,K_vs_I,K_vs_J,K_vs_HEXL,K_us,choice,tune_us,break_even_calls,net100_pct,net1000_pct')
assert len(rows)==sum((5 if p<=16 else 3)*(8 if external and p<22 else 6) for p in range(8,23))
for p in range(8,23):
    n=2**p
    count=5 if p<=16 else 3
    hx=external and p<22
    group=[r for r in rows if int(r['n'])==n]
    (choice,cost),={(r['choice'],float(r['tune_ns'])) for r in group}
    times=[]
    for j in range(count):
        part=[r for r in group if int(r['seed'])==j]
        assert sorted(int(r['round']) for r in part)==list(range(8 if hx else 6))
        assert all((float(r['HEXL_ns'])>0)==hx for r in part)
        times.append([st.median(float(r[k+'_ns']) for r in part) for k in ['I','J','HEXL','K']])
    gains=[round(st.median(100*(1-t[3]/t[k]) for t in times),2) if k!=2 or hx else 'NA' for k in range(3)]
    delta=st.median(t[0]-t[3] for t in times)
    be=math.ceil(cost/delta) if choice=='J' and delta>0 else 'NA'
    net=[round(st.median(100*(1-(t[3]+cost/calls)/t[0]) for t in times),3) for calls in (100,1000)]
    print(n,count,*gains,round(st.median(t[3] for t in times)/1000,3),choice,round(cost/1000,3),be,*net,sep=',')
