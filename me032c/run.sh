#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports
out=$(realpath reports)
src=$(realpath me032c)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
patch -o me032c.cpp me032.cpp < "$src/cache.patch"
sed 's/global:/global: me032_cache_bytes;/' exports.map > c.map
flags=(-O3 -std=c++17 -fopenmp -Ideps -I. -Wl,-rpath,'$ORIGIN:$ORIGIN/deps/build' -L. -Ldeps/build)
g++ "${flags[@]}" -fPIC -shared me032.cpp -lme031 -Wl,--version-script=exports.map -o base.so
g++ "${flags[@]}" -fPIC -shared me032c.cpp -lme031 -Wl,--version-script=c.map -o libme032.so
g++ "${flags[@]}" extended.cpp -lme032 -lme031 -o extended
g++ "${flags[@]}" "$src/compare.cpp" -ldl -o compare
pin(){ python3 -c 'import os,sys;os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});os.execv(sys.argv[1],sys.argv[1:])' "$1"; }
pin ./extended > "$out/regression.csv" 2>"$out/regression.log"
cat "$out/regression.log"
grep -q 'PASS exact=375 coeff=956705 rejects=15 auto=106 poly=114 cross=114' "$out/regression.log"
pin ./compare > "$out/raw.csv" 2>"$out/checks.log"
cat "$out/checks.log"
python3 "$src/summary.py" "$out/raw.csv" | tee "$out/summary.csv"
g++ "${flags[@]}" -DPRDU_N0921_FORCE_SCALAR -fPIC -shared me032c.cpp -lme031 -Wl,--version-script=c.map -o fallback.so
mv fallback.so libme032.so
pin ./extended > "$out/fallback.csv" 2>"$out/fallback.log"
cat "$out/fallback.log"
grep -q 'PASS exact=375 coeff=956705 rejects=15 auto=0 poly=0 cross=0' "$out/fallback.log"
