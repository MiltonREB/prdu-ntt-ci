#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
export A_CAP=4 A_BYTES=117440512
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports34J
out=$(realpath reports34J)
src=$(realpath me033j)
acl=$(realpath acl)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
cp "$src/../me032h/wide.inc" "$src/../me032i/lanes.inc" deps/
patch -o deps/n0921h.inc deps/n0921.inc < "$src/../me032h/stage.patch"
patch -o deps/n0921i.inc deps/n0921h.inc < "$src/../me032i/lanes.patch"
sed '1i static bool force_avx2=false;' deps/n0921i.inc | sed 's/__builtin_cpu_supports("avx512f")/(!force_avx2 \&\& __builtin_cpu_supports("avx512f"))/g' > deps/n0921e.inc
sed -i 's/explicit Plan(size_t size,int threads)/explicit Plan(size_t size,int threads,bool inverse=false)/;s@wlen=power(G,(P-1)/n)@wlen=power(inverse?power(G,P-2):G,(P-1)/n)@' deps/n0921e.inc
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* out/int32_t* out/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/rivals.cpp" > rivals.cpp
sed '/^ if(ref){/a\ ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),2*n).write((char*)v.data(),2*n);' "$src/../me033i/bench.cpp" > bench.cpp
cp "$src/../me033k/kernel.hpp" .
cp "$src/../me033t/selector.hpp" base.hpp
cp "$src/../me033u/selector.hpp" u.hpp
cp "$src/../me033v/selector.hpp" .
cp "$src/../me033x/x.hpp" .
sed -i '/#include "policy.hpp"/a #include "kernel.hpp"
s/m=="F1"?1:4/m=="F1"||m=="K1"?1:4/
s/m=="I"/(m=="I"||m=="KI")/g
s/profile=m=="K"?"original":"ip-"/profile=m=="K"?"original":(m=="KI"?"kp-":"ip-")+string("")/
s/ fillin(a,b,op);plan->dif(a,t);/ if(m=="K1"||m=="K4"||m=="KI"){linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,t);}else{ fillin(a,b,op);plan->dif(a,t);/
 /if(online \&\& rep<4)costs/i }
' bench.cpp
cp "$src/external.cpp" "$src/scipy_row.py" .
python3 "$src/../me034a/adapt.py"
dir="$src/../me034f"
flags=(-std=c++17 -O3 -mavx2 -fopenmp -I. -Ideps)
sed 's/t(kind==2?2:4)/t(kind==1?1:4)/;s/else if(w.t==2)/else if(w.t==1)/;s/corr,2,l/corr,1,l/;s/linear_k<true>/linear_k<false>/' "$dir/worker.cpp" >one.cpp
g++ "${flags[@]}" -shared -fPIC -Wl,-Bsymbolic one.cpp -o full.so
cp "$src/../me033z/recover.hpp" deps/
python3 "$src/../me033z/adapt.py"
g++ "${flags[@]}" -DTEN -shared -fPIC -Wl,-Bsymbolic "$dir/worker.cpp" -o ten.so
g++ "${flags[@]}" -I"$acl" "$src/../me034j/long.cpp" ./full.so ./ten.so -o resident
export CPU_LABEL="$(grep -m1 'model name' /proc/cpuinfo)"
echo "$CPU_LABEL"
sizes=(65536)
id=0
if [[ $# -gt 0 ]];then
 sizes=(1048576 8388608);id=${1: -1}
 g++ -O3 -mavx2 -std=c++17 "$src/../me034j/fft.cpp" -lfftw3_threads -lfftw3 -o fft
fi
seed=$((237500010+id))
op=$((1+id%2))
echo 'n,op,batch,rep,slot,arm,kind,seed,create,allocate,plan_us,buffer_us,kernel_us,copy_us,wall_us,cpu_us,release_us,checked,errors,policy,choose_us' > "$out/metrics.csv"
: > "$out/rss.txt"
trap 'tail -16 "$out/rss.txt"' ERR
for n in "${sizes[@]}";do
 case "$n" in 65536) l=30203;;1048576) l=492019;;8388608) l=4147031;;esac
 ./resident "$n" "$l" "$op" "$seed" ref 12 0
 arms=(J I C A B D)
 for slot in 0 1 2 3 4 5;do
  m=${arms[$(((id+slot)%6))]}
  case "$m" in
   C|A|D) export OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1;;
   *) export OMP_NUM_THREADS=4 OMP_THREAD_LIMIT=4;;
  esac
  if [[ $m == B || $m == D ]];then
   if ((id==0));then continue;fi
   t=1
   if [[ $m == B ]];then t=4;fi
   ./fft "$n" "$l" "$op" "$seed" "$t" >> "$out/metrics.csv" 2>> "$out/rss.txt"
  else
   ./resident "$n" "$l" "$op" "$seed" "$m" 14 "$slot" >> "$out/metrics.csv" 2>> "$out/rss.txt"
  fi
 done
done
awk -F, 'NR>1 && ($6=="A" || $6=="C" || $6=="D"){w[$6]+=$15;c[$6]+=$16} END{for(m in w){print m,c[m]/w[m];if(c[m]>1.02*w[m])exit 1}}' "$out/metrics.csv"
cat "$out/rss.txt"
gzip -nc "$out/metrics.csv" | base64 -w 160 | sed 's/^/JCSV /'
sha256sum "$out/metrics.csv"
