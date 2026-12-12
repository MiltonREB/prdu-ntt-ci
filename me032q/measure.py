import os,sys,time,ctypes as ct,random,statistics as st,resource
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
full='HEXL_DIR' in os.environ
seed=31415920+int(sys.argv[2][-1]) if sys.argv[2][-1].isdigit() else 31415924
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
    if name=='SciPy':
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
        if tag in ('p','q'):args.insert(0,int(name[1]))
        def call():
            if f(*args):raise RuntimeError(name)
    route=name
    if name.startswith('Q'):
        r=lib.me032q_route(int(name[1]),op,n,rows,cap)
        assert 0<=r<4
        route=['J','O','P0','P1'][r]
    base=peak()
    ts=[];cpu=[];errors=0
    for rep in range(12):
        z.fill(-999999999)
        t=time.perf_counter_ns();c=time.process_time_ns()
        if rep==0 and op==1 and rows==1 and cap==1:
            if name=='K':assert lib.me032k_tune(n)>=0
            if name=='L':assert lib.me032l_begin(n,12,None)>=0
        call()
        cpu.append((time.process_time_ns()-c)/1000)
        ts.append((time.perf_counter_ns()-t)/1000)
        assert 1<=used.value<=cap
        if route=='P1':assert used.value==1
        if name!='SciPy' and name not in ('ACL','HEXL','FLINT','FFTW'):assert not status[:,0].any()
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
old=[(65536,1,1),(65536,1,4),(65536,2,4),(65536,4,1),(65536,4,2),(65536,4,4),(65536,8,4),(262144,4,4),(1048576,1,4)]
new=[(32768,4,4),(131072,1,4),(131072,4,4),(131072,6,4),(262144,2,4),(524288,1,4)]
cases=old+new
if local:cases=[old[5],new[2],new[-1],old[0]]
methods=['J','O','P0','P1','P2','Q0','Q1','Q2','ACL']
route=load('q').me032q_route
for bad in [(3,0,8,1,1),(0,3,8,1,1),(0,0,0,1,1),(0,0,8,0,1),(0,0,8,1,3),(0,0,4194305,1,4)]:
    assert route(*bad)==-1
print('seed',seed,'backend',load('i').me032i_backend(),flush=True)
with open(out/'metrics.csv','w') as file:
    print('engine,n,rows,op,cap,used,cold_us,median_us,min_us,max_us,cpu_us,total12_us,cv_pct,base_kib,peak_kib,errors,checked,route',file=file)
    for n,rows,cap in cases:
        rng=np.random.default_rng(seed+10*n+rows)
        a,b=rng.integers(-10,11,(2,rows,n),dtype=np.int64)
        for op in range(3):
            assert child(oracle)=='OK'
            ref=np.fromfile('oracle.bin',np.int64).reshape(rows,-1)
            order=methods.copy();random.Random(seed+rows+op+n+cap).shuffle(order)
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
assert len(index)==len(records)==len(cases)*3*len(methods)
with (out/'paired.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow(['set','mode','metric','pairs','wins','median_saving_pct','worst_pct'])
    for group,shapes in [('previous',old),('reserved',new)]:
        for name in ['Q0','Q1','Q2']:
            for metric in ['median_us','cpu_us','peak_kib','total12_us']:
                values=[100*(1-float(r[metric])/float(index[key(r),'P0'][metric]))
                        for r in records if r['engine']==name and key(r)[:3] in shapes]
                if values:
                    writer.writerow([group,name,metric,len(values),sum(v>0 for v in values),
                                     round(st.median(values),3),round(min(values),3)])
