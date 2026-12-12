import sys,csv,statistics as s,pathlib
folder=pathlib.Path(sys.argv[1])
def read(name):
    with open(folder/(name+'.csv')) as f:return list(csv.DictReader(f))
raw=read('raw')
g,h=read('G'),read('H')
def med(rows,k):return s.median(float(r[k]) for r in rows)
def parts(rr,prefix=''):return [med(rr,prefix+k+'_ns') for k in ['fwd','mul','inv']]
print('n,seeds,H_vs_G_pct,wins,H_vs_HEXL_pct,wins,G_2fwd,G_mul,G_inv,H_2fwd,H_mul,H_inv,HEXL_2fwd,HEXL_mul,HEXL_inv')
for i in range(8,21):
    n=2**i
    rg,rh,rt=[[r for r in a if int(r['n'])==n] for a in (g,h,raw)]
    assert len(rg)==len(rh)==9
    gains=[];external=[]
    for j in range(5 if n<=65536 else 3):
        rr=[r for r in rt if int(r['seed'])==j]
        assert sorted(int(r['round']) for r in rr)==list(range(6))
        b,c,x=[med(rr,k+'_ns') for k in ('G','H','HEXL')]
        gains.append(100*(1-c/b))
        if x:external.append(100*(1-c/x))
    def stat(z):return [round(s.median(z),2),sum(v>0 for v in z)] if z else ['NA','NA']
    print(n,len(gains),*stat(gains),*stat(external),*parts(rg),*parts(rh),*parts(rt,'hex_'),sep=',')
