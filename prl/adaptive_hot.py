"""PRL-04.4: specialize only the established resident 4096-bit cache-hit path."""
import numpy as np
from adaptive import validate
from adaptive_ffi import FFIAdaptiveVerifier

class HotAdaptiveVerifier(FFIAdaptiveVerifier):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._threads4096=self.threads_for(4096,"resident")
    def correlate(self,bits,mode="resident"):
        if mode!="resident" or type(bits) is not bytes or len(bits)!=4096:
            return super().correlate(bits,mode)
        b=validate(bits)
        with self._lock:
            if self._closed:raise RuntimeError("closed")
            cache=self._cache
            entry=cache.plans.get(8192)
            if entry is None or entry[0].lib is not self._small:
                return super().correlate(b,mode)
            # Same validated input, plan ownership, LRU and lock as parent.
            p,_=entry
            cache.plans.move_to_end(8192)
            out=np.empty(8191,dtype=np.uint32)
            rc=self._small_execute(p.ptr,b,4096,out.ctypes.data,self._threads4096)
            if rc:raise ValueError(rc)
            self.hits+=1
            return out
