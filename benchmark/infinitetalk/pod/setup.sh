#!/usr/bin/env bash
# UAvatar-Live InfiniteTalk pod setup. Mirrors Avtar scripts/cloud/pod/setup_infinitetalk.sh (+ common.sh,
# demo_bootstrap.sh) on image runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204, 1 GPU.
# Differences from Avtar: root /root/uav-it only. (kokoro/misaki stay: upstream generate_infinitetalk.py imports kokoro.)
# Usage on the pod: bash /root/uav-it/setup.sh > /root/uav-it/logs/setup.log 2>&1   (ends with SETUP_IT_DONE)
set -euo pipefail
export A=/root/uav-it
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export HF_HOME=$A/cache/hf PIP_CACHE_DIR=$A/cache/pip HF_HUB_ENABLE_HF_TRANSFER=1 PYTHONUNBUFFERED=1
mkdir -p $A/logs $A/ckpt $A/cache $A/src
t0=$(date +%s); stamp(){ echo "== $(( $(date +%s) - t0 ))s $*"; }
constraints() { python -m pip freeze 2>/dev/null | grep -iE '^(torch|torchvision|torchaudio|triton)==' > $A/logs/torch_constraints.txt; }
stamp start; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
pip install -q "huggingface_hub[hf_transfer]>=0.30,<1" hf_transfer
# weights in the background while the env installs (they are independent)
( python $A/fetch_weights.py infinitetalk > $A/logs/fetch_infinitetalk.log 2>&1; echo "exit $?" >> $A/logs/fetch_infinitetalk.log ) &
WPID=$!
REV=50aa0a94184315407a991ae804d9b58d6d311ba8
R=$A/src/InfiniteTalk
[ -d $R/.git ] || git clone -q https://github.com/MeiGen-AI/InfiniteTalk.git $R
git -C $R fetch -q --depth 1 origin $REV 2>/dev/null || true; git -C $R checkout -q $REV; git -C $R rev-parse HEAD
[ "$(git -C $R rev-parse HEAD)" = $REV ] || { echo "CODE_PIN_MISMATCH"; exit 4; }
[ -d $A/venv-it ] || python -m venv --system-site-packages $A/venv-it
. $A/venv-it/bin/activate; constraints; cat $A/logs/torch_constraints.txt
pip install -q -c $A/logs/torch_constraints.txt "diffusers>=0.31.0" "transformers>=4.49.0,<=4.51.3" "tokenizers>=0.20.3" \
  "accelerate>=1.1.1" tqdm imageio imageio-ffmpeg easydict ftfy dashscope scikit-image loguru "numpy>=1.23.5,<2" \
  "xfuser>=0.4.1" "optimum-quanto==0.2.6" scenedetect "moviepy==1.0.3" decord pyloudnorm librosa soundfile einops \
  "kokoro==0.9.4" "misaki[en]==0.9.4" opencv-python-headless sentencepiece protobuf safetensors "huggingface_hub[hf_transfer]<1" hf_transfer
pip install -q --no-deps "xformers==0.0.32.post2" || echo "XFORMERS_INSTALL_FAILED"
python - <<'PY' | tee $A/logs/it_xformers_check.txt
import torch
try:
    import xformers, xformers.ops as xo
    q = torch.randn(1, 64, 8, 64, device="cuda", dtype=torch.bfloat16)
    o = xo.memory_efficient_attention(q, q, q, op=xo.MemoryEfficientAttentionCutlassOp)  # flash-hopper fails on sm_120
    torch.cuda.synchronize(); print("xformers cutlass OK", xformers.__version__, tuple(o.shape))
except Exception as e:
    print("XFORMERS_KERNEL_FAILED", type(e).__name__, str(e)[:300])
PY
python -c "import torch, transformers, diffusers; print('IT env torch', torch.__version__, 'tf', transformers.__version__)"
pip freeze > $A/logs/pip_freeze.txt
stamp env_done
wait $WPID || true
grep -E 'VERIFIED|CHECKSUM_FAIL|LICENCE_REFUSED|WEIGHTS_' $A/logs/fetch_infinitetalk.log || true
grep -q WEIGHTS_OK $A/logs/fetch_infinitetalk.log || { echo SETUP_IT_FAILED; exit 1; }
du -sh $A/ckpt/*; df -h /root | tail -1
stamp weights_done
echo SETUP_IT_DONE
