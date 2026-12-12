#!/bin/bash
# InfiniteTalk setup on a GPU pod, using the pins verified in the Avtar project
# (Avtar scripts/cloud/pod/setup_infinitetalk.sh, configs/weights_manifest.json; read, not modified).
# Image: runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204. Not run from UAvatar-Live yet.
set -euo pipefail
W=${W:-/workspace/it}; mkdir -p $W && cd $W
log(){ echo "== $(date -u +%T) $*"; }
log start
git clone -q https://github.com/MeiGen-AI/InfiniteTalk.git code
git -C code checkout -q 50aa0a94184315407a991ae804d9b58d6d311ba8
python -m venv --system-site-packages venv
. venv/bin/activate
pip install -q -r code/requirements.txt 'transformers>=4.49.0,<=4.51.3' 'xfuser>=0.4.1' optimum-quanto==0.2.6 \
  pyloudnorm librosa soundfile huggingface_hub
pip install -q --no-deps xformers==0.0.32.post2
log weights
python - <<'PY'
from huggingface_hub import snapshot_download, hf_hub_download
c = "/workspace/it/ckpt"
snapshot_download("Wan-AI/Wan2.1-I2V-14B-480P", revision="6b73f84e66371cdfe870c72acd6826e1d61cf279", local_dir=f"{c}/Wan2.1-I2V-14B-480P", max_workers=16)
snapshot_download("TencentGameMate/chinese-wav2vec2-base", revision="3991242c806928916fff4a8c0e4f76acf661b743", local_dir=f"{c}/chinese-wav2vec2-base")
hf_hub_download("TencentGameMate/chinese-wav2vec2-base", "model.safetensors", revision="5f7a6cfdfc5440ec78748f79a9dd66f077c2b463", local_dir=f"{c}/chinese-wav2vec2-base")
hf_hub_download("MeiGen-AI/InfiniteTalk", "single/infinitetalk.safetensors", revision="d59847ebdacf19245bfca3fb23311c0cada8378a", local_dir=f"{c}/InfiniteTalk")
hf_hub_download("lightx2v/Wan2.1-I2V-14B-480P-StepDistill-CfgDistill-Lightx2v", "loras/Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors", revision="9bedb7ceaf40d43b47d892382612ff157ca15c52", local_dir=f"{c}/lightx2v")
PY
sha256sum ckpt/InfiniteTalk/single/infinitetalk.safetensors | grep -q ^ff1d43f9df885f9c80f25df292050fe753440d890033270a90e1f99f75dd3721 || { log "IT weights hash mismatch"; exit 2; }
log SETUP_DONE
