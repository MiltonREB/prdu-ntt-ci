#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports
out=$(realpath reports)
src=$(realpath me032h)
acl=$(realpath acl)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
patch -o me032c.cpp me032.cpp < "$src/../me032c/cache.patch"
patch -o me032e.cpp me032c.cpp < "$src/../me032e/shared.patch"
flags=(-O3 -std=c++17 -fopenmp -Ideps -I. -Wl,-rpath,'$ORIGIN:$ORIGIN/deps/build' -L. -Ldeps/build)
(cd "$acl" && sha256sum -c "$src/../me032f/acl.sha256") > "$out/acl.log"
g="$src/../me032g"
patch -o me032g_core.cpp me032e.cpp < "$g/extent.patch"
sed -i 's/>65536/>1048576/g' me032g_core.cpp
sed 's/n>65536/n>1048576/' "$g/me032g.cpp" > me032g.cpp
cp "$g/me032g.h" .
sed 's/me032g/me032h/g;s/GResult/HResult/g;s/G_AUTO/H_AUTO/g;s/G_CROSS/H_CROSS/g;s/G_POLY/H_POLY/g' me032g.h > me032h.h
sed 's/me032g/me032h/g;s/GResult/HResult/g' me032g.cpp > me032h.cpp
sed 's/me032g/me032h/g' "$g/g.map" > h.map
cp "$src/wide.inc" deps/
patch -o deps/n0921h.inc deps/n0921.inc < "$src/stage.patch"
sed 's/n0921.inc/n0921h.inc/' me032g_core.cpp > me032h_core.cpp
g++ "${flags[@]}" -fPIC -shared me032g_core.cpp me032g.cpp -lme031 -Wl,--version-script="$g/g.map" -o libme032g.so
mode=()
if [[ ${1:-} == avx2 ]]; then mode=(-DME032H_AVX2_ONLY); fi
g++ "${flags[@]}" "${mode[@]}" -fPIC -shared me032h_core.cpp me032h.cpp -lme031 -Wl,--version-script=h.map -o libme032h.so
extra=()
if [[ -n ${HEXL_DIR:-} ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
fi
g++ "${flags[@]}" -mavx2 -I"$acl" "$src/bench.cpp" -lme032g -lme032h "${extra[@]}" -o bench
pin(){ python3 -c 'import os,sys;os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});os.execv(sys.argv[1],[sys.argv[1]])' "$1"; }
pin ./bench > "$out/raw.csv" 2> "$out/checks.log" || { cat "$out/checks.log";exit 1; }
cat "$out/checks.log"
for variant in G H; do
  opts=("${mode[@]}")
  if [[ $variant == G ]]; then opts=(-DME032H_AVX2_ONLY); fi
  g++ "${flags[@]}" "${opts[@]}" "$src/profile.cpp" -o profile
  pin ./profile > "$out/$variant.csv"
done
python3 "$src/summary.py" "$out" | tee "$out/summary.csv"
mkdir -p "$out/ME032H"
cp -r deps libme032h.so me032.h me032h_core.cpp h.map me032h.cpp me032h.h "$out/ME032H/"
(cd "$out/ME032H" && find . -type f |sort|xargs sha256sum > ../h.sha256 && mv ../h.sha256 SHA256SUMS)
