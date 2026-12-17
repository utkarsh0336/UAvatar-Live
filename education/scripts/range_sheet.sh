#!/usr/bin/env bash
# usage: range_sheet.sh CLIP START DUR FPS  -> inspect/sheets/CLIP_range.jpg (3x3 grid)
A=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/motion/approved
O=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/inspect/sheets; mkdir -p $O
ffmpeg -v error -y -ss $2 -t $3 -i $A/$1.mp4 -vf "fps=$4,scale=400:-1,drawtext=text='%{pts\:hms}':x=6:y=6:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=3x3" -frames:v 1 $O/$1_range.jpg && echo ok
