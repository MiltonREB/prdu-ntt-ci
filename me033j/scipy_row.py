import sys,os,resource,time
n,seed,m,op,session=sys.argv[1:]
n,seed,op,session=map(int,[n,seed,op,session])
t=int(m[-1])
os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:t])
assert len(os.sched_getaffinity(0))==t
import numpy as np
from scipy import fft
def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
base=rss()
for rep in range(8):
 a,b=np.fromfile('in'+str(rep),dtype=np.int32).reshape(2,-1)
 ref=np.fromfile('ref'+str(rep),dtype=np.int32)
 c=time.process_time_ns();start=time.perf_counter_ns()
 x=fft.rfft(a if op==1 else a[::-1],n,workers=t)
 x*=fft.rfft(b,n,workers=t)
 y=fft.irfft(x,n,workers=t,overwrite_x=True)
 out=np.rint(y[:-1]).astype(np.int32)
 elapsed=(time.perf_counter_ns()-start)/1000;cpu=(time.process_time_ns()-c)/1000
 errors=np.count_nonzero(out!=ref[:-1])
 print(f'DATA {m},{n},{op},{rep},{t},{seed+2000*session+100*rep+10000*op+n},,0,0,{elapsed:.3f},{cpu:.3f},{base},{base},{rss()},{errors},{n-1},{session},0,0,0')
 assert not errors
 del x,y,out
