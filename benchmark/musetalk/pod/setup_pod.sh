#!/usr/bin/env bash
# UAvatar-Live MuseTalk 1.5 streaming benchmark: Pod setup. Image runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204.
# Usage on the Pod: bash /root/uav-mt/setup_pod.sh > /root/uav-mt/logs/setup.log 2>&1   (ends with SETUP_DONE)
set -euo pipefail
A=${UAV_ROOT:-/root/uav-mt}; cd $A; mkdir -p logs out
export HF_HUB_ENABLE_HF_TRANSFER=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1
t0=$(date +%s); stamp(){ echo "== $(( $(date +%s) - t0 ))s $*"; }
stamp start; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader; python --version
REV=c7513c27150a86d8c11222a5058940269fd06196
[ -d src/.git ] || git clone -q https://github.com/TMElyralab/MuseTalk.git src
git -C src checkout -q $REV; [ "$(git -C src rev-parse HEAD)" = $REV ] || { echo CODE_PIN_MISMATCH; exit 4; }
stamp code_ok
[ -d venv ] || python -m venv --system-site-packages venv
. venv/bin/activate
python -m pip freeze 2>/dev/null | grep -iE '^(torch|torchvision|torchaudio|triton)==' > logs/torch_constraints.txt; cat logs/torch_constraints.txt
pip install -q -c logs/torch_constraints.txt -r requirements-pod.txt hf_transfer
stamp env_ok
python - <<'PY'
import json, os
from huggingface_hub import hf_hub_download
revs = json.load(open(os.environ.get("UAV_ROOT", "/root/uav-mt") + "/hf_revisions.json")); M = os.environ.get("UAV_ROOT", "/root/uav-mt") + "/src/models"
for repo, files, sub in [("TMElyralab/MuseTalk", ["musetalkV15/unet.pth", "musetalkV15/musetalk.json"], ""),
                         ("stabilityai/sd-vae-ft-mse", ["config.json", "diffusion_pytorch_model.bin"], "sd-vae"),
                         ("openai/whisper-tiny", ["config.json", "pytorch_model.bin", "preprocessor_config.json"], "whisper")]:
    for f in files:
        hf_hub_download(repo, f, revision=revs[repo], local_dir=f"{M}/{sub}" if sub else M)
PY
(cd src/models && sha256sum -c $A/weights_pod.sha256) || { echo WEIGHTS_MISMATCH; exit 5; }
stamp weights_ok
python -c "import torch,diffusers,transformers,cv2,librosa;print('cuda',torch.cuda.is_available(),torch.__version__,diffusers.__version__,transformers.__version__)"
pip freeze > logs/pip_freeze.txt
stamp SETUP_DONE
