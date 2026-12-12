#!/usr/bin/env bash
# Start the warm InfiniteTalk worker (it_server.py) on 1 GPU in the background. Mirrors Avtar it_server_start.sh.
# Ready when /root/uav-it/srv/READY exists; log: /root/uav-it/logs/it_server.log
set -euo pipefail
export A=/root/uav-it SRV=/root/uav-it/srv
mkdir -p $SRV $A/logs; rm -f $SRV/READY $SRV/*.job $SRV/*.running
. $A/venv-it/bin/activate
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True HF_HOME=$A/cache/hf PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 \
       AVTAR_LA_SRV=$SRV NCCL_DEBUG=WARN PYTHONPATH=$A:$A/src/InfiniteTalk CUDA_VISIBLE_DEVICES=0
CMD=$(python $A/worker_cmd.py --root $A --python "$A/venv-it/bin/python" --write-input)
echo "$CMD" > $A/logs/worker_cmd.txt
cd $A/src/InfiniteTalk && nohup bash -c "$CMD" > $A/logs/it_server.log 2>&1 < /dev/null &
echo "it_server started pid $! gpus 1"
