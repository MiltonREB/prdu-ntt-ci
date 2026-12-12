from selector import Engine
import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full='HEXL_DIR' in os.environ
seed=81263000+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 81263004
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

    series=None
    if name in ('Strain','Sreuse','Scold','Sshort'):
        engine=Engine('.')
        def call():
            if series.call(ptr(a),ptr(b) if op else None,ptr(z),ptr(status),ct.byref(used)):raise RuntimeError(name)
    elif name=='SciPy':
        from scipy import fft
        used.value=min(cap,rows)
        def call():
            u=fft.rfft((a if op==1 else a[:,::-1]).astype(np.float64),2*n,workers=used.value)
            v=fft.rfft((b if op else a).astype(np.float64),2*n,workers=used.value)
            z[:]=np.rint(fft.irfft(u*v,2*n,workers=used.value)[:,:-1])
    elif name in ['ACL','HEXL','FFTW','FLINT']:
        f=ct.CDLL('./rivals.so').rival
        num=['ACL','HEXL','FFTW','FLINT'].index(name)
        def call():used.value=f(num,*args,cap)
    else:
        tag=name[0].lower()
        lib=load({'p':'p_policy','k':'k_auto'}.get(tag,tag))
        f=getattr(lib,{'p':'prdu_p_batch','k':'me032k_auto_batch'}.get(tag,'me032'+tag+'_batch'))
        args += [ptr(status),cap,ct.byref(used)]
        if tag=='p':args.insert(0,int(name[1]))
        def call():
            if f(*args):raise RuntimeError(name)
    base=peak()
    ts=[];cpu=[];errors=0

    checkpoints={'Strain':[18],'Sshort':[12,30],'Scold':[100,300]}.get(name,[12,30,100,300])
    if local: checkpoints=[min(checkpoints[-1],30)]
    report=[]
    for rep in range(max(checkpoints)):
        z.fill(-999999999)
        t=time.perf_counter_ns();c=time.process_time_ns()
        if rep==0 and name in ('Strain','Sreuse','Scold','Sshort'):
            directory='cold' if name=='Scold' else 'short' if name=='Sshort' else 'saved'
            series=engine.series(directory,30 if name=='Sshort' else 300,op,n,rows,cap)
            assert series.source=={'Scold':'learn','Strain':'learn','Sreuse':'hit','Sshort':'short'}[name]
        call()
        cpu.append((time.process_time_ns()-c)/1000)
        ts.append((time.perf_counter_ns()-t)/1000)
        assert 1<=used.value<=cap and not status[:,0].any()
        errors+=np.count_nonzero(z!=ref)
        if rep+1 in checkpoints:
            if errors:raise RuntimeError((name,errors))
            if series:
                assert series.source!='unsaved' and series.route in ('J','P0')
                if name=='Sreuse':assert series.route==learned
            line=[name,n,rows,op,cap,rep+1,series.route if series else name,used.value,
                  *[round(x,2) for x in (sum(ts),sum(cpu),ts[0],st.median(ts[-10:]),min(ts),max(ts),st.pstdev(ts[-10:])*100/st.mean(ts[-10:]))],
                  base,peak(),errors,(rep+1)*z.size]
            report.append(','.join(map(str,line)))
    return '|'.join(report)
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

n,rows,cap=(131072,6,4) if sys.argv[2].startswith('b') else (65536,4,4)
methods=['J','P0','Scold','Sreuse','Sshort','ACL','SciPy']+(['HEXL','FFTW','FLINT'] if full else [])
os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:4])
assert len(os.sched_getaffinity(0))==4
engine=Engine('.')
probe=engine.series('test',300,0,n,rows,cap)
assert probe.source=='learn'
probe.route='J';probe.save()
assert engine.series('test',300,0,n,rows,cap).source=='hit'
assert engine.series('test',300,1,n,rows,cap).source=='learn'
assert engine.series('test',300,0,n*2,rows,cap).source=='learn'
assert engine.series('test',300,0,n,rows,2).source=='default'
probe.path.write_text('{')
assert engine.series('test',300,0,n,rows,cap).source=='learn'
print('PASS profile checks',seed,flush=True)
rng=np.random.default_rng(seed)
with open(out/'metrics.csv','w') as file:
    print('engine,n,rows,op,cap,calls,route,used,total_us,cpu_us,cold_us,last10_us,min_us,max_us,cv10_pct,base_kib,peak_kib,errors,checked',file=file)
    for op in range(1 if local else 3):
        for train in (True,False):
            a,b=rng.integers(-10,11,(2,rows,n),dtype=np.int64)
            assert child(oracle)=='OK'
            ref=np.fromfile('oracle.bin',np.int64).reshape(rows,-1)
            order=['Strain'] if train else methods.copy()
            random.Random(seed+op).shuffle(order)
            for name in order:
                result=child(lambda:measure(name))
                if train:learned=result.split(',')[6]
                for line in result.split('|'):
                    print(line,file=file,flush=True)
                    print('DATA '+line,flush=True)
            del ref,a,b
import csv
records=list(csv.DictReader((out/'metrics.csv').open()))
assert len(records)==(len(methods)+1 if local else 3*(1+4*(len(methods)-1)))
assert len({(r['op'],r['engine'],r['calls']) for r in records})==len(records)
print('PASS rows',len(records))
