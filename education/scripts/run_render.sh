#!/usr/bin/env bash
# usage: run_render.sh JOBS.json [ids...]
export LD_LIBRARY_PATH=$HOME/uavatar-ditto-trt/cudnn8/lib:${LD_LIBRARY_PATH:-}
$HOME/uavatar-ditto-trt/venv/bin/python /mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/scripts/render_ditto.py "$@" 2>&1 | grep -v -E "writer:|^[a-z_]+ <class|====|^\s*$"
