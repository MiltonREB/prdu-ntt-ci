import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full=Path('threaded.so').exists()
seed=77312020+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 77312024
local=sys.argv[2]=='local'
def ptr(a):return ct.c_void_p(a.ctypes.data)
def load(s):return ct.CDLL('./libme032'+s+'.so')
def peak():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
def child(fn):
    rd,wr=os.pipe()
    pid=os.fork()
    if not pid:
        os.close(rd)
        try:os.write(wr,fn().encode())
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    os.close(wr);value=os.read(rd,4096).decode();os.close(rd)
    if os.waitpid(pid,0)[1]:raise RuntimeError((n,rows,op,cap))
    return value
def oracle():
    z=np.empty((rows,2*n-1),np.int64)
    assert ct.CDLL('./rivals.so').rival(0,op,n,rows,ptr(a),ptr(b),ptr(z),1)==1
    for r in range(rows):
        u=a[r] if op==1 else a[r,::-1]
        v=(b if op else a)[r]
        for j in [0,1,n//2,n-1,n,2*n-3,2*n-2]:
            lo=max(0,j-n+1);hi=min(n,j+1)
            assert np.sum(u[lo:hi]*v[j-hi+1:j-lo+1][::-1])==z[r,j]
    z.tofile('oracle.bin')
    return 'OK'
def measure(name):
    os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:cap])
    assert len(os.sched_getaffinity(0))==cap
    used=ct.c_uint()
    status=np.zeros((1,2),np.int32)
    z=np.empty((1,2*n-1),np.int64)
    y=np.empty_like(ys[0])
    if name.startswith('FFT'):
        f=ct.CDLL('./threaded.so').fft_fixed
        used.value=cap
        def call(x,limit):return f(op,n,x,ptr(y),ptr(z),cap,int(name=='FFTM'))
    else:
        lib=ct.CDLL('./libme033a.so') if name in ('A','D') else load(name.lower())
        f=lib.me033a_batch if name=='A' else lib.me033a_delayed if name=='D' else getattr(lib,'me032'+name.lower()+'_batch')
        def call(x,limit):
            args=(op,n,1,x,ptr(y),ptr(z),ptr(status),cap,ct.byref(used))
            extra={'A':(ct.c_size_t(limit),),'D':(ct.c_size_t(limit),),'Z':(ct.c_size_t(limit),),'Y':(ct.c_size_t(limit),),'X':(1,)}.get(name,())
            rc=f(*args,*extra)
            assert rc==0 and not status[:,0].any(),(name,rc)
            return lib.me033a_hit() if name in ('A','D') else lib.me032z_hit() if name=='Z' else lib.me032y_hit() if name=='Y' else lib.me032x_hit() if name=='X' else 0
    base=peak();ts=[];cpu=[];errors=hits=0
    mask='';cached=None;previous=None;last=False;stored=[];blocks=[];routes=[]
    for i,j in enumerate(pattern):
        k=i%3
        y[:]=ys[j]
        z.fill(-999999999)
        limit=0 if family=='limit' and 3<=i<7 else 33554432
        x=ptr(xs[k])
        t=time.perf_counter_ns();c=time.process_time_ns()
        hit=call(x,limit)
        cpu.append((time.process_time_ns()-c)/1000)
        ts.append((time.perf_counter_ns()-t)/1000)
        assert 1<=used.value<=cap
        sample=tuple(y[0,h*(n-1)//8] for h in range(9))
        if not limit:previous=cached=None;last=False
        keep=bool(limit) and ((previous is None and name!='D') or last or previous==sample)
        expect=(cached==j and keep) if name in ('Y','Z','A','D') else (name!='V' and i>0 and j==pattern[i-1])
        assert hit==int(expect),(name,family,i,hit,expect)
        if name in ('Y','Z','A','D'):
            stored.append(lib.me032y_bytes() if name=='Y' else lib.me032z_bytes() if name=='Z' else lib.me033a_bytes())
            assert stored[-1]==(8 if name=='Y' else 2)*n*keep
            if name in ('Z','A','D'):
                block=lib.me032z_block() if name=='Z' else lib.me033a_block()
                if name!='Z':
                    v=lib.me033a_vroute()
                    assert v==int(not keep and cap>1)
                    routes.append('V' if v else 'Z')
                assert block in (4096,16384) and (not keep or block==4096)
                blocks.append(str(block//4096))
            assert stored[-1]<=limit and bool(stored[-1])==keep
        cached=j if keep else None
        previous=sample if limit else None
        last=bool(hit)
        hits+=hit;mask+=str(hit)
        ref=np.fromfile(f'oracle{k}{j}.bin',np.int64)
        errors+=np.count_nonzero(z[0]!=ref)
        del ref
    assert not errors,(name,errors)
    w=ts[7:]
    vals=[ts[0],st.median(w),min(w),max(w),st.median(cpu[7:]),sum(ts),st.pstdev(w)*100/st.mean(w),sum(cpu)]
    return ','.join(map(str,[family,name,n,rows,op,cap,used.value,*[round(v,2) for v in vals],base,peak(),errors,12*z.size,hits,'h'+mask,sum(bool(v) for v in stored) if stored else -1,max(stored,default=-1),"b"+"".join(blocks),"r"+"".join(routes),*[round(v,2) for v in ts]]))
def prepare():
    global a,b
    for k,a in enumerate(xs):
        for j,b in enumerate(ys):
            assert child(oracle)=='OK'
            os.replace('oracle.bin',f'oracle{k}{j}.bin')
assert local or full
rows=1
rng=np.random.default_rng(seed)
for n,cap in [(65537,2),(131072,4)]:
    xs,ys=rng.integers(-6,7,(2,3,1,n),dtype=np.int64)
    ys[1]=ys[0];ys[1,0,17]+=1
    for op in (1,2):
        prepare()
        for family in ['collision','limit']:
            pattern=[0,0,1,1,0,2,1,1,0,0,0,0]
            for method in ('A','D'):child(lambda:measure(method))
def wide_check():
    lib=ct.CDLL('./libme033a.so')
    z=np.empty((1,2*n-1),np.int64)
    st=np.zeros((1,2),np.int32)
    u=ct.c_uint()
    x=np.zeros((1,n),np.int64)
    y=np.ones_like(x)
    for v,limit,hit in [(1,n*2,0),(1,n*2,1),(40000,n*2,0),(-40000,n*2,0),(1,n*2-1,0)]:
        y.flat[17]=v
        z.fill(-1)
        assert lib.me033a_batch(1,n,1,ptr(x),ptr(y),ptr(z),ptr(st),cap,ct.byref(u),ct.c_size_t(limit))==0
        assert not z.any() and not st[0,0] and lib.me033a_hit()==hit
        if abs(v)>32767 or limit<2*n:assert lib.me033a_bytes()==0
    return 'OK'
assert child(wide_check)=='OK'
print('PASS invalidation and budget',seed,flush=True)
patterns={'fixed':'000000000000','changing':'012012012012','blocks':'000011112222','return':'012012000000','break':'000000120120'}
methods=['A','D','Z','V']+(['FFTE','FFTM'] if full else [])
expected=0
with open(out/'metrics.csv','w') as file:
    print('family,engine,n,rows,op,cap,used,cold_us,median_us,min_us,max_us,cpu_us,total12_us,cv_pct,cpu12_us,base_kib,peak_kib,errors,checked,hits,mask,stored_calls,copy_peak_bytes,blocks,routes,'+','.join(f't{i}_us' for i in range(1,13)),file=file)
    for n in ([65536] if local else [65536,524288,4194304]):
        for op in (1,2):
            rng=np.random.default_rng(seed+10*n+op*100)
            xs,ys=rng.integers(-10,11,(2,3,1,n),dtype=np.int64)
            prepare()
            for cap in ([1,2,4] if n==524288 or local else [4]):
                for family,seq in patterns.items():
                    pattern=list(map(int,seq))
                    order=methods.copy();random.Random(seed+op+n+cap+int(seq)).shuffle(order)
                    expected+=len(order)
                    for name in order:
                        line=child(lambda:measure(name))
                        print(line,file=file,flush=True)
                        print('DATA '+line,flush=True)
import csv
records=list(csv.DictReader((out/'metrics.csv').open()))
assert len(records)==expected==len({tuple(r[x] for x in ('family','engine','n','rows','op','cap')) for r in records})
print('PASS',expected,flush=True)
