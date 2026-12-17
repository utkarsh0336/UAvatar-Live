#!/usr/bin/env bash
# usage: run_chalk.sh IN.mp4 OUT.mp4 TEXT AUDIO.wav AUDIO_START_S
cd /tmp
$HOME/edu-tts/venv/bin/python /mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/scripts/chalk_overlay.py "$@" 2>&1 | grep -v -E "device_discovery|onnxruntime|^load "
