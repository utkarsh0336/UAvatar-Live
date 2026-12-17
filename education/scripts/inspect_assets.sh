#!/usr/bin/env bash
# Probe Nancy's clips and grab sample frames for visual inspection.
P=/mnt/c/Users/USER/Documents/UAvatar-private
S=$P/edu-gpu/inspect
mkdir -p "$S"
for f in $P/flashhead/idle-lib/idle_000.mp4 $P/flashhead/idle-lib/listening_000.mp4 \
         $P/emo-lib-01/explain/native.mp4 $P/edu-gpu/ditto_nancy_online760.mp4 \
         $P/nancy-assets-20261214/assets/03-Idle-Preview-15s.mp4; do
  echo "== $f"; ffprobe -v error -show_entries stream=codec_type,width,height,r_frame_rate,duration -of csv=p=0 "$f"
done
ffmpeg -v error -y -ss 3 -i $P/flashhead/idle-lib/idle_000.mp4 -frames:v 1 $S/idle000.jpg
ffmpeg -v error -y -ss 1 -i $P/emo-lib-01/explain/native.mp4 -frames:v 1 $S/explain.jpg
ffmpeg -v error -y -ss 2 -i $P/edu-gpu/ditto_nancy_online760.mp4 -frames:v 1 $S/ditto760.jpg
ffmpeg -v error -y -ss 5 -i $P/nancy-assets-20261214/assets/03-Idle-Preview-15s.mp4 -frames:v 1 $S/idlepreview.jpg
echo "== emo explain"; ls -la $P/emo-lib-01/explain
echo "== idle-life-01"; ls $P/idle-life-01 | head -20
echo "== idle-life-02-desk"; ls $P/idle-life-02-desk/library | head -20; ls $P/idle-life-02-desk/review | head
echo "== flashhead/in"; ls -la $P/flashhead/in | head -20
ls -la $S
