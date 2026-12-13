import csv,sys,os,json,statistics,math,hashlib
from pathlib import Path
def shortlist(n,model):
 if n==65536:return ['RMEM2','U14']
 if n not in (1048576,8388608):raise ValueError('unsupported length')
 if '7763' in model:return ['Z10','W12']
 return ['U14','W12']
def decide(rows,n,op,model):
 pair=shortlist(n,model)
 scores=[]
 for tag in ['P','Q']:
  g=[r for r in rows if r['engine']==tag and int(r['session'])==1 and int(r['op'])==op and int(r['n'])==n]
  if sorted(int(r['rep']) for r in g)!=list(range(4)):raise ValueError('missing probes')
  if any(int(r['errors']) or int(r['checked'])!=n for r in g):raise ValueError('invalid output')
  seeds=sorted(int(r['seed']) for r in g)
  if scores and seeds!=prev:raise ValueError('unpaired')
  prev=seeds
  t=[float(r['time_us']) for r in g]
  if any(not math.isfinite(x) or x<=0 for x in t):raise ValueError('invalid time')
  scores.append(statistics.median(t))
 return pair[int(scores[1]<scores[0]*(.97 if n==65536 else 1.01 if pair[0]=='U14' else .98))]
def digest(key,method):
 return hashlib.sha256(json.dumps([key,method]).encode()).hexdigest()
def save(path,key,m):
 tmp=path.with_suffix('.tmp')
 tmp.write_text(json.dumps([m,digest(key,m)]))
 tmp.replace(path)
def read(path,key,pair):
 try:
  m,h=json.loads(path.read_text())
  if m in pair and h==digest(key,m):return m
 except (ValueError,TypeError,OSError):pass
 return None
if __name__=='__main__':
 mode,source,N,O=sys.argv[1:]
 n,op=int(N),int(O)
 model=os.environ['CPU_LABEL']
 key=['34D-1',model,os.environ['TOPOLOGY'],N,os.environ['LENGTH'],O,4,117440512]
 path=Path('D-'+N+'-'+O)
 pair=shortlist(n,model)
 if mode=='pair':print(*pair)
 elif mode=='fit':
  with open(source) as f:m=decide(list(csv.DictReader(f)),n,op,model)
  save(path,key,m)
  print(m)
 elif mode=='reuse':
  m=read(path,key,pair)
  if not m:raise ValueError('recalibration required')
  print(m)
 else:raise ValueError(mode)
