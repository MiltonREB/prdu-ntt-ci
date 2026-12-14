import sys,resource,time
import numpy as np
from scipy import fft
n,l,op,seed=map(int,sys.argv[1:])
out=np.empty(2*l-1,np.int32)
with open('answers.bin','rb') as f:
 for i in range(16,32):
  a,b=np.fromfile('input'+str(i),np.int32).reshape(2,l)
  ref=np.fromfile(f,np.int32,count=n)
  c=time.process_time_ns();start=time.perf_counter_ns()
  x=fft.rfft(a if op==1 else a[::-1],n,workers=4)
  x*=fft.rfft(b,n,workers=4)
  out[:]=np.rint(fft.irfft(x,n,workers=4)[:out.size])
  wall=(time.perf_counter_ns()-start)/1000;cpu=(time.process_time_ns()-c)/1000
  assert np.array_equal(out,ref[:out.size])
  print(n,op,i//8,i%8,9,'S',0,seed+n+op*10000+i//8*1000+i%8*10,0,0,0,0,wall,0,wall,cpu,0,out.size,0,'S',0,sep=',')
print('RSS',n,op,0,9,'S',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,file=sys.stderr)
