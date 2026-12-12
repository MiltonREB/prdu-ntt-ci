import csv,statistics as st,sys
with open(sys.argv[1]) as f: data=list(csv.DictReader(f))
assert len(data)==40
print('n,calls,L_vs_I,L_vs_K,reuse_vs_I,reuse_vs_K,L_wins_I,reuse_wins_I,restored')
for n in (256,1024,4096,16384,65536):
    for calls in (100,1000):
        rows=[r for r in data if int(r['n'])==n and int(r['calls'])==calls]
        assert sorted(int(r['rep']) for r in rows)==list(range(4))
        def gains(a,b):
            return [100*(1-float(r[a+'_ns'])/float(r[b+'_ns'])) for r in rows]
        print(n,calls,*(round(st.median(gains(a,b)),3) for a in ['L','reuse'] for b in ['I','K']),
              *(sum(x>0 for x in gains(a,'I')) for a in ['L','reuse']),rows[0]['restored'],sep=',')
