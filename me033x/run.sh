#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports33X
out=$(realpath reports33X)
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
extra=()
methods=(U14 X W12 X2 W X12 RMEM2 X1)
sizes=(65536 1048576)
seed=157700015
if [[ ${1:-local} != local ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
  methods+=(ACL SCI1 SCI4 FFT1 FFT4 HEXL FLINT)
  sizes=(65536 1048576 2097152 4194304 8388608)
  seed=$((157700010+${1: -1}))
fi
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* out/int32_t* out/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/rivals.cpp" > rivals.cpp
ext=()
if [[ ${1:-local} != local ]]; then
 sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/flint.c" > flint.c
 gcc -O3 -c flint.c
 ext=(-lfftw3_threads -lfftw3 flint.o -lflint -lgmp)
fi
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
python3 "$src/../me033x/adapt.py"
g++ -std=c++17 -O3 -fopenmp -mavx2 -I. -I"$acl" external.cpp "${extra[@]}" "${ext[@]}" -o external
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps -I"$src/../me033i" bench.cpp "${extra[@]}" -o bench
echo 'engine,n,op,rep,threads,seed,psi,workspace_us,plan_us,time_us,cpu_us,base_kib,planned_kib,peak_kib,errors,checked,session,hit,policy_us,storage,cal_us,cal_cpu,score1,score2,score4,read_us,write_us' > "$out/metrics.csv"
export CPU_LABEL="$(grep -m1 "model name" /proc/cpuinfo)"
export TOPOLOGY=$(python3 "$src/../me033t/topology.py")
test -n "$TOPOLOGY"
echo "QTOPO $TOPOLOGY" | tee "$out/topology.txt"
for session in 1; do
for n in "${sizes[@]}"; do
  case "$n" in
   8192) LENGTH=4096;;
   16384) LENGTH=7777;;
   32768) LENGTH=15361;;
   65536) LENGTH=30011;;
   262144) LENGTH=110003;;
   131072) LENGTH=60001;;
   524288) LENGTH=190001;;
   1048576) LENGTH=480007;;
   8388608) LENGTH=4110017;;
   2097152) LENGTH=981007;;
   4194304) LENGTH=2040029;;
  esac
  export LENGTH PADDED="$n" TILE=4096
  for op in 1 2; do
  export REPS=12
  ./bench "$n" "$seed" REF "$op" "$session"
  arms=("${methods[@]}")
  for ((k=0;k<${#arms[@]};k++)); do
    m=${arms[(k+seed+session+op)%${#arms[@]}]}
    label="$m"
    if [[ "$n" == 8388608 && "$m" == HEXL ]]; then continue; fi
    rows=12
    case "$m" in ACL|SCI*|FFT*|HEXL|FLINT) rows=8;; esac
    export REPS=$rows
    export LAYOUT="$label"
    export TILE=4096
    case "$m" in
      X|X1|X2|X12|W|W12|U14|U1|V|RMEM2|RVEL-M|RMEM|RVEL|REQ|RCPU) m=B2;;
      T4) TILE=16384; m=K4;;
      W1) TILE=65536; m=K1;;
      B4) TILE=16384; m=K${m:1};;
    esac
    case "$m" in
     ACL|FFT*|FLINT) cmd=(./external);;
     SCI*) cmd=(python3 scipy_row.py);;
     *) cmd=(./bench);;
    esac
    "${cmd[@]}" "$n" "$seed" "$m" "$op" "$session" > current.log
    test "$(grep -c '^DATA ' current.log)" = "$rows"
    sed -n "s/^DATA $m,/$label,/p" current.log >> "$out/metrics.csv"
  done
  done
done
done
gzip -nc "$out/metrics.csv" | base64 -w 160 | sed 's/^/XCSV /'
sha256sum "$out/metrics.csv" | sed 's|  .*/metrics.csv|  reports33X/metrics.csv|'
