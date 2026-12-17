#!/usr/bin/env bash
# Long-clip benchmarks on the idle GPU (16.9 s English sample).
S=/mnt/c/Users/USER/Documents/UAvatar-private/fh-pro-smoke-01
B=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/scripts/run_bench.sh
O=/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/results/bench
bash $B B_online760_long_rt_nowriter --cfg online  --source $S/presenter_square_760.png --audio $S/A02-en-long.wav --out none --realtime
bash $B C_offline760_long_writer     --cfg offline --source $S/presenter_square_760.png --audio $S/A02-en-long.wav --out $O/C_offline760_long.mp4
