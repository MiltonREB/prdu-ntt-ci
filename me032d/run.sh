#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports
out=$(realpath reports)
src=$(realpath me032d)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
patch -o me032c.cpp me032.cpp < "$src/../me032c/cache.patch"
flags=(-O3 -std=c++17 -fopenmp -Ideps -I. -Wl,-rpath,'$ORIGIN:$ORIGIN/deps/build' -L. -Ldeps/build)
build(){
  for tag in b c; do
    source=me032.cpp
    [[ $tag == b ]] || source=me032c.cpp
    sed "s/me032_/${tag}_/g;s/global:/global: ${tag}_cache_bytes;/" exports.map > "$tag.map"
    g++ "${flags[@]}" "$@" -fPIC -shared "$source" -lme031 -Wl,--version-script="$tag.map" \
       -Dme032_auto=${tag}_auto -Dme032_poly=${tag}_poly -Dme032_cross=${tag}_cross \
       -Dme032_release=${tag}_release -Dme032_cache_bytes=${tag}_cache_bytes -o lib"$tag"032.so
  done
  g++ "${flags[@]}" -fPIC -shared "$src/selector.cpp" -lb032 -lc032 -o libme032.so
}
pin(){ python3 -c 'import os,sys;os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});os.execv(sys.argv[1],sys.argv[1:])' "$1"; }
build
g++ "${flags[@]}" extended.cpp -lme032 -lme031 -o extended
g++ "${flags[@]}" "$src/compare.cpp" -lme032 -lb032 -lc032 -o compare
pin ./extended > "$out/regression.csv" 2>"$out/regression.log"
cat "$out/regression.log"
grep -q 'PASS exact=375 coeff=956705 rejects=15 auto=106 poly=114 cross=114' "$out/regression.log"
pin ./compare > "$out/raw.csv" 2>"$out/checks.log"
cat "$out/checks.log"
python3 "$src/summary.py" "$out/raw.csv" | tee "$out/summary.csv"
build -DPRDU_N0921_FORCE_SCALAR
pin ./extended > "$out/fallback.csv" 2>"$out/fallback.log"
cat "$out/fallback.log"
grep -q 'PASS exact=375 coeff=956705 rejects=15 auto=0 poly=0 cross=0' "$out/fallback.log"
