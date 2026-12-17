#!/usr/bin/env bash
# Full offline build: scene -> TTS -> jobs -> Ditto renders (VRAM sampled).
set -e
E=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu
PY=$HOME/edu-tts/venv/bin/python
mkdir -p $E/results
cd /tmp
$PY $E/scripts/make_scene.py 2>&1 | grep -v device_discovery | tail -1
$PY $E/scripts/tts_lesson.py $E/build/extra_lines.json 2>&1 | grep -v device_discovery | tail -2
$PY $E/scripts/make_silence.py
$PY $E/scripts/make_jobs.py
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits -lms 500 > $E/results/render_all.smi &
SMI=$!
T0=$(date +%s)
bash $E/scripts/run_render.sh $E/build/jobs_all.json | grep '^{' | tee $E/results/render_all.jsonl
kill $SMI
echo "WALL $(( $(date +%s) - T0 )) s; VRAM peak $(awk -F, 'BEGIN{m=0}{if($1>m)m=$1}END{print m}' $E/results/render_all.smi) MiB"
