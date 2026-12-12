#!/usr/bin/env bash
# Starts the streaming server for the InfiniteTalk-base avatar (8790) and the still-portrait control (8791).
A=/root/uav-mt; cd $A; . venv/bin/activate
nohup python mt_stream_server.py --avatar $A/avatars/nancy_it --models $A/src/models --out $A/out/it --port 8790 > logs/server_it.log 2>&1 < /dev/null &
nohup python mt_stream_server.py --avatar $A/avatars/nancy_still --models $A/src/models --out $A/out/still --port 8791 > logs/server_still.log 2>&1 < /dev/null &
echo started
