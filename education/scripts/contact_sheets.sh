#!/usr/bin/env bash
# 4x2 contact sheet (one frame every duration/8 s) for candidate driver clips.
A=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/motion/approved
O=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/inspect/sheets; mkdir -p $O
for c in "$@"; do
  d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $A/$c.mp4)
  fps=$(python3 -c "print(8/$d)")
  ffmpeg -v error -y -i $A/$c.mp4 -vf "fps=$fps,scale=400:-1,drawtext=text='%{pts\:hms}':x=6:y=6:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=4x2" -frames:v 1 $O/$c.jpg
  echo $c $d
done
