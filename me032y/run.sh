#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp ./build.XXXXXX)
trap 'rm -f "$tmp"' EXIT
sed -e 's/reportsW/reportsY/g;s/ME032W/ME032Y/g' -e '/^python3 ".*measure.py"/,$d' ../me032w/run.sh > "$tmp"
cat >> "$tmp" <<'BUILD'
srcX=$(realpath "$srcW/../me032x")
g++ "${flags[@]}" -fPIC -shared "$srcX/selector.cpp" -lme032w -lme032v -o libme032x.so
srcY=$(realpath "$srcW/../me032y")
cp "$srcY/me032y.h" .
python3 "$srcY/generate.py"
g++ "${flags[@]}" -fPIC -shared y.cpp -lme032v -lme032u -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcY/y.map" -o libme032y.so
python3 "$srcY/measure.py" "$out" "${1:-local}"
BUILD
sed -n '/^mkdir -p ".*ME032W"/,$p' ../me032w/run.sh | sed 's/ME032W/ME032Y/g;s/srcW/srcY/g' >> "$tmp"
bash "$tmp" "$@"
