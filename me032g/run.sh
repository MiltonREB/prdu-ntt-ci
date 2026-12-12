#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports
out=$(realpath reports)
src=$(realpath me032g)
acl=$(realpath acl)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
patch -o me032c.cpp me032.cpp < "$src/../me032c/cache.patch"
patch -o me032e.cpp me032c.cpp < "$src/../me032e/shared.patch"
flags=(-O3 -std=c++17 -fopenmp -Ideps -I. -Wl,-rpath,'$ORIGIN:$ORIGIN/deps/build' -L. -Ldeps/build)
(cd "$acl" && sha256sum -c "$src/../me032f/acl.sha256") > "$out/acl.log"
patch -o me032g_core.cpp me032e.cpp < "$src/extent.patch"
g++ "${flags[@]}" -fPIC -shared me032g_core.cpp "$src/me032g.cpp" -lme031 -Wl,--version-script="$src/g.map" -o libme032g.so
extra=()
if [[ ${1:-} == external ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl -lflint -lgmp)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
fi
g++ "${flags[@]}" -mavx2 -I"$src" -I"$acl" "$src/bench.cpp" -lme032g "${extra[@]}" -o bench
python3 "$src/pin.py" > "$out/raw.csv" 2> "$out/checks.log" || { cat "$out/checks.log";exit 1; }
cat "$out/checks.log"
python3 "$src/summary.py" "$out/raw.csv" | tee "$out/summary.csv"
mkdir -p "$out/ME032G"
cp -r deps libme032g.so me032.h me032g_core.cpp "$src/g.map" "$src/me032g.cpp" "$src/me032g.h" "$out/ME032G/"
(cd "$out/ME032G" && find . -type f |sort|xargs sha256sum > ../g.sha256 && mv ../g.sha256 SHA256SUMS)
