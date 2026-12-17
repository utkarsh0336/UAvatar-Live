#!/bin/bash
# Generation run on the pod; log in /workspace/run.log, nvidia-smi samples in /workspace/smi.csv
cp /workspace/in/predict_nancy.py /workspace/VideoX-Fun/examples/wan2.1_fun/predict_nancy.py
mkdir -p /workspace/out
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits -l 5 > /workspace/smi.csv &
SMI=$!
cd /workspace/VideoX-Fun
date > /workspace/run.log
python3 examples/wan2.1_fun/predict_nancy.py >> /workspace/run.log 2>&1
echo "EXIT $?" >> /workspace/run.log
date >> /workspace/run.log
kill $SMI
