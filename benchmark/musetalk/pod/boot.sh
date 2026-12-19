#!/usr/bin/env bash
# Live Video Call pod boot (runs from the pod's start command; the network volume is mounted at /workspace).
# Starts the GPU speech worker (8792) and the MuseTalk streaming server (8790), both on 127.0.0.1 only.
# The backend reaches them through its SSH tunnel and waits for their READY lines.
A=${UAV_ROOT:-/workspace/uav-mt}; cd $A; mkdir -p logs out
exec >> logs/boot.log 2>&1
# CUDA/cuDNN/cuBLAS from the image's pip "nvidia-*" packages, for CTranslate2 (Whisper) and onnxruntime (Kokoro)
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
. venv/bin/activate
# Version D idle library when shipped; UAV_IDLE=C (or no library) keeps variant C (still hold) as the rollback.
LIBARG=""; [ "${UAV_IDLE:-D}" = D ] && [ -f $A/idle-lib/index.json ] && LIBARG="--idle-lib $A/idle-lib"
# Speaking base: nancy_it2 (57 s, less repetition) when shipped, else nancy_it. Lip delay 3 frames: MuseTalk's mouth
# led the audio by ~120 ms in the 14 Dec measurement (abA vs abD3).
# UAV_BASE: 3 = expressive 37 s InfiniteTalk base (default when shipped), 2 = 57 s calm base, 1 = original 6 s clip
B=${UAV_BASE:-3}; AV=nancy_it
[ "$B" = 3 ] && [ -f $A/avatars/nancy_it3/avatar.json ] && AV=nancy_it3
[ "$B" = 2 ] && [ -f $A/avatars/nancy_it2/avatar.json ] && AV=nancy_it2
# the one real blink of the original clip (frames 124-127) sits at the end of the longer bases (frames 7-148 appended)
case $AV in nancy_it2) BL=1409,1410,1411,1412;; nancy_it3) BL=899,900,901,902;; *) BL=124,125,126,127;; esac
nohup python mt_stream_server.py --avatar $A/avatars/$AV --models $A/src/models --out /tmp/uav-out \
  --idle-cache $A/idle-cache/$AV --idle-still 6 --blink-frames $BL --speech-forward --lip-smooth --lip-delay ${UAV_LIP_DELAY:-3} $LIBARG --port 8790 > logs/stream.log 2>&1 < /dev/null &
if [ "${UAV_BOOT_ONCE:-}" = 1 ]; then   # volume setup: wait for both, then stop them
  for i in $(seq 1 180); do grep -q "READY port" logs/stream.log && grep -q "SPEECH READY" logs/speech.log && break; sleep 2; done
  tail -n 3 logs/stream.log logs/speech.log; pkill -f mt_stream_server.py; pkill -f speech_worker.py
fi
