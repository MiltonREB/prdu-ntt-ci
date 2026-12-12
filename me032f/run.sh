#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports
out=$(realpath reports)
src=$(realpath me032f)
acl=$(realpath acl)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
patch -o me032c.cpp me032.cpp < "$src/../me032c/cache.patch"
patch -o me032e.cpp me032c.cpp < "$src/../me032e/shared.patch"
flags=(-O3 -std=c++17 -fopenmp -Ideps -I. -Wl,-rpath,'$ORIGIN:$ORIGIN/deps/build' -L. -Ldeps/build)
(cd "$acl" && sha256sum -c "$src/acl.sha256") > "$out/acl.log"
sed 's/global:/global: me032_cache_bytes;/' exports.map > e.map
g++ "${flags[@]}" -fPIC -shared me032e.cpp -lme031 -Wl,--version-script=e.map -o libme032.so
g++ "${flags[@]}" -fPIC -shared "$src/me032f.cpp" -lme032 -o libme032f.so
g++ "${flags[@]}" -mavx2 -I"$src" -I"$acl" "$src/bench.cpp" -lme032f -lme032 -o bench
export OMP_DYNAMIC=FALSE OMP_NUM_THREADS=2
python3 "$src/pin.py" > "$out/raw.csv" 2> "$out/checks.log" || { cat "$out/checks.log";exit 1; }
cat "$out/checks.log"
python3 "$src/summary.py" "$out/raw.csv" | tee "$out/summary.csv"
mkdir -p "$out/ME032F"
cp -r deps libme032.so libme032f.so me032.h me032e.cpp e.map "$src/me032f.cpp" "$src/me032f.h" "$out/ME032F/"
(cd "$out/ME032F" && find . -type f |sort|xargs sha256sum > ../f.sha256 && mv ../f.sha256 SHA256SUMS)
