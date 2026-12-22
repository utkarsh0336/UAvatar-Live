#!/usr/bin/env bash
# FlashTalk-14B smoke on ONE rented pod: pinned env + weights, one offline Nancy render through our engine, evidence.
# Runs ON the pod (Linux, CUDA 12.8 image). It never creates, stops or deletes pods; the operator terminates the pod
# after copying out/ back. A hard wall-clock limit (SMOKE_MAX_MIN, default 50) kills the work if anything hangs.
#
# Inputs in $A (copied up by the operator, never committed): nancy_416x720.png (consented Nancy portrait,
# vertical crop), sales_reply_16k.wav (frozen 16 kHz mono PCM16 reply), plus this folder's flashtalk_engine.py and
# ft_smoke.py. Output: $A/out/{flashtalk_smoke.mp4,timing.json,nvidia-smi.txt,pip-freeze.txt,setup.log}.
#   GPUS=1 bash setup_flashtalk_smoke.sh   (1x H200/H100-80GB: quality + per-step timing, not real-time)
#   GPUS=8 bash setup_flashtalk_smoke.sh   (8x H100/H200 SXM: real-time step timing)
set -euo pipefail
A="${A:-/root/uav-ft}"; cd "$A"; mkdir -p out logs
GPUS="${GPUS:-1}"; MAX_MIN="${SMOKE_MAX_MIN:-50}"
FT_COMMIT=2ba2e1e801d59a9f526212a5aae5d374db8f2978          # Soul-AILab/SoulX-FlashTalk (Apache-2.0)
FT_WEIGHTS=f3fda6499a6022862cadd39fc41ae63b64706e1b         # Soul-AILab/SoulX-FlashTalk-14B (apache-2.0, 54.5 GB)
W2V=3991242c806928916fff4a8c0e4f76acf661b743                # TencentGameMate/chinese-wav2vec2-base (mit)
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 HF_HUB_ENABLE_HF_TRANSFER=1
t0=$(date +%s); stamp(){ echo "== $(( $(date +%s) - t0 ))s $*" | tee -a out/setup.log; }
( sleep $((MAX_MIN * 60)); echo "SMOKE_TIMEOUT after ${MAX_MIN} min" >> out/setup.log; pkill -f ft_smoke.py; pkill -f torchrun ) &
WATCHDOG=$!
trap 'kill $WATCHDOG 2>/dev/null || true' EXIT
for f in nancy_416x720.png sales_reply_16k.wav flashtalk_engine.py ft_smoke.py; do
  [ -f "$f" ] || { echo "missing input $f" | tee -a out/setup.log; exit 2; }
done
sha256sum nancy_416x720.png sales_reply_16k.wav flashtalk_engine.py ft_smoke.py > out/inputs.sha256
nvidia-smi > out/nvidia-smi.txt; stamp "gpus: $(nvidia-smi -L | wc -l) visible, using $GPUS"
# CPU work and the 56 GB download run in parallel
( set -e
  [ -d SoulX-FlashTalk/.git ] || git clone -q https://github.com/Soul-AILab/SoulX-FlashTalk.git
  git -C SoulX-FlashTalk checkout -q $FT_COMMIT
  python3 -m venv --clear venv-ft; . venv-ft/bin/activate
  pip install -q torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128
  PYV=$(python -c "import sys;print(f'cp{sys.version_info[0]}{sys.version_info[1]}')")
  pip install -q "https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.0.post2/flash_attn-2.8.0.post2+cu12torch2.7cxx11abiFALSE-${PYV}-${PYV}-linux_x86_64.whl"
  # Unpinned xfuser>=0.4.3 resolves to a release that needs a newer torch (custom_op tags=, seen on Run A
  # attempt 1, 2026-12-22). 0.4.3 is the version proven with torch 2.7.1 on the FlashHead pods; keep torch fixed.
  sed -e "/gradio/d" -e "/xfuser/d" SoulX-FlashTalk/requirements.txt > logs/ft_requirements.txt
  # Newer transformers returns no hidden_states for FlashTalk's wav2vec call; diffusers 0.41 needs hub>=1.32,
  # which transformers 4.51 refuses. These pins rendered Run A attempt 2 (ft_requirements.lock.txt).
  printf 'torch==2.7.1\ntorchvision==0.22.1\ntransformers==4.51.3\ntokenizers==0.21.4\ndiffusers==0.35.1\nhuggingface_hub==0.36.2\n' > logs/ft_constraints.txt
  pip install -q -r logs/ft_requirements.txt "xfuser==0.4.3" -c logs/ft_constraints.txt
  python -c "import torch, flash_attn, xformers, xfuser; print('FT imports ok', torch.__version__, torch.cuda.device_count())"
  pip freeze > "$A/out/pip-freeze.txt"; echo FT_ENV_OK ) > logs/ft_env.log 2>&1 &
P1=$!
( set -e
  pip install -q "huggingface_hub[cli,hf_transfer]<1" hf_transfer
  huggingface-cli download Soul-AILab/SoulX-FlashTalk-14B --revision $FT_WEIGHTS --local-dir models/SoulX-FlashTalk-14B
  huggingface-cli download TencentGameMate/chinese-wav2vec2-base --revision $W2V --local-dir models/chinese-wav2vec2-base
  du -sh models/*; echo FT_WEIGHTS_OK ) > logs/ft_weights.log 2>&1 &
P2=$!
command -v ffmpeg >/dev/null || (apt-get update -qq && apt-get install -y -qq ffmpeg) > logs/ffmpeg.log 2>&1
wait $P1 || { tail -20 logs/ft_env.log | tee -a out/setup.log; echo FT_ENV_FAIL; exit 5; }
stamp ft_env_ok
wait $P2 || { tail -20 logs/ft_weights.log | tee -a out/setup.log; echo FT_WEIGHTS_FAIL; exit 5; }
stamp ft_weights_ok
. venv-ft/bin/activate
ARGS=(--code "$A/SoulX-FlashTalk" --ckpt "$A/models/SoulX-FlashTalk-14B" --wav2vec "$A/models/chinese-wav2vec2-base"
      --image "$A/nancy_416x720.png" --wav "$A/sales_reply_16k.wav")
smoke(){  # smoke OUT_DIR LOG [extra args]
  local out=$1 lg=$2; shift 2
  if [ "$GPUS" -gt 1 ]; then torchrun --nproc_per_node="$GPUS" ft_smoke.py "${ARGS[@]}" --out "$out" "$@" > "$lg" 2>&1
  else python ft_smoke.py "${ARGS[@]}" --out "$out" "$@" > "$lg" 2>&1; fi
}
smoke "$A/out" logs/smoke.log || true
stamp "main smoke rc done: $(ls out/timing.json 2>/dev/null || echo NO_TIMING)"
# Optional prompt A/B (Phase 2 delivery style): same seed, image and audio, only the text prompt differs.
if [ -n "${FT_PROMPT_B:-}" ]; then
  smoke "$A/out/prompt_b" logs/smoke_prompt_b.log --prompt "$FT_PROMPT_B" || true
  stamp "prompt_b: $(ls out/prompt_b/timing.json 2>/dev/null || echo NO_TIMING)"
fi
# Optional latency experiments with shorter chunks (outside the vendor's trained 33-frame setting).
for FN in ${FT_EXTRA_FRAME_NUMS:-}; do
  if [ $(( $(date +%s) - t0 )) -ge $(( ${FT_EXTRA_BEFORE_MIN:-12} * 60 )) ]; then stamp "skip frame_num $FN (time)"; continue; fi
  smoke "$A/out/f$FN" "logs/smoke_f$FN.log" --frame-num "$FN" || true
  stamp "frame_num $FN: $(ls out/f$FN/timing.json 2>/dev/null || echo NO_TIMING)"
done
cp logs/*.log out/ 2>/dev/null || true
[ -f out/timing.json ] && [ -f out/flashtalk_smoke.mp4 ] || { echo SMOKE_FAIL | tee -a out/setup.log; exit 8; }
stamp SMOKE_DONE
