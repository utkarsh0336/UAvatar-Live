#!/bin/bash
# Runs on the disposable pod. Code pinned to the commit reviewed locally; weights Apache-2.0.
exec > /workspace/setup.log 2>&1
set -x
cd /workspace
export PIP_BREAK_SYSTEM_PACKAGES=1 PIP_ROOT_USER_ACTION=ignore
date
pip install -q huggingface_hub hf_transfer
(
  git clone -q https://github.com/aigc-apps/VideoX-Fun.git && cd VideoX-Fun && git checkout -q 2f62475 &&
  pip install -q einops safetensors timm tomesd torchdiffeq torchsde scikit-image opencv-python-headless omegaconf \
      SentencePiece ftfy func_timeout "accelerate>=0.25.0" "diffusers>=0.30.1" "transformers>=4.46.2" \
      "imageio[ffmpeg]" beautifulsoup4 librosa && echo PIP_DONE
) &
HF_HUB_ENABLE_HF_TRANSFER=1 python3 -c "from huggingface_hub import snapshot_download as s; s('alibaba-pai/Wan2.1-Fun-V1.1-14B-Control', local_dir='/workspace/Wan2.1-Fun-V1.1-14B-Control')" && echo DL_DONE
wait
mkdir -p /workspace/VideoX-Fun/models/Diffusion_Transformer
ln -sfn /workspace/Wan2.1-Fun-V1.1-14B-Control /workspace/VideoX-Fun/models/Diffusion_Transformer/Wan2.1-Fun-V1.1-14B-Control
du -sh /workspace/Wan2.1-Fun-V1.1-14B-Control
python3 -c "import torch;print(torch.__version__, torch.cuda.get_device_name(0))"
date
echo SETUP_DONE
