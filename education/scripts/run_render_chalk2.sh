#!/usr/bin/env bash
# Ditto renders for the chalkboard scene (talking parts), VRAM sampled.
E=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu
export LD_LIBRARY_PATH=$HOME/uavatar-ditto-trt/cudnn8/lib:${LD_LIBRARY_PATH:-}
export DITTO_SRC=$E/build/animate2/start.png DITTO_OUT=~/edu-render/chalk2
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits -lms 500 > $E/results/render_chalk2.smi &
SMI=$!; T0=$(date +%s)
$HOME/uavatar-ditto-trt/venv/bin/python $E/scripts/render_ditto.py $E/build/chalk2/ditto_jobs.json 2>&1 | grep '^{' | tee $E/results/render_chalk2.jsonl
kill $SMI
echo "WALL $(( $(date +%s) - T0 )) s; VRAM peak $(awk -F, 'BEGIN{m=0}{if($1>m)m=$1}END{print m}' $E/results/render_chalk2.smi) MiB"
