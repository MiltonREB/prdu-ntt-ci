#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports33J
out=$(realpath reports33J)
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
methods=(F1 F4 H I ACL SCI1 SCI4)
sizes=(1024 262144)
seed=87314024
if [[ ${1:-local} != local ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
  methods+=(HEXL FFT1 FFT4 FLINT)
  sizes=(131072 524288 4194304)
  seed=$((87314020+${1: -1}))
fi
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* out/int32_t* out/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/rivals.cpp" > rivals.cpp
ext=()
if [[ ${1:-local} != local ]]; then
 sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/flint.c" > flint.c
 gcc -O3 -c flint.c
 ext=(-lfftw3_threads -lfftw3 flint.o -lflint -lgmp)
fi
g++ -std=c++17 -O3 -fopenmp -mavx2 -I. -I"$acl" "$src/external.cpp" "${extra[@]}" "${ext[@]}" -o external
sed '/^ if(ref){/a\ ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),2*n).write((char*)v.data(),2*n);' "$src/../me033i/bench.cpp" > bench.cpp
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps -I"$src/../me033i" bench.cpp "${extra[@]}" -o bench
echo 'engine,n,op,rep,threads,seed,psi,workspace_us,plan_us,time_us,cpu_us,base_kib,planned_kib,peak_kib,errors,checked,session,hit,policy_us,event' > "$out/metrics.csv"
for session in 1 2; do
for n in "${sizes[@]}"; do
  for op in 1 2; do
  ./bench "$n" "$seed" REF "$op" "$session"
  arms=("${methods[@]}")
  for ((k=0;k<${#arms[@]};k++)); do
    m=${arms[(k+seed+session+op)%${#arms[@]}]}
    case "$m" in
     ACL|FFT*|FLINT) cmd=(./external);;
     SCI*) cmd=(python3 "$src/scipy_row.py");;
     *) cmd=(./bench);;
    esac
    "${cmd[@]}" "$n" "$seed" "$m" "$op" "$session" > current.log
    test "$(grep -c '^DATA ' current.log)" = 8
    sed -n 's/^DATA //p' current.log >> "$out/metrics.csv"
  done
  done
done
done
gzip -nc "$out/metrics.csv" | base64 -w 160 | sed 's/^/JCSV /'
sha256sum "$out/metrics.csv" | sed 's|  .*/metrics.csv|  reports33J/metrics.csv|'
