#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports33E2
out=$(realpath reports33E2)
src=$(realpath me033e2)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
cp "$src/../me032h/wide.inc" "$src/../me032i/lanes.inc" deps/
patch -o deps/n0921h.inc deps/n0921.inc < "$src/../me032h/stage.patch"
patch -o deps/n0921i.inc deps/n0921h.inc < "$src/../me032i/lanes.patch"
sed '1i static bool force_avx2=false;' deps/n0921i.inc | sed 's/__builtin_cpu_supports("avx512f")/(!force_avx2 \&\& __builtin_cpu_supports("avx512f"))/g' > deps/n0921e.inc
sed -i 's/explicit Plan(size_t size,int threads)/explicit Plan(size_t size,int threads,bool inverse=false)/;s@wlen=power(G,(P-1)/n)@wlen=power(inverse?power(G,P-2):G,(P-1)/n)@' deps/n0921e.inc
extra=()
methods=(P512 INV512)
sizes=(1024 131072 1048576)
seed=82312024
if [[ ${1:-local} != local ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
  methods+=(HEXL)
  sizes=(8192 65536 131072 524288 1048576 2097152 4194304)
  seed=$((82312020+${1: -1}))
fi
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps "$src/bench.cpp" "${extra[@]}" -o bench
echo 'engine,n,op,rep,core,seed,psi,plan_us,time_us,cpu_us,base_kib,planned_kib,peak_kib,errors,checked' > "$out/metrics.csv"
for n in "${sizes[@]}"; do
  for ((k=0;k<${#methods[@]};k++)); do
    m=${methods[(k+seed)%${#methods[@]}]}
    ./bench "$n" "$seed" "$m" > current.log
    cat current.log
    sed -n 's/^DATA //p' current.log >> "$out/metrics.csv"
  done
done
sha256sum "$out/metrics.csv" | sed 's|  .*/metrics.csv|  reports33E2/metrics.csv|'
