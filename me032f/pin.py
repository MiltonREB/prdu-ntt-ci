import os,sys,pathlib
allowed=sorted(os.sched_getaffinity(0))
assert len(allowed)>=2
def core(i):
    p=pathlib.Path(f'/sys/devices/system/cpu/cpu{i}/topology')
    try:return tuple((p/name).read_text().strip() for name in ('physical_package_id','core_id'))
    except OSError:return None
first=allowed[0]
second=next((x for x in allowed[1:] if core(x)!=core(first)),allowed[1])
os.sched_setaffinity(0,{first,second})
print('CPU',first,second,core(first),core(second),file=sys.stderr,flush=True)
os.environ['OMP_PLACES']=f'{{{first}}},{{{second}}}'
os.environ['OMP_PROC_BIND']='close'
os.execv('./bench',['./bench'])
