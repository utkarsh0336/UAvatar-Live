#!/usr/bin/env bash
# Run one Ditto benchmark with VRAM / utilisation sampled every 200 ms.
# usage: run_bench.sh NAME [bench_ditto.py args...]
set -u
NAME=$1; shift
E=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu
R=$E/results/bench; mkdir -p "$R"
export LD_LIBRARY_PATH=$HOME/uavatar-ditto-trt/cudnn8/lib:${LD_LIBRARY_PATH:-}
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits -lms 200 > "$R/$NAME.smi" &
SMI=$!
sleep 1.2
BASE=$(head -3 "$R/$NAME.smi" | awk -F, '{s+=$1} END {printf "%d", s/NR}')
$HOME/uavatar-ditto-trt/venv/bin/python $E/scripts/bench_ditto.py "$@" --json "$R/$NAME.json" > "$R/$NAME.log" 2>&1
kill $SMI
PEAK=$(awk -F, 'BEGIN{m=0} {if($1>m)m=$1} END{print m}' "$R/$NAME.smi")
UTIL=$(awk -F, '{s+=$2; n++} END{printf "%d", s/n}' "$R/$NAME.smi")
echo "$NAME base_MiB=$BASE peak_MiB=$PEAK added_MiB=$((PEAK-BASE)) mean_util=$UTIL%"
grep RESULT "$R/$NAME.log" || tail -20 "$R/$NAME.log"
