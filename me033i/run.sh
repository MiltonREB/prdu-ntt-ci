#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports33I
out=$(realpath reports33I)
src=$(realpath me033i)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
cp "$src/../me032h/wide.inc" "$src/../me032i/lanes.inc" deps/
patch -o deps/n0921h.inc deps/n0921.inc < "$src/../me032h/stage.patch"
patch -o deps/n0921i.inc deps/n0921h.inc < "$src/../me032i/lanes.patch"
sed '1i static bool force_avx2=false;' deps/n0921i.inc | sed 's/__builtin_cpu_supports("avx512f")/(!force_avx2 \&\& __builtin_cpu_supports("avx512f"))/g' > deps/n0921e.inc
sed -i 's/explicit Plan(size_t size,int threads)/explicit Plan(size_t size,int threads,bool inverse=false)/;s@wlen=power(G,(P-1)/n)@wlen=power(inverse?power(G,P-2):G,(P-1)/n)@' deps/n0921e.inc
extra=()
methods=(F1 F4 H I)
sizes=(1024 262144)
seed=86312024
if [[ ${1:-local} != local ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
  methods+=(HEXL)
  sizes=(262144 524288 4194304)
  seed=$((86312020+${1: -1}))
fi
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps "$src/bench.cpp" "${extra[@]}" -o bench
echo 'engine,n,op,rep,threads,seed,psi,workspace_us,plan_us,time_us,cpu_us,base_kib,planned_kib,peak_kib,errors,checked,session,hit,policy_us,event' > "$out/metrics.csv"
./bench 1024 1 REF 1 1
H_CPUS=1 H_BYTES=16376 ./bench 1024 1 H 1 1 > cap.log
awk -F, '$5!=1 || $15!=0 {exit 1} END {if(NR!=8)exit 1}' cap.log
H_BYTES=16375 ./bench 1024 1 H 1 1 && exit 1 || test $? = 42
H_CPUS=0 ./bench 1024 1 H 1 1 && exit 1 || test $? = 43
./bench 262144 1 REF 1 1
echo 4 > profile-h1-262144-1
H_CPUS=1 ./bench 262144 1 H 1 1 > cap.log
awk -F, '$5!=1 || $15!=0 || $18!=0 {exit 1} END {if(NR!=8)exit 1}' cap.log
rm profile-h1-262144-1
./bench
./bench 262144 1 I 1 1 > init.log
cp ip-262144-1 pristine
for mode in I_CPU_FIRST=1 I_MEMORY_FIRST=1 H_CPUS=1; do
 env "$mode" ./bench 262144 1 I 1 1 > cap.log
 awk -F, '$5!=1 || $15!=0 || $18!=0 {exit 1} END {if(NR!=8)exit 1}' cap.log
done
H_BYTES=4194295 ./bench 262144 1 I 1 1 && exit 1 || test $? = 42
sed 's/^i1-/other-/' pristine > ip-262144-1
./bench 262144 1 I 1 1 > bad.log
awk -F, '$18!=0 {exit 1}' bad.log
awk '{print $1, $2, 0.001}' pristine > ip-262144-1
./bench 262144 1 I 1 1 > drift.log
awk -F, '$18!=1 {exit 1} $20==1{a++} $20>=2{b++} END{if(a!=1 || b!=1)exit 1}' drift.log
rm ip-262144-1
echo "CAPS OK"
for session in 1 2; do
for n in "${sizes[@]}"; do
  for op in 1 2; do
  ./bench "$n" "$seed" REF "$op" "$session"
  arms=("${methods[@]}")
  if [[ $session == 2 && $n -ge 262144 ]]; then arms+=(K); cp "ip-$n-$op" original; fi
  for ((k=0;k<${#arms[@]};k++)); do
    m=${arms[(k+seed+session+op)%${#arms[@]}]}
    ./bench "$n" "$seed" "$m" "$op" "$session" > current.log
    cat current.log
    sed -n 's/^DATA //p' current.log >> "$out/metrics.csv"
  done
  done
done
done
sha256sum "$out/metrics.csv" | sed 's|  .*/metrics.csv|  reports33I/metrics.csv|'
