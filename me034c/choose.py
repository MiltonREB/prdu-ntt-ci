"""Offline tuning. Only session 1 is admissible for fitting."""
import csv,sys,statistics as st,math
fixed=['CPU','Z10','W12','U14','RMEM2']
goals=['C','FAST','STABLE','ECO','RAM']
def choose(rows,n,op,budget=117440512,cap=4):
 if n not in (65536,1048576,8388608) or op not in (1,2):raise ValueError('shape')
 scores={}
 for e in fixed:
  g=[r for r in rows if r['engine']==e and int(r['n'])==n and int(r['op'])==op and int(r['session'])==1]
  if sorted(int(r['rep']) for r in g)!=list(range(8)):raise ValueError('incomplete')
  if any(int(r['errors']) or int(r['checked'])!=n for r in g):raise ValueError('verification')
  form=int(g[0]['storage'])
  if form not in (2,3,4):raise ValueError('storage')
  if any(int(r['storage'])!=form for r in g):raise ValueError('mixed format')
  if max(int(r['threads']) for r in g)>cap or (18-2*form)*n-(4 if form==4 else 8)>budget:continue
  t=[float(r['time_us']) for r in g]
  cpu=[float(r['cpu_us']) for r in g]
  rss=[float(r['peak_kib']) for r in g]
  if not all(math.isfinite(x) and x>0 for x in t+cpu+rss):raise ValueError('metric')
  scores[e]=(st.median(t),sum(cpu),max(rss),st.pstdev(t)/st.mean(t))
 if not scores:raise ValueError('insufficient budget or workers')
 floor=min(x[0] for x in scores.values())
 def best(i,slack=math.inf):
  return min((e for e,x in scores.items() if x[0]<=floor*slack),key=lambda e:(scores[e][i],scores[e][0],e))
 # Within 3% of best latency, reward lower RSS, CPU and dispersion.
 def cost(e):
  t,c,m,v=scores[e]
  return t/floor+.30*m/min(x[2] for x in scores.values())+.025*c/min(x[1] for x in scores.values())+.10*min(v,.1)
 return [min((e for e,x in scores.items() if x[0]<=floor*1.03),key=cost),best(0),best(3,1.15),best(1),best(2)]
if __name__=='__main__':
 with open(sys.argv[1]) as f:print(*choose(list(csv.DictReader(f)),*map(int,sys.argv[2:])))
