import os,sys,pathlib
allowed=sorted(os.sched_getaffinity(0))
def core(i):
    p=pathlib.Path(f'/sys/devices/system/cpu/cpu{i}/topology')
    try:return tuple((p/name).read_text().strip() for name in ('physical_package_id','core_id'))
    except OSError:return None
cpus=[]
for i in allowed:
    if core(i) not in [core(j) for j in cpus]: cpus.append(i)
cpus=(cpus+[i for i in allowed if i not in cpus])[:4]
assert len(cpus)>=2
os.sched_setaffinity(0,cpus)
os.environ.update(OMP_PLACES=','.join('{%d}'%i for i in cpus),OMP_PROC_BIND='close',OMP_NUM_THREADS=str(len(cpus)))
print('CPU',[(i,core(i)) for i in cpus],file=sys.stderr,flush=True)
os.execv('./bench',['./bench'])
