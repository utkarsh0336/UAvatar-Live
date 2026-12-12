#!/usr/bin/env bash
# Local (WSL, CPU) environment for MuseTalk 1.5 avatar preparation. Not used on the Pod.
# Weights come from the original hosts (huggingface.co, download.pytorch.org, adrianbulat.com, Google Drive id
# published in MuseTalk's download_weights.sh), never from the hf-mirror.com mirror that script uses.
set -euo pipefail
W=~/uav-mt; cd $W
[ -d venv ] || uv venv -q -p 3.10 venv
. venv/bin/activate
uv pip install -q torch==2.1.2 torchvision==0.16.2 --index-url https://download.pytorch.org/whl/cpu
uv pip install -q "mmcv==2.1.0" -f https://download.openmmlab.com/mmcv/dist/cpu/torch2.1/index.html
uv pip install -q --no-deps mmpose==1.3.2  # its chumpy dep (SMPL only) does not build; not used here
uv pip install -q "setuptools<70"  # mmcv/mmengine still import pkg_resources
uv pip install -q json_tricks munkres scipy xtcocotools matplotlib mmengine==0.10.7 mmdet==3.2.0 "numpy==1.23.5" diffusers==0.30.2 transformers==4.39.2 \
  accelerate==0.28.0 huggingface_hub==0.30.2 opencv-python==4.9.0.80 librosa==0.11.0 einops==0.8.1 omegaconf soundfile==0.12.1 gdown tqdm
python -c "import mmcv,mmpose,torch;print('ENV_OK',torch.__version__,mmcv.__version__,mmpose.__version__)"
M=$W/src/models; mkdir -p $M/musetalkV15 $M/sd-vae $M/whisper $M/dwpose $M/face-parse-bisent
python - <<'PY'
from huggingface_hub import hf_hub_download, HfApi
import json
M="/home/nancy/uav-mt/src/models"; api=HfApi(); revs={}
for repo, files, sub in [("TMElyralab/MuseTalk",["musetalkV15/unet.pth","musetalkV15/musetalk.json"],""),
                         ("stabilityai/sd-vae-ft-mse",["config.json","diffusion_pytorch_model.bin"],"sd-vae"),
                         ("openai/whisper-tiny",["config.json","pytorch_model.bin","preprocessor_config.json"],"whisper"),
                         ("yzd-v/DWPose",["dw-ll_ucoco_384.pth"],"dwpose")]:
    rev = api.model_info(repo).sha; revs[repo]=rev
    for f in files:
        hf_hub_download(repo, f, revision=rev, local_dir=f"{M}/{sub}" if sub else M)
json.dump(revs, open(f"{M}/hf_revisions.json","w"), indent=1); print(revs)
PY
cd $M/face-parse-bisent
[ -s resnet18-5c106cde.pth ] || curl -fsSL --retry 3 -o resnet18-5c106cde.pth https://download.pytorch.org/models/resnet18-5c106cde.pth
[ -s 79999_iter.pth ] || gdown -q 154JgKpzCPW82qINcVieuPH3fZ2e0P812 -O 79999_iter.pth
mkdir -p ~/.cache/torch/hub/checkpoints && cd ~/.cache/torch/hub/checkpoints
[ -s s3fd-619a316812.pth ] || curl -fsSL --retry 3 -o s3fd-619a316812.pth https://www.adrianbulat.com/downloads/python-fan/s3fd-619a316812.pth
cd $M && find . -type f \( -name "*.pth" -o -name "*.bin" -o -name "*.json" \) -exec sha256sum {} \; | sort -k2 > weights.sha256
sha256sum ~/.cache/torch/hub/checkpoints/s3fd-619a316812.pth >> weights.sha256; cat weights.sha256; echo PREP_ENV_DONE
