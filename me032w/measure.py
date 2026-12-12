import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full=Path('threaded.so').exists()
seed=73312020+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 73312024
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
def measure(name,check=False):
    os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:cap])
    assert len(os.sched_getaffinity(0))==cap
    used=ct.c_uint()
    status=np.zeros((rows,2),np.int32)
    z=np.empty((rows,2*n-1),np.int64)
    route=name
    if name in ('UA','VA'):route='T' if rows>=4 and 65536<=n<=131072 else name[0]
    if name=='W':
        route='T' if rows>=4 and 65536<=n<=131072 else ('U' if n==131072 and rows<=3 else 'V')
    if name.startswith('FFT'):
        f=ct.CDLL('./threaded.so').fft_fixed
        used.value=cap
        def call(x):
            return f(op,n,x,ptr(b),ptr(z),cap,int(name=='FFTM'))
    else:
        lib=load(name[0].lower())
        f=getattr(lib,'me032'+name.lower()+'_batch')
        def call(x):
            rc=f(op,n,rows,x,ptr(b) if op else None,ptr(z),ptr(status),cap,ct.byref(used))
            assert rc==0 and not status[:,0].any(),(name,rc)
            return lib.me032w_hit() if name=='WF' else 0
    base=peak();ts=[];cpu=[];errors=hits=0
    for i in range(12):
        k=i%len(xs)
        z.fill(-999999999)
        if check and i in (3,6,9):
            b.flat[-1]+=1
        x=ptr(xs[k])
        t=time.perf_counter_ns();c=time.process_time_ns()
        hit=call(x)
        cpu.append((time.process_time_ns()-c)/1000)
        ts.append((time.perf_counter_ns()-t)/1000)
        assert 1<=used.value<=cap
        assert hit==int(name in ('WF','FFTE','FFTM') and i>0 and not (check and i%3==0)),(name,i,hit)
        hits+=hit
        errors+=np.count_nonzero(z!=refs[i//3 if check else k])
    assert not errors,(name,errors)
    w=ts[7:]
    vals=[ts[0],st.median(w),min(w),max(w),st.median(cpu[7:]),sum(ts),st.pstdev(w)*100/st.mean(w)]
    return ','.join(map(str,[family,name,n,rows,op,cap,used.value,*[round(v,2) for v in vals],base,peak(),errors,12*z.size,route,hits]))
def reference():
    assert child(oracle)=='OK'
    return np.fromfile('oracle.bin',np.int64).reshape(rows,-1)
assert local or full
rng=np.random.default_rng(seed)
family='control'
for n,rows,cap in [(65537,1,2),(131072,1,4),(131073,1,1)]:
    for op in (1,2):
        a,b=rng.integers(-6,7,(2,rows,n),dtype=np.int64)
        xs=[a];refs=[]
        for k in range(4):
            refs.append(reference())
            b.flat[-1]+=1
        b.flat[-1]-=4
        for name in ['WF']+(['FFTE'] if full else []):
            child(lambda:measure(name,True))
print('PASS invalidation',seed,flush=True)
batches=[(65536,4,4),(131072,3,4),(131072,4,4),(131072,5,4),(131072,6,4),(131072,7,4),(262144,4,4)]
fixed=[(n,1,c) for n in (131072,524288) for c in (1,2,4)]
if local:batches=batches[1:2]+batches[4:5];fixed=fixed[:3]
expected=0
with open(out/'metrics.csv','w') as file:
    print('family,engine,n,rows,op,cap,used,cold_us,median_us,min_us,max_us,cpu_us,total12_us,cv_pct,base_kib,peak_kib,errors,checked,route,hits',file=file)
    for family,cases in [('batch',batches),('fixed',fixed)]:
        methods=['U','UA','V','VA','W'] if family=='batch' else ['W0','WF','V']+(['FFTE','FFTM'] if full else [])
        for n,rows,cap in cases:
            for op in ([0,1,2] if family=='batch' else [1,2]):
                rng=np.random.default_rng(seed+10*n+rows+op*100)
                b=rng.integers(-10,11,(rows,n),dtype=np.int64)
                xs=[];refs=[]
                for k in range(3):
                    a=rng.integers(-10,11,(rows,n),dtype=np.int64)
                    xs.append(a);refs.append(reference())
                order=methods.copy();random.Random(seed+rows+op+n+cap).shuffle(order)
                expected+=len(order)
                for name in order:
                    line=child(lambda:measure(name))
                    print(line,file=file,flush=True)
                    print('DATA '+line,flush=True)
import csv
records=list(csv.DictReader((out/'metrics.csv').open()))
assert len(records)==expected==len({tuple(r[x] for x in ('family','engine','n','rows','op','cap')) for r in records})
print('PASS',expected,flush=True)
