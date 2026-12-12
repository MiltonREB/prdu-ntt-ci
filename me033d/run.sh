#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp ./build.XXXXXX)
trap 'rm -f "$tmp"' EXIT
sed -e 's/reportsW/reports33D/g;s/ME032W/ME033D/g' -e '/^python3 ".*measure.py"/,$d' ../me032w/run.sh > "$tmp"
cat >> "$tmp" <<'BUILD'
srcX=$(realpath "$srcW/../me032x")
g++ "${flags[@]}" -fPIC -shared "$srcX/selector.cpp" -lme032w -lme032v -o libme032x.so
srcY=$(realpath "$srcW/../me032y")
cp "$srcY/me032y.h" .
python3 "$srcY/generate.py"
g++ "${flags[@]}" -fPIC -shared y.cpp -lme032v -lme032u -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcY/y.map" -o libme032y.so
srcZ=$(realpath "$srcW/../me032z")
cp "$srcZ/me032z.h" .
python3 "$srcZ/generate.py"
g++ "${flags[@]}" -fPIC -shared z.cpp -lme032v -lme032u -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcZ/z.map" -o libme032z.so
srcA=$(realpath "$srcW/../me033a")
cp "$srcA/me033a.h" .
python3 "$srcA/generate.py"
g++ "${flags[@]}" -fPIC -shared a.cpp -lme032v -lme032u -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcA/a.map" -o libme033a.so
srcB=$(realpath "$srcW/../me033b")
cp "$srcB/me033b.h" .
g++ "${flags[@]}" -fPIC -shared "$srcB/workers.cpp" -lme033a -o libme033b.so
srcC=$(realpath "$srcW/../me033c")
cp "$srcC/me033c.h" .
g++ "${flags[@]}" -fPIC -shared "$srcC/profiles.cpp" -lme033a -Wl,--version-script="$srcC/c.map" -o libme033c.so
srcD=$(realpath "$srcW/../me033d")
extra=()
if [[ -n ${HEXL_DIR:-} ]]; then
  gcc -O3 -fPIC -c "$srcP/flint.c" -o flint.o
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl -lfftw3 flint.o -lflint -lgmp)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
fi
g++ "${flags[@]}" -mavx2 -I"$acl" -shared -fPIC "$srcP/rivals.cpp" "${extra[@]}" -o rivals.so
python3 "$srcD/measure.py" "$out" "${1:-local}"
BUILD
sed -n '/^mkdir -p ".*ME032W"/,$p' ../me032w/run.sh | sed 's/ME032W/ME033D/g;s/srcW/srcD/g;s/^cp libme032/cp libme033c.so me033c.h libme033b.so me033b.h libme033a.so me033a.h libme032/' >> "$tmp"
bash "$tmp" "$@"
test -s ../reports33D/ME033D/libme033b.so
test -s ../reports33D/ME033D/me033b.h
test -s ../reports33D/ME033D/libme033a.so
test -s ../reports33D/ME033D/me033a.h
(cd ../reports33D && sha256sum -c SHA256SUMS >/dev/null)
test -s ../reports33D/ME033D/libme033c.so
test -s ../reports33D/ME033D/me033c.h
