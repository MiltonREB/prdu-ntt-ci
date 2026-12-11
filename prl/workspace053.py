"""One private scratch per lane; plan shared read-only, outputs independently owned."""
import ctypes as C,sys,threading
from pathlib import Path
import numpy as np
class WorkspacePlan:
 def __init__(self,source,n,threads=1):
  self.lib=C.CDLL(str(Path(source).resolve()/'experimental'/('n093_workspace.dll' if sys.platform=='win32' else 'libn093_workspace.so')))
  L=self.lib; P=C.c_void_p; I=C.c_int; B=C.c_char_p
  for name,args,ret in [('n093_plan_create_threads',[I,I],P),('n093_plan_destroy',[P],None),('n093_workspace_create',[I],P),('n093_workspace_destroy',[P],None),('n093_execute',[P,B,I,P,I],I),('n093_execute_ws',[P,P,B,I,P,I],I)]:
   f=getattr(L,name);f.argtypes=args;f.restype=ret
  self.n=n;self.size=1<<(2*n-2).bit_length();self.lock=threading.RLock();self.ptr=L.n093_plan_create_threads(n,threads);self.ws=None
  if not self.ptr:raise MemoryError('plan')
  self.ws=L.n093_workspace_create(n)
  if not self.ws:self.close();raise MemoryError('workspace')
 def call(self,b,t=1,reuse=True):
  if type(b) is not bytes or not 2<=len(b)<=2**22 or len(b)%2 or 1<<(2*len(b)-2).bit_length()!=self.size:raise ValueError('input')
  if type(t) is not int or not 1<=t<=4:raise ValueError('threads')
  with self.lock:
   if not self.ptr:raise RuntimeError('closed')
   out=np.empty(2*len(b)-1,np.uint32);L=self.lib
   rc=L.n093_execute_ws(self.ptr,self.ws,b,len(b),out.ctypes.data,t) if reuse else L.n093_execute(self.ptr,b,len(b),out.ctypes.data,t)
   if rc:raise ValueError(rc)
   return out
 def close(self):
  with self.lock:
   if self.ws:self.lib.n093_workspace_destroy(self.ws);self.ws=None
   if self.ptr:self.lib.n093_plan_destroy(self.ptr);self.ptr=None
 def __enter__(self):return self
 def __exit__(self,*args):self.close()
