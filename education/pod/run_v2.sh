#!/bin/bash
# usage: JOBS=row0,row1 bash run_batch.sh
cp /workspace/in/predict_v2.py /workspace/VideoX-Fun/examples/wan2.1_fun/predict_v2.py
mkdir -p /workspace/out
cd /workspace/VideoX-Fun
date > /workspace/run.log
ln -sf /workspace/run.log /workspace/out/run.log
JOBS="$JOBS" python3 examples/wan2.1_fun/predict_v2.py >> /workspace/run.log 2>&1
echo "EXIT $?" >> /workspace/run.log
date >> /workspace/run.log
