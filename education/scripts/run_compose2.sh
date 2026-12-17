#!/usr/bin/env bash
# usage: run_compose.sh [ids...]
cd /tmp
$HOME/edu-tts/venv/bin/python /mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/scripts/compose_chalk2.py "$@" 2>&1 | grep -v -E "device_discovery|onnxruntime|^load |Removing initializer"
