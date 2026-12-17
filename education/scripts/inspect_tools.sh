#!/usr/bin/env bash
# What matting / TTS tooling exists already, and what is the .hd idle format?
P=/mnt/c/Users/USER/Documents/UAvatar-private
for v in ~/lp/venv ~/uav-fh/venv ~/opentalking-workspace/opentalking/.venv ~/uavatar-ditto-trt/venv ~/uav-mt/venv; do
  echo "== $v"; "$v/bin/python" -m pip list 2>/dev/null | grep -i -E "rembg|mediapipe|onnxruntime|kokoro|misaki|transformers|timm|opencv|soundfile|scipy|librosa|torch |tensorrt|kornia|insightface|espeak|phonemizer" | tr -s ' ' | paste -sd' '
done
echo "== espeak"; which espeak-ng espeak
echo "== kokoro weights"; find ~ -maxdepth 6 \( -iname "*kokoro*" -o -iname "af_heart*" \) 2>/dev/null | grep -v "/proc/" | head -20
echo "== hf cache"; ls ~/.cache/huggingface/hub 2>/dev/null | head -40
echo "== hd header"; head -c 64 $P/flashhead/idle-lib/idle_000.hd | xxd | head -4
echo "== hd840"; python3 -c "import struct;f=open('$P/flashhead/in/nancy_hd840.png','rb').read(32);print(struct.unpack('>II',f[16:24]))"
echo "== nancy512"; python3 -c "import struct;f=open('$P/flashhead/in/nancy512.png','rb').read(32);print(struct.unpack('>II',f[16:24]))"
echo "== ditto run logs"; tail -5 ~/uavatar-ditto-trt/out/trt_online.log
echo "== free mem"; free -m | head -2; nproc
