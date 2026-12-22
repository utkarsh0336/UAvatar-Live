#!/usr/bin/env bash
# Live Video Call pod boot, FlashHead Lite renderer: GPU speech worker (8792) + FlashHead stream server (8790),
# both on 127.0.0.1 only; the backend reaches them through its SSH tunnel.
A=${UAV_ROOT:-/root/uav-mt}; cd "$A" || exit; mkdir -p logs
VARIANT=${UAV_FLASHHEAD_VARIANT:-lite}
case "$VARIANT" in lite|pro) ;; *) echo "Invalid FlashHead variant" >&2; exit 2 ;; esac
exec >> logs/boot.log 2>&1
NV=$(python - <<'PY'
import glob, os, site
d = []
for sp in site.getsitepackages():
    d += sorted(glob.glob(os.path.join(sp, "nvidia", "*", "lib")))
print(":".join(d))
PY
)
export LD_LIBRARY_PATH="$NV${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
echo "== boot $(date -u +%FT%TZ) $(nvidia-smi --query-gpu=name --format=csv,noheader)"
nohup venv-speech/bin/python speech_worker.py --backend-src $A/backend --models $A/speech-models --port 8792 \
  > logs/speech.log 2>&1 < /dev/null &
if [ "${UAV_RENDERER:-flashhead}" = flashtalk ]; then
  # SoulX-FlashTalk-14B over UAV_GPUS GPUs (sequence parallel; rank 0 serves 8790). 416x720 Nancy crop.
  # Run A measured lip lag 0 frames, so no av-shift by default.
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True nohup venv-ft/bin/torchrun --nproc_per_node=${UAV_GPUS:-8} \
    fh_stream_server.py --engine flashtalk --code $A/ft --ckpt $A/ft-models/SoulX-FlashTalk-14B \
    --wav2vec $A/ft-models/chinese-wav2vec2-base --image $A/nancy_416x720.png --av-shift ${UAV_AV_SHIFT:-0} \
    --port 8790 > logs/stream.log 2>&1 < /dev/null &
else
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True nohup venv-fh/bin/python fh_stream_server.py --code $A/fh \
  --ckpt $A/fh-models/SoulX-FlashHead-1_3B --wav2vec $A/fh-models/wav2vec2-base-960h --image $A/nancy512.png \
  --model-type "$VARIANT" --av-shift ${UAV_AV_SHIFT:-2} --idle-lib $A/idle-lib --hd-ref $A/nancy_hd840.png --hd-size ${UAV_HD_SIZE:-1024} --port 8790 > logs/stream.log 2>&1 < /dev/null &
fi
