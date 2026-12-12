#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reportsW
out=$(realpath reportsW)
src=$(realpath me032j)
auto=$(realpath me032k)
prev=$(realpath me032i)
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
sed -i 's/>65536/>4194304/g' me032g_core.cpp
sed 's/n>65536/n>4194304/' "$g/me032g.cpp" > me032g.cpp
cp "$g/me032g.h" .
sed 's/me032g/me032h/g;s/GResult/HResult/g;s/G_AUTO/H_AUTO/g;s/G_CROSS/H_CROSS/g;s/G_POLY/H_POLY/g' me032g.h > me032h.h
sed 's/me032g/me032h/g;s/GResult/HResult/g' me032g.cpp > me032h.cpp
sed 's/me032g/me032h/g' "$g/g.map" > h.map
cp "$src/../me032h/wide.inc" deps/
patch -o deps/n0921h.inc deps/n0921.inc < "$src/../me032h/stage.patch"
sed 's/n0921.inc/n0921h.inc/' me032g_core.cpp > me032h_core.cpp
mode=()
cp "$prev/lanes.inc" deps/
patch -o deps/n0921i.inc deps/n0921h.inc < "$prev/lanes.patch"
python3 "$prev/generate.py"
cp "$src/fast.inc" .
python3 "$src/generate.py"
srcM=$(realpath "$auto/../me032m")
cp "$g/g.map" .
python3 "$srcM/cache.py"
for tag in g k p; do
  g++ "${flags[@]}" -fPIC -shared "me032${tag}_core.cpp" "me032${tag}.cpp" -lme031 -Wl,--version-script="$tag.map" -o "libme032$tag.so"
done
if [[ ${1:-} == avx2 ]]; then mode=(-DFORCE_G); fi
g++ "${flags[@]}" "${mode[@]}" -fPIC -shared "$prev/selector.cpp" -lme032g -lme032p -o libme032i.so
g++ "${flags[@]}" -fPIC -shared "$src/selector.cpp" -lme032k -lme032i -o libme032j.so
cp "$auto/me032k_auto.h" .
g++ "${flags[@]}" -fPIC -shared "$auto/adaptive.cpp" -lme032j -lme032i -o libme032k_auto.so
srcL=$(realpath "$auto/../me032l")
cp "$srcL/me032l.h" .
key=$(sha256sum libme032{g,p,k,i,j}.so "$srcL/online.cpp" me032l.h | cut -d' ' -f1 | sha256sum | cut -d' ' -f1)
g++ "${flags[@]}" -DBUILD_KEY=\"$key\" -fPIC -shared "$srcL/online.cpp" -lme032j -lme032i -o libme032l.so
cp "$srcM/me032m.h" .
g++ "${flags[@]}" -fPIC -shared "$srcM/workers.cpp" -lme032l -lme032g -lme032p -lme032k -o libme032m.so
srcN=$(realpath "$srcM/../me032n")
cp "$srcN/me032n.h" .
python3 "$srcN/generate.py"
g++ "${flags[@]}" -fPIC -shared "$srcN/internal.cpp" -lme032m -lme032i -lme031 -Wl,--version-script="$srcN/n.map" -o libme032n.so
srcO=$(realpath "$srcN/../me032o")
cp "$srcO/me032o.h" .
python3 "$srcO/generate.py" "$srcN/internal.cpp"
srcP=$(realpath "$srcN/../me032p")
cp "$srcP/me032p_policy.h" "$srcO/shared.cpp" "$srcO/o.map" .
python3 "$srcP/generate.py"
g++ "${flags[@]}" -fPIC -shared shared.cpp -lme032n -lme032i -lme031 -Wl,--version-script=o.map -o libme032o.so
g++ "${flags[@]}" -fPIC -shared "$srcP/policy.cpp" -lme032o -lme032n -o libme032p_policy.so
srcT=$(realpath "$srcP/../me032t")
cp "$srcT/me032t.h" .
python3 "$srcT/generate.py"
for tag in t8 t16; do
  g++ "${flags[@]}" -fPIC -shared "${tag}_core.cpp" "$tag.cpp" -lme031 -Wl,--version-script="$tag.map" -o "libme032$tag.so"
done
g++ "${flags[@]}" -fPIC -shared "$srcT/dispatch.cpp" -lme032t8 -lme032t16 -lme032p_policy -o libme032t.so
srcU=$(realpath "$srcP/../me032u")
cp "$srcU/me032u.h" .
python3 "$srcU/generate.py"
g++ "${flags[@]}" -fPIC -shared u.cpp "$srcP/policy.cpp" "$srcU/dispatch.cpp" -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcU/u.map" -o libme032u.so
srcV=$(realpath "$srcP/../me032v")
cp "$srcV/me032v.h" .
python3 "$srcV/generate.py"
g++ "${flags[@]}" -fPIC -shared v.cpp "$srcP/policy.cpp" "$srcV/dispatch.cpp" -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcV/v.map" -o libme032v.so
srcW=$(realpath "$srcP/../me032w")
cp "$srcW/me032w.h" .
python3 "$srcW/generate.py"
g++ "${flags[@]}" -fPIC -shared w.cpp -lme032v -lme032u -lme032t -lme032n -lme032i -lme031 -Wl,--version-script="$srcW/w.map" -o libme032w.so
g++ "${flags[@]}" -mavx2 -I"$acl" -shared -fPIC "$srcP/rivals.cpp" -o rivals.so
if [[ -f /usr/include/fftw3.h || ${1:-local} != local ]]; then
  g++ -O3 -std=c++17 -fPIC -shared "$srcW/fft.cpp" -lfftw3_threads -lfftw3 -o threaded.so
fi
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 "$srcW/measure.py" "$out" "${1:-local}"
mkdir -p "$out/ME032W"
cp libme032*.so me032*.h "$srcW/README.md" "$out/ME032W/"
cp -r deps "$out/ME032W/"
(cd "$out" && find ME032W -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS && sha256sum -c SHA256SUMS >/dev/null)
