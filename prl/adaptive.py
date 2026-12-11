"""Experimental public-facing facade. Frozen historical kernels are loaded, not rewritten."""
import json, subprocess, threading, sys
from pathlib import Path

MAX_LENGTH=2**22
# PRL-03 policy for exact tested sizes only. No interpolation or virtualisation heuristic.
WARM={4096:2,20000:2,100000:1,500000:2,4194304:2}
def validate(bits):
    if type(bits) is not bytes or not 2<=len(bits)<=MAX_LENGTH or len(bits)%2:
        raise ValueError("expected even length bytes, 2..2**22")
    if bits.count(0)!=len(bits)//2 or bits.count(1)!=len(bits)//2:
        raise ValueError("expected balanced binary bytes")
    return bits

class AdaptiveVerifier:
    """Serialized API; budget limits retained root-table bytes, not total process RSS."""
    def __init__(self,source,router,budget=128*1024*1024,requested=4):
        if type(requested) is not int or not 1<=requested<=4: raise ValueError("requested")
        if type(budget) is not int or budget<0: raise ValueError("budget")
        self.source=Path(source).resolve()
        sys.path.insert(0,str(self.source/"experimental"))
        from n0921_common import Plan,load_n0921
        from n093_common import load_n093
        from persist_n093 import ResidentCache,layout
        self._Plan=Plan; self._fast=load_n0921();self._resident=load_n093()
        self._layout=layout;self._cache=ResidentCache(self._resident,budget)
        self.budget=budget;self.requested=requested;self.router=Path(router).resolve()
        self.hardware=json.loads(subprocess.check_output([str(self.router),str(requested)],text=True))
        self.eligible=self.hardware["eligible"]
        if type(self.eligible) is not int or not 1<=self.eligible<=requested:raise RuntimeError("invalid router result")
        self._lock=threading.RLock();self._closed=False
        self.hits=self.misses=self.ephemeral=0
    def threads_for(self,n,mode):
        if mode=="single": desired=2 if n in WARM else 1
        elif mode=="resident": desired=WARM.get(n,1)
        else:raise ValueError("mode")
        return min(desired,self.eligible)
    def correlate(self,bits,mode="resident"):
        b=validate(bits);n=len(b);t=self.threads_for(n,mode)
        with self._lock:
            if self._closed:raise RuntimeError("closed")
            key,_,size=self._layout(self._resident,n)
            if mode=="single" or size>self.budget:
                self.ephemeral+=1
                with self._Plan(self._fast,n,t) as p:return p.call(b,t)
            hit=key in self._cache.plans
            out=self._cache.call(b,t)
            if hit:self.hits+=1
            else:self.misses+=1
            return out
    def stats(self):
        with self._lock:
            return dict(hits=self.hits,misses=self.misses,ephemeral=self.ephemeral,table_bytes=self._cache.bytes,
                        table_budget=self.budget,plans=len(self._cache.plans),eligible=self.eligible,closed=self._closed)
    def close(self):
        with self._lock:
            if not self._closed:self._cache.close();self._closed=True
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
