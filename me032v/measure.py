import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full='HEXL_DIR' in os.environ
seed=61341020+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 61341024
local=sys.argv[2]=='local'
def ptr(a):return ct.c_void_p(a.ctypes.data)
def load(s):return ct.CDLL('./libme032'+s+'.so')
def peak():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
def measure(name):
    os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:cap])
    assert len(os.sched_getaffinity(0))==cap
    used=ct.c_uint();status=np.zeros((rows,2),np.int32)
    z=np.full((rows,2*n-1),-999999999,dtype=np.int64)
    args=[op,n,rows,ptr(a),ptr(b) if op else None,ptr(z)]
    route=name
    if name.startswith('FFT'):
        f=ct.CDLL('./threaded.so').fft_row
        threads=1 if name=='FFT1' else cap
        def call():
            used.value=f(op,n,args[3],args[4],args[5],threads)
            assert used.value==threads
    else:
        tag={'U':'u','UA':'u','V':'v','VA':'v','T':'t'}[name]
        lib=load(tag)
        f=getattr(lib,'me032'+name.lower()+'_batch')
        args += [ptr(status),cap,ct.byref(used)]
        if name in ('UA','VA'):route='T' if rows>=4 and 65536<=n<=131072 else name[0]
        def call():
            if f(*args):raise RuntimeError((name,n,op))
    base=peak()
    ts=[];cpu=[];errors=0
    for rep in range(12):
        z.fill(-999999999)
        t=time.perf_counter_ns();c=time.process_time_ns()
        call()
        cpu.append((time.process_time_ns()-c)/1000)
        ts.append((time.perf_counter_ns()-t)/1000)
        assert 1<=used.value<=cap
        assert not status[:,0].any()
        errors+=np.count_nonzero(z!=ref)
    rss=peak()
    warm=ts[7:]
    result=[name,n,rows,op,cap,used.value,*[round(x,2) for x in [ts[0],st.median(warm),min(warm),max(warm),st.median(cpu[7:]),sum(ts),st.pstdev(warm)*100/st.mean(warm)]],base,rss,errors,12*z.size,route]
    if errors:raise RuntimeError(result)
    return ','.join(map(str,result))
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
cases=[(65536,4,4),(131072,6,4),(65536,4,2),(131072,3,4),(262144,4,4),(524288,1,4),(1048576,1,4),(2097152,1,4),(4194304,1,4)]
if local:cases=cases[:2]+[cases[3],cases[5]]
methods=['T','U','UA','V','VA']
def eligible(n,rows):
    return methods+(['FFT1','FFT4'] if rows==1 and Path('threaded.so').exists() else [])
if not local:assert Path('threaded.so').exists()
print('lanes',load('t').me032t_lanes(),'seed',seed,flush=True)
def boundaries():
    global n,rows,cap,op,a,b,ref
    rng=np.random.default_rng(seed)
    for n,rows,cap in [(65536,1,4),(65537,2,4),(65543,3,4),(131071,1,2),(131072,5,4),(131073,3,4),(262144,1,4),(65539,1,4),(65536,3,2),(262143,2,4)]:
        a,b=rng.integers(-10,11,(2,rows,n),dtype=np.int64)
        for op in range(3):
            assert child(oracle)=='OK'
            ref=np.fromfile('oracle.bin',np.int64).reshape(rows,-1)
            for name in ('V','VA'):
                child(lambda:measure(name))
    return 'OK'
assert child(boundaries)=='OK'
print('PASS boundaries',flush=True)
with open(out/'metrics.csv','w') as file:
    print('engine,n,rows,op,cap,used,cold_us,median_us,min_us,max_us,cpu_us,total12_us,cv_pct,base_kib,peak_kib,errors,checked,route',file=file)
    for n,rows,cap in cases:
        rng=np.random.default_rng(seed+10*n+rows)
        a,b=rng.integers(-10,11,(2,rows,n),dtype=np.int64)
        for op in range(3):
            assert child(oracle)=='OK'
            ref=np.fromfile('oracle.bin',np.int64).reshape(rows,-1)
            order=eligible(n,rows);random.Random(seed+rows+op+n+cap).shuffle(order)
            for name in order:
                line=child(lambda:measure(name))
                print(line,file=file,flush=True)
                print('DATA '+line,flush=True)
            del ref
print('PASS cases',len(cases)*3,'engines',len(methods),flush=True)

import csv
with (out/'metrics.csv').open() as f:
    records=list(csv.DictReader(f))
key=lambda r: tuple(int(r[k]) for k in ('n','rows','cap','op'))
index={(key(r),r['engine']):r for r in records}
assert len(index)==len(records)==sum(3*len(eligible(n,r)) for n,r,_ in cases)
