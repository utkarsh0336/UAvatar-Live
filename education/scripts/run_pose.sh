#!/usr/bin/env bash
cd /tmp
P=$HOME/edu-tts/venv/bin/python
S=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/scripts/pose_extract.py
$P $S "$@" 2>&1 | grep -v -E "device_discovery|Downloading|%\|" | tail -4
