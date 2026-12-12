import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full=Path('threaded.so').exists()
seed=79312020+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 79312024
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
    w=int(name[1]) if name.startswith('A') else cap
    if name.startswith('FFT'):
        f=ct.CDLL('./threaded.so').fft_fixed
        used.value=w
        def call(x,limit):return f(op,n,x,ptr(y),ptr(z),w,int(name=='FFTM'))
    else:
        tag='33c' if name in ('C','CE') else '33b' if name in ('B','E') else '33a' if name.startswith('A') else '32'+name.lower()
        lib=ct.CDLL('./libme0'+tag+'.so')
        f=getattr(lib,'me0'+tag+'_batch')
        if name!='V':
            hitfn=getattr(lib,'me0'+tag+'_hit')
            bytesfn=getattr(lib,'me0'+tag+'_bytes')
        def call(x,limit):
            args=(op,n,1,x,ptr(y),ptr(z),ptr(status),w,ct.byref(used))
            extra=() if name=='V' else (ct.c_size_t(limit),)
            if name in ('B','E','C','CE'):extra+=(int(name in ('E','CE')),)
            rc=f(*args,*extra)
            assert rc==0 and not status[:,0].any(),(name,rc)
            return hitfn() if name!='V' else 0
    base=peak();train=0;restored=-1;records=[]
    for phase in ([1] if name.startswith('FFT') else [0,1]):
        ts=[];cpu=[];teams=[];errors=hits=0;stored=0
        cached=None;previous=None;last=False
        for i,j in enumerate(pattern if phase else training):
            k=(i+phase)%3
            y[:]=ys[j]
            z.fill(-999999999)
            x=ptr(xs[k])
            t=time.perf_counter_ns();c=time.process_time_ns()
            hit=call(x,33554432)
            cpu.append((time.process_time_ns()-c)/1000)
            ts.append((time.perf_counter_ns()-t)/1000)
            if i==0 and name in ('C','CE'):
                restored=lib.me033c_restored()
                if not phase:assert not restored
            assert 1<=used.value<=w
            teams.append(used.value)
            sample=tuple(y[0,h*(n-1)//8] for h in range(9))
            keep=previous is None or last or previous==sample
            expect=(i>0 and j==pattern[i-1]) if name.startswith('FFT') else cached==j and keep
            assert hit==int(expect),(name,family,i,hit,expect)
            if not name.startswith('FFT'):
                size=bytesfn()
                assert size==2*n*keep
                stored=max(stored,size)
            cached=j if keep else None
            previous=sample;last=bool(hit);hits+=hit
            ref=np.fromfile(f'oracle{k}{j}.bin',np.int64)
            errors+=np.count_nonzero(z[0]!=ref)
            del ref
            if phase and i+1 in (24,100,1000):
                assert not errors
                if name in ('B','E'):assert teams[:7]==[4,4,2,1,1,2,4]
                vals=[train,ts[0],sum(ts[:7]),sum(ts),sum(cpu),st.median(ts),min(ts),max(ts),st.pstdev(ts)*100/st.mean(ts)]
                records.append(','.join(map(str,[family,name,n,op,i+1,restored,teams[0],teams[7],*[teams.count(m) for m in (1,2,4)],*[round(v,2) for v in vals],base,peak(),errors,len(ts)*z.size,hits,stored])))
        assert not errors
        if not phase:
            t=time.perf_counter_ns()
            getattr(lib,'me0'+tag+('_end' if tag=='33c' else '_clear'))()
            train=sum(ts)+(time.perf_counter_ns()-t)/1000
            assert not bytesfn()
    return '\n'.join(records)
def prepare():
    global a,b
    for k,a in enumerate(xs):
        for j,b in enumerate(ys):
            assert child(oracle)=='OK'
            os.replace('oracle.bin',f'oracle{k}{j}.bin')
assert local or full
rows=1
cap=4
methods=['C','CE','B','E','A4','Z']+(['FFTE','FFTM'] if full else [])
expected=0
with open(out/'metrics.csv','w') as file:
    print('family,engine,n,op,calls,restored,initial,choice8,w1,w2,w4,train_us,cold_us,first7_us,total_us,cpu_us,median_us,min_us,max_us,cv_pct,base_kib,peak_kib,errors,checked,hits,copy_bytes',file=file)
    for n,count in ([(65536,100)] if local else [(65536,1000),(524288,100),(4194304,24)]):
        for op in (1,2):
            rng=np.random.default_rng(seed+10*n+op*100)
            xs,ys=rng.integers(-10,11,(2,3,1,n),dtype=np.int64)
            prepare()
            for family in ('fixed','changing','mixed'):
                pattern=[0 if family=='fixed' else i%3 if family=='changing' else (i%3 if i%24<12 else 0) for i in range(count)]
                training=[(j+1)%3 for j in pattern[:24]]
                order=methods.copy();random.Random(seed+op+n+sum(pattern)).shuffle(order)
                expected+=len(order)*sum(count>=x for x in (24,100,1000))
                for name in order:
                    for line in child(lambda:measure(name)).splitlines():
                        print(line,file=file,flush=True)
                        print('DATA '+line,flush=True)
import csv
records=list(csv.DictReader((out/'metrics.csv').open()))
assert len(records)==expected==len({tuple(r[x] for x in ('family','engine','n','op','calls')) for r in records})
print('PASS',expected,flush=True)
