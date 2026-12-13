#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "735b19ab3cf1818f6aae4e0e6a93b5355999ef9d51bc8eec40cef747e4aaabd1  me032b/me032b.zip" | sha256sum -c -
export A_CAP=4 A_BYTES=117440512
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p reports34E
out=$(realpath reports34E)
src=$(realpath me033j)
acl=$(realpath acl)
unzip -q me032b/me032b.zip -d "$work"
cd "$work/ME032B"
sha256sum -c SHA256SUMS > "$out/manifest.txt"
cp "$src/../me032h/wide.inc" "$src/../me032i/lanes.inc" deps/
patch -o deps/n0921h.inc deps/n0921.inc < "$src/../me032h/stage.patch"
patch -o deps/n0921i.inc deps/n0921h.inc < "$src/../me032i/lanes.patch"
sed '1i static bool force_avx2=false;' deps/n0921i.inc | sed 's/__builtin_cpu_supports("avx512f")/(!force_avx2 \&\& __builtin_cpu_supports("avx512f"))/g' > deps/n0921e.inc
sed -i 's/explicit Plan(size_t size,int threads)/explicit Plan(size_t size,int threads,bool inverse=false)/;s@wlen=power(G,(P-1)/n)@wlen=power(inverse?power(G,P-2):G,(P-1)/n)@' deps/n0921e.inc
extra=()
methods=(B CPU Z10 W12 U14 RMEM2)
sizes=(65536 1048576)
seed=230100015
if [[ ${1:-local} != local ]]; then
  extra=(-DEXTERNAL -I"$HEXL_DIR/include" -L"$HEXL_DIR/lib" -lhexl)
  export LD_LIBRARY_PATH="$HEXL_DIR/lib:${LD_LIBRARY_PATH:-}"
  export EXT=1
  sizes=(65536 1048576 8388608)
  seed=$((230100010+${1: -1}))
fi
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* out/int32_t* out/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/rivals.cpp" > rivals.cpp
ext=()
if [[ ${1:-local} != local ]]; then
 sed 's/const int64_t\*/const int32_t*/g;s/int64_t\* c/int32_t* c/g' "$src/../me032p/flint.c" > flint.c
 gcc -O3 -c flint.c
 ext=(-lfftw3_threads -lfftw3 flint.o -lflint -lgmp)
fi
sed '/^ if(ref){/a\ ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),2*n).write((char*)v.data(),2*n);' "$src/../me033i/bench.cpp" > bench.cpp
cp "$src/../me033k/kernel.hpp" .
cp "$src/../me033t/selector.hpp" base.hpp
cp "$src/../me033u/selector.hpp" u.hpp
cp "$src/../me033v/selector.hpp" .
cp "$src/../me033x/x.hpp" .
sed -i '/#include "policy.hpp"/a #include "kernel.hpp"
s/m=="F1"?1:4/m=="F1"||m=="K1"?1:4/
s/m=="I"/(m=="I"||m=="KI")/g
s/profile=m=="K"?"original":"ip-"/profile=m=="K"?"original":(m=="KI"?"kp-":"ip-")+string("")/
s/ fillin(a,b,op);plan->dif(a,t);/ if(m=="K1"||m=="K4"||m=="KI"){linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,t);}else{ fillin(a,b,op);plan->dif(a,t);/
 /if(online \&\& rep<4)costs/i }
' bench.cpp
cp "$src/external.cpp" "$src/scipy_row.py" .
python3 "$src/../me034a/adapt.py"
g++ -std=c++17 -O3 "$src/../me034a/route.cpp" -o route
g++ -std=c++17 -O3 "$src/../me034b/route.cpp" -o routeB
g++ -std=c++17 -O2 "$src/../me034b/test.cpp" -o regression
./regression

g++ -std=c++17 -O3 -fopenmp -mavx2 -I. -I"$acl" external.cpp "${extra[@]}" "${ext[@]}" -o external
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps -I"$src/../me033i" bench.cpp "${extra[@]}" -o bench
z="$src/../me033z"
cp "$z/recover.hpp" deps/
g++ -std=c++17 -O3 -mavx2 -Ideps "$z/check.cpp" -o check
./check | tee "$out/recover.txt"
python3 "$z/adapt.py"
sed -i 's/layout=="W12"||layout=="X1"/layout=="W12"||layout=="Y"||layout=="X1"||layout=="X2"/' bench.cpp
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps -I"$src/../me033i" bench.cpp -o ten
echo 'engine,n,op,rep,threads,seed,psi,workspace_us,plan_us,time_us,cpu_us,base_kib,planned_kib,peak_kib,errors,checked,session,hit,policy_us,storage,cal_us,cal_cpu,score1,score2,score4,read_us,write_us,simd' > "$out/metrics.csv"
export CPU_LABEL="$(grep -m1 "model name" /proc/cpuinfo)"
export TOPOLOGY=$(python3 "$src/../me033t/topology.py")
test -n "$TOPOLOGY"
echo "QTOPO $TOPOLOGY" | tee "$out/topology.txt"
g++ -std=c++17 -O3 "$src/../me034e/native.cpp" -o native
start=$EPOCHREALTIME
coproc SELECTOR { exec ./native "$CPU_LABEL" "$out/metrics.csv"; }
pid=$SELECTOR_PID
read -r ready <&"${SELECTOR[0]}"
test "$ready" = READY
echo "ESTART $start $EPOCHREALTIME"
native_request(){
  local begin=$EPOCHREALTIME
  echo "$1 $n $LENGTH $op" >&"${SELECTOR[1]}"
  read -r E <&"${SELECTOR[0]}"
  test "$E" != INVALID
  echo "ETIME $1 $key $begin $EPOCHREALTIME $E"
}
for session in 1 2; do
for n in "${sizes[@]}"; do
  case "$n" in
   8192) LENGTH=4096;;
   16384) LENGTH=7777;;
   32768) LENGTH=15361;;
   65536) LENGTH=30203;;
   262144) LENGTH=110003;;
   131072) LENGTH=60001;;
   524288) LENGTH=190001;;
   1048576) LENGTH=492019;;
   8388608) LENGTH=4147031;;
   2097152) LENGTH=981007;;
   4194304) LENGTH=2030081;;
  esac
  export LENGTH PADDED="$n" TILE=4096
  for op in 1 2; do
  export REPS=8
  ./bench "$n" "$seed" REF "$op" "$session"
  arms=("${methods[@]}")
  lite(){ python3 "$src/../me034d/lite.py" "$1" "$out/metrics.csv" "$n" "$op"; }
  key="$n-$op"
  if [[ "$session" == 1 ]];then
    native_request pair
    pair=$(lite pair)
    test "$E" = "$pair"
    read -r P Q <<< "$pair"
    if (( (seed+op)%2 ));then arms+=(P Q);else arms+=(Q P);fi
  else
    start=$EPOCHREALTIME
    D=$(lite reuse)
    echo "DTIME reuse $key $start $EPOCHREALTIME $D"
    test "$D" = "$(cat "$key.fit")"
    native_request reuse
    choices=$(python3 "$src/../me034c/choose.py" "$out/metrics.csv" "$n" "$op")
    read -r C FAST STABLE ECO RAM <<< "$choices"
    echo "$n $op $choices" >> "$out/choices.txt"
    arms+=(C FAST STABLE ECO RAM D E)
    if [[ ${EXT:-0} == 1 ]];then arms+=(HEXL ACL FLINT FFT1 FFT4 SCI1 SCI4);fi
  fi
  for ((k=0;k<${#arms[@]};k++)); do
    m=${arms[(k+seed+session+op)%${#arms[@]}]}
    label="$m"
    if [[ "$n" == 8388608 && "$m" == HEXL ]]; then continue; fi
    REPS=8
    case "$m" in P|Q) REPS=4;m=${!m};; E|D|C|FAST|STABLE|ECO|RAM) m=${!m};; esac
    unset F_AVX2
    export LAYOUT="$m" MODE="$m" FORM=0
    cmd=(./bench)
    case "$m" in
      A|B|MEM|CPU)
        budget=${A_BYTES:-117440512}
        router=./routeB; goal=$m
        if [[ $m == A ]];then router=./route; fi
        if [[ $m == B ]];then goal=A; fi
        pick=$("$router" "$n" "${A_CAP:-4}" "$budget" "$goal" "$CPU_LABEL")
        read -r FORM workers <<< "$pick"
        if [[ "$FORM" == 10 ]];then export F_AVX2=1;cmd=(./ten);fi
        case "$workers" in
          4) LAYOUT=Y;;
          2) if [[ "$FORM" == 14 ]]; then LAYOUT=RMEM2;else LAYOUT=X2;fi;;
          1) if [[ "$FORM" == 14 ]]; then LAYOUT=U1;else LAYOUT=X1;fi;;
        esac
        m=B2;;
      Z10) export F_AVX2=1 LAYOUT=W12; cmd=(./ten);m=B2;;
      W12|U14|RMEM2|Y1|W) m=B2;;
      ACL|FLINT|FFT*) cmd=(./external);;
      SCI*) cmd=(python3 scipy_row.py);;
      HEXL) ;;
      *) exit 41;;
    esac
    "${cmd[@]}" "$n" "$seed" "$m" "$op" "$session" > current.log
    test "$(grep -c '^DATA ' current.log)" = "$REPS"
    sed -n "s/^DATA $m,/$label,/p" current.log >> "$out/metrics.csv"
  done
  if [[ "$session" == 1 ]];then
    start=$EPOCHREALTIME
    D=$(lite fit)
    echo "DTIME fit $key $start $EPOCHREALTIME $D"
    native_request fit
    echo "$D" > "$key.fit"
  fi
  done
done
done
echo exit >&"${SELECTOR[1]}"
wait "$pid"
gzip -nc "$out/metrics.csv" | base64 -w 160 | sed 's/^/MCSV /'
sha256sum "$out/metrics.csv" |sed 's|  .*/metrics.csv|  reports34E/metrics.csv|'
