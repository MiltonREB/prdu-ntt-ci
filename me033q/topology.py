import os
from pathlib import Path
def key(cpu):
    base=Path('/sys/devices/system/cpu')/f'cpu{cpu}'/'topology'
    try:
        return tuple(int((base/item).read_text()) for item in ['physical_package_id','core_id'])
    except (ValueError,OSError):
        return (-1,-1)
cpus=sorted(os.sched_getaffinity(0))[:4]
assert len(cpus)==4
seen=set()
order=[]
for c in cpus:
    k=key(c)
    if k not in seen:
        seen.add(k)
        order.append(c)
if len(order)<2:
    order=[cpus[0],cpus[2]]
order.extend(c for c in cpus if c not in order)
print(','.join(map(str,order))+'_'+'.'.join('%d:%d:%d'%(c,*key(c)) for c in cpus))
