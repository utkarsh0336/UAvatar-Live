#!/bin/bash
# usage: JOBS=row0,row1 bash run_batch.sh
cp /workspace/in/predict_B.py /workspace/VideoX-Fun/examples/wan2.1_fun/predict_B.py
mkdir -p /workspace/out
cd /workspace/VideoX-Fun
date > /workspace/runB.log
ln -sf /workspace/runB.log /workspace/out/runB.log
JOBS="$JOBS" python3 examples/wan2.1_fun/predict_B.py >> /workspace/runB.log 2>&1
echo "EXIT $?" >> /workspace/runB.log
date >> /workspace/runB.log
