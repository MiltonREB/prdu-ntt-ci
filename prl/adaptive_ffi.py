"""PRL-04.3: binary-safe FFI for the small transform bucket."""
from adaptive import AdaptiveVerifier,validate
import ctypes as C
import numpy as np

class FFIAdaptiveVerifier(AdaptiveVerifier):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        from n093_common import Plan
        self._resident_plan=Plan
        self._simd=int(bool(self._resident.n093_simd_available()))
        from n089_common import Plan as SmallPlan,load_n089
        self._small_plan=SmallPlan;self._small=load_n089()
        # Private binding: keep original ctypes signatures unchanged for other callers.
        self._small_execute=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_char_p,C.c_int,C.c_void_p,C.c_int)(("n089_execute",self._small))
    def _execute(self,p,b,t):
        if p.lib is not self._small:return p.call(b,t)
        # Immutable validated bytes remain alive across the synchronous native call.
        # c_char_p passes embedded NULs; the kernel uses explicit length, not strlen.
        out=np.empty(2*len(b)-1,dtype=np.uint32)
        rc=self._small_execute(p.ptr,b,len(b),out.ctypes.data,t)
        if rc:raise ValueError(rc)
        return out
    def correlate(self,bits,mode="resident"):
        b=validate(bits);n=len(b);t=self.threads_for(n,mode)
        with self._lock:
            if self._closed:raise RuntimeError("closed")
            if mode=="single":
                self.ephemeral+=1
                with self._Plan(self._fast,n,t) as p:return p.call(b,t)
            # The facade owns the cache; the same outer lock serializes lookup,
            # execution, close and stats. Keep the frozen LRU representation.
            key=1<<(2*n-2).bit_length()
            size=4*(key-1)*(1+self._simd)
            if size>self.budget:
                self.ephemeral+=1
                with self._Plan(self._fast,n,t) as p:return p.call(b,t)
            cache=self._cache
            entry=cache.plans.get(key)
            if entry is not None:
                p,_=entry;cache.plans.move_to_end(key)
                out=self._execute(p,b,t);self.hits+=1;return out
            while cache.bytes+size>self.budget:
                _,(p,s)=cache.plans.popitem(last=False);p.__exit__();cache.bytes-=s
            # N089 and N093 use the same transform size and root-table layout.
            # Select by transform bucket, not exact length, to preserve shared-plan identity.
            p=self._small_plan(self._small,n) if key==8192 else self._resident_plan(self._resident,n,t)
            cache.plans[key]=(p,size);cache.bytes+=size
            out=self._execute(p,b,t);self.misses+=1;return out
