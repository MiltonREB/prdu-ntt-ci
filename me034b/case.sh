#!/usr/bin/env bash
set -euo pipefail
grep -m1 'model name' /proc/cpuinfo
if ! grep -im1 '^model name.*intel' /proc/cpuinfo; then echo 'SKIP non-Intel';exit 0;fi
export CASE_SEED=$((227100010+${1: -1}))
sed -e '/external.cpp .* -o external$/d;s/methods=(A B MEM CPU W)/methods=(A B)/;s/sizes=(65536 1048576)/sizes=(1048576 8388608)/;s/seed=226100015/seed=$CASE_SEED/;s/arms+=(Z10 W12 U14 RMEM2 Y1)/:/; /export CPU_LABEL=/a export CPU_LABEL="${CPU_LABEL^^}"' me034b/run.sh >me034b/upper.sh
bash me034b/upper.sh
awk -F, 'NR>1 {errors+=$15; if(($1=="A"&&$20!=3)||($1=="B"&&$20!=2)) bad++} END {print NR-1,errors,bad+0; exit (errors!=0 || bad!=0 || NR!=129)}' reports34B/metrics.csv
