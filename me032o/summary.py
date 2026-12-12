import csv,statistics as st,sys
with open(sys.argv[1]) as f:data=list(csv.DictReader(f))
print('n,rows,op,N_workers,N_us,O_us,gainN,gainHEXL,gain1024vs4096,gain16384vs4096,O_bytes,auto_vs_N,auto_vs_HEXL')
keys=sorted({(int(r['n']),int(r['rows']),int(r['op'])) for r in data})
assert len(keys)==45
for n,count,op in keys:
    rows=[r for r in data if (int(r['n']),int(r['rows']),int(r['op']))==(n,count,op)]
    times=[]
    for seed in range(2):
        part=[r for r in rows if int(r['seed'])==seed]
        assert sorted(int(r['round']) for r in part)==list(range(6 if float(part[0]['HEXL_us']) else 5))
        times.append([st.median(float(r[k+'_us']) for r in part) for k in ['N','O1024','O4096','O16384','HEXL','auto']])
    def gain(i,j):
        return round(st.median(100*(1-t[i]/t[j]) for t in times),3) if times[0][j] else 'NA'
    print(n,count,op,rows[0]['N_workers'],*(round(st.median(t[k] for t in times),3) for k in [0,2]),gain(2,0),gain(2,4),gain(1,2),gain(3,2),rows[0]['O_bytes'],gain(5,0),gain(5,4),sep=',')
