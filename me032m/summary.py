import csv,statistics as st,sys
with open(sys.argv[1]) as f: data=list(csv.DictReader(f))
def median(rows,col):return st.median(float(r[col]) for r in rows)
def gain(x,y):return round(100*(1-x/y),3) if y else 'NA'
print('kind,n,op,workers,M_us,vs_one,vs_L,vs_HEXL,train_calls,train_us,best_fixed')
for kind,sizes in [('batch',[256,2048,16384,65536]),('single',[65536,262144,1048576,2097152,4194304])]:
    for n in sizes:
        for op in range(3):
            group=[r for r in data if int(r['n'])==n and int(r['op'])==op]
            rows=[r for r in group if r['kind']==kind]
            train=[r for r in group if r['kind']=='train' and kind=='batch']
            assert sorted(int(r['round']) for r in rows)==list(range(8 if kind=='batch' else 4))
            (workers,)={int(r['selected']) for r in rows}
            one,two,four,m,h=[median(rows,c+'_us') for c in ['one','two','four','M','HEXL']]
            fixed={w:t for w,t in [(1,one),(2,two),(4,four)] if t}
            if kind=='batch':
                assert len(train)==6*len(fixed) and workers in fixed
            elif n==4194304:assert not h
            print(kind,n,op,workers,round(m,3),gain(m,one),gain(m,four or two or one),gain(m,h),len(train),round(sum(float(r['M_us']) for r in train),3),min(fixed,key=fixed.get) if fixed else 'NA',sep=',')
for n in (256,2048,16384,65536):
    for op in range(3):
        rows=[r for r in data if r['kind']=='series' and int(r['n'])==n and int(r['op'])==op]
        assert sorted(int(r['round']) for r in rows)==list(range(4))
        gains=[100*(1-float(r['M_us'])/float(r['four_us'])) for r in rows]
        print('series',n,op,rows[0]['selected'],round(median(rows,'M_us'),3),'NA',round(st.median(gains),3),'NA','NA','NA','NA',sep=',')
