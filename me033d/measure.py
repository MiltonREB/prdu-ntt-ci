import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full="HEXL_DIR" in os.environ
seed=80312020+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 79312024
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
    cores=sorted(os.sched_getaffinity(0))[:cap]
    os.sched_setaffinity(0,cores)
    assert len(cores)==cap and set(cores)==os.sched_getaffinity(0)
    used=ct.c_uint()
    status=np.zeros((1,2),np.int32)
    z=np.empty((1,2*n-1),np.int64)
    if name in ('ACL','HEXL','FLINT'):
        f=ct.CDLL('./rivals.so').rival
        ident={'ACL':0,'HEXL':1,'FLINT':3}[name]
        def call(x,y):
            used.value=f(ident,op,n,1,ptr(x),ptr(y),ptr(z),cap)
            assert used.value==1
    elif name=='SciPy':
        from scipy import fft
        used.value=cap
        def call(x,y):
            a=fft.rfft(x[0] if op==1 else x[0,::-1],2*n,workers=cap)
            a*=fft.rfft(y[0],2*n,workers=cap)
            z[0]=np.rint(fft.irfft(a,2*n,workers=cap)[:-1])
    elif name in ('FFTE','FFTM'):
        f=ct.CDLL('./threaded.so').fft_fixed
        used.value=cap
        def call(x,y):
            assert f(op,n,ptr(x),ptr(y),ptr(z),cap,int(name=='FFTM'))==0
    else:
        tag={'C':'33c','CE':'33c','Z':'32z','A':'33a'}[name]
        lib=ct.CDLL('./libme0'+tag+'.so')
        f=getattr(lib,'me0'+tag+'_batch')
        hit=getattr(lib,'me0'+tag+'_hit')
        extra=(ct.c_size_t(33554432),)+((int(name=='CE'),) if name in ('C','CE') else ())
        def call(x,y):
            rc=f(op,n,1,ptr(x),ptr(y),ptr(z),ptr(status),cap,ct.byref(used),*extra)
            assert rc==0 and not status[0,0] and not hit(),(name,rc)
    base=peak();ts=[];cpu=[];errors=0;teams=[]
    for i in range(12):
        j=i%3;x,y=xs[j],ys[j]
        z.fill(-999999999)
        t=time.perf_counter_ns();c=time.process_time_ns()
        call(x,y)
        cpu.append((time.process_time_ns()-c)/1000)
        ts.append((time.perf_counter_ns()-t)/1000)
        assert 1<=used.value<=cap
        teams.append(str(used.value))
        ref=np.fromfile(f'oracle{j}.bin',np.int64)
        errors+=np.count_nonzero(z[0]!=ref)
        del ref
    assert not errors,(name,errors)
    tail=ts[7:]
    vals=[ts[0],sum(ts),sum(ts[1:]),sum(tail),sum(cpu),sum(cpu[7:]),st.median(tail),min(tail),max(tail),st.pstdev(tail)*100/st.mean(tail)]
    return ','.join(map(str,[name,n,op,cap,'c'+'-'.join(map(str,cores)),'w'+''.join(teams),*[round(v,2) for v in vals],base,peak(),errors,12*z.size,*[round(v,2) for v in ts]]))
assert local or full
rows=1;expected=0
with open(out/'metrics.csv','w') as file:
    print('engine,n,op,cap,cores,teams,cold_us,total_us,rest_us,tail_us,cpu_us,cputail_us,median_us,min_us,max_us,cv_pct,base_kib,peak_kib,errors,checked,'+','.join(f't{i}_us' for i in range(1,13)),file=file)
    for n in ([65536] if local else [65536,524288,1048576,4194304]):
        assert n*100<=499122176
        methods=['A','C','CE','Z','ACL','SciPy']
        if full:
            methods+=['FLINT','FFTE','FFTM']
            if (998244353-1)%(4*n)==0:methods+=['HEXL']
        for op in (1,2):
            rng=np.random.default_rng(seed+10*n+op*100)
            xs,ys=rng.integers(-10,11,(2,3,1,n),dtype=np.int64)
            cap=1
            for j,(a,b) in enumerate(zip(xs,ys)):
                assert child(oracle)=='OK'
                os.replace('oracle.bin',f'oracle{j}.bin')
            for cap in ([1,4] if n<4194304 else [4]):
                order=methods.copy();random.Random(seed+op+n+cap).shuffle(order)
                expected+=len(order)
                for name in order:
                    line=child(lambda:measure(name))
                    print(line,file=file,flush=True)
                    print('DATA '+line,flush=True)
import csv
records=list(csv.DictReader((out/'metrics.csv').open()))
assert len(records)==expected==len({tuple(r[x] for x in ('engine','n','op','cap')) for r in records})
print('PASS',expected,flush=True)
