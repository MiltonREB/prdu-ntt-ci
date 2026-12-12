"""Reusable ME03.2S batch dispatcher. One instance per non-interleaved series."""
import ctypes as ct
import hashlib,json,os,tempfile
from pathlib import Path

class Engine:
    def __init__(self,root):
        root=Path(root).resolve()
        def load(tag):return ct.CDLL(str(root/('libme032'+tag+'.so')))
        self.j=load('j').me032j_batch
        self.p=load('p_policy').prdu_p_batch
        self.r=load('r')
        cpu=Path('/proc/cpuinfo').read_text().split('\n\n')[0]
        fields=[x for x in cpu.splitlines() if x.startswith(('model name','vendor_id','stepping','microcode','flags'))]
        h=hashlib.sha256(repr(fields).encode())
        for path in [Path(__file__),*sorted(root.glob('libme032*.so')),root/'deps/build/libme031.so']:
            h.update(path.read_bytes())
        self.key=h.hexdigest()

    def series(self,directory,expected,op,n,rows,cap):
        return Series(self,directory,expected,op,n,rows,cap)

class Series:
    def __init__(self,engine,directory,expected,op,n,rows,cap):
        self.e=engine
        if (expected<1 or op not in (0,1,2) or not 1<=n<=4194304 or
                not 1<=rows<=65536 or cap not in (1,2,4)): raise ValueError('shape')
        self.op,self.n,self.rows,self.cap=op,n,rows,cap
        self.route='P0'
        self.source='default'
        self.step=0
        affinity=sorted(os.sched_getaffinity(0))
        if n<65536 or not 4<=rows<=7 or cap!=4 or len(affinity)<4:return
        key=[engine.key,op,n,rows,cap,affinity,os.getenv('OMP_WAIT_POLICY'),os.getenv('OMP_THREAD_LIMIT')]
        self.key=hashlib.sha256(json.dumps(key).encode()).hexdigest()
        self.path=Path(directory)/(self.key+'.json')
        try:
            saved=json.loads(self.path.read_text())
            if isinstance(saved,dict) and saved.get('key')==self.key and saved.get('route') in ('J','P0'):
                self.route=saved['route']
                self.source='hit'
                return
        except (OSError,ValueError):pass
        if expected<100:
            self.route='J'
            self.source='short'
        else:
            self.e.r.me032r_reset()
            self.route='R1'
            self.source='learn'

    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile('w',dir=self.path.parent,delete=False) as f:
            json.dump(dict(key=self.key,route=self.route),f)
        try:os.replace(f.name,self.path)
        finally:Path(f.name).unlink(missing_ok=True)

    def call(self,a,b,z,status,used):
        args=(self.op,self.n,self.rows,a,b,z,status,self.cap,used)
        if self.route=='J':return self.e.j(*args)
        if self.route=='P0':return self.e.p(0,*args)
        rc=self.e.r.me032r_batch(1,*args)
        if rc:return rc
        self.step+=1
        if self.step==18:
            decision=self.e.r.me032r_choice()
            if decision not in (0,1):raise RuntimeError('unfinished calibration')
            self.route=('P0','J')[decision]
            try:self.save()
            except OSError:self.source='unsaved'
        return 0
