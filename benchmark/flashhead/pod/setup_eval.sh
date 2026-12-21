#!/usr/bin/env bash
# Live Video Call pod setup, FlashHead Lite renderer (14 Dec 2026). Same contract as the MuseTalk setup_eval.sh:
# the backend's provisioner runs it after unpacking the bundle to /root/uav-mt and waits for EVAL_READY / *_FAIL.
# Parallel: speech env | speech models | FlashHead env | FlashHead weights (HF, pinned revisions).
set -euo pipefail
A=/root/uav-mt; cd $A; mkdir -p logs
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 HF_HUB_ENABLE_HF_TRANSFER=1
export UAV_FLASHHEAD_VARIANT="${UAV_FLASHHEAD_VARIANT:-lite}"
case "$UAV_FLASHHEAD_VARIANT" in
  lite) MODEL_SUBDIR=Model_Lite; VAE_SUBDIR=VAE_LTX ;;
  pro) MODEL_SUBDIR=Model_Pro; VAE_SUBDIR=VAE_Wan ;;
  *) echo "Invalid FlashHead variant" >&2; exit 2 ;;
esac
t0=$(date +%s); stamp(){ echo "== $(( $(date +%s) - t0 ))s $*"; }
stamp start
# Volume cache (LIVE_GPU_NETWORK_VOLUME_ID set, mounted at /workspace): later pods skip installs and downloads.
#  - models live ON the volume (few big files: fast enough over the network)
#  - each venv is built on local disk and saved to the volume as ONE tar (pip writing ~100k small files straight to the
#    network volume took >18 min on 14 Dec); a cache hit extracts that tar back to the same local path.
# A step is reused only with a marker for its own inputs, so editing this script does not throw the models away.
C=/workspace/uav-cache
k(){ printf '%s' "$*" | cat - ${KF[@]+"${KF[@]}"} 2>/dev/null | sha256sum | cut -c1-12; }
KF=(requirements-speech.txt); K_SE=$(k speech-env-v2)
KF=(fh/requirements.txt);     K_FE=$(k fh-env-v2)
KF=(speech_models.sha256);    K_SM=$(k speech-models-v2)
KF=();                        K_FW=$(k fh-weights-v3 "$UAV_FLASHHEAD_VARIANT" 74d81686a7bd750b276ec1ade295bc4077c5868a 22aad52d435eb6dbaf354bdad9b0da84ce7d6156)
CACHE=""
cached(){ [ -n "$CACHE" ] && [ -f "$C/.ok-$1-$2" ]; }
mark(){ [ -n "$CACHE" ] && touch "$C/.ok-$1-$2" || true; }
# save_env NAME KEY: tar the local venv onto the volume (tmp + rename), then mark it
save_env(){ [ -n "$CACHE" ] || return 0
  while [ -e $C/venv-fh ] || [ -e $C/venv-speech ]; do sleep 2; done   # 25 GB volume: old dirs must be gone first
  tar -cf "$C/$1.tar.tmp" "$1" && mv -f "$C/$1.tar.tmp" "$C/$1.tar" && mark "$1" "$2"; }
# load_env NAME KEY: extract the cached venv to its local path; false when there is no valid cache
load_env(){ cached "$1" "$2" && [ -f "$C/$1.tar" ] && rm -rf "$1" && tar -xf "$C/$1.tar"; }
if mountpoint -q /workspace 2>/dev/null; then
  CACHE=1; mkdir -p $C/fh-models $C/speech-models
  for d in fh-models speech-models; do rm -rf $d; ln -s $C/$d $d; done
  # leftovers of the first (venv-on-volume) attempt: remove in the background
  ( rm -rf $C/venv-fh $C/venv-speech $C/.ok-*-1b385f711839 $C/.ok-*-b019129b0ff8 ) >/dev/null 2>&1 &
  stamp "volume cache on (env $K_FE/$K_SE, models $K_FW/$K_SM)"
fi
( set -e
  if load_env venv-speech $K_SE; then echo SPEECH_ENV_OK cached; exit 0; fi
  python -m venv --clear --system-site-packages venv-speech
  venv-speech/bin/pip install -q -r requirements-speech.txt
  venv-speech/bin/pip uninstall -q -y onnxruntime || true
  venv-speech/bin/pip install -q --force-reinstall --no-deps onnxruntime-gpu==1.23.2
  save_env venv-speech $K_SE; echo SPEECH_ENV_OK ) > logs/speech_env.log 2>&1 &
P1=$!
( set -e
  if cached speech_models $K_SM; then echo SPEECH_MODELS_OK cached; exit 0; fi
  get() { curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 --max-time 900 -o "$1" "$2"; }
  mkdir -p speech-models/kokoro speech-models/whisper/base.en; cd speech-models
  get kokoro/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx &
  get kokoro/voices-v1.0.bin  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin &
  for f in config.json model.bin tokenizer.json vocabulary.txt; do
    get whisper/base.en/$f https://huggingface.co/Systran/faster-whisper-base.en/resolve/main/$f & done
  wait
  grep -E "kokoro/(kokoro-v1.0.onnx|voices-v1.0.bin)|base.en/(config.json|model.bin|tokenizer.json|vocabulary.txt)" $A/speech_models.sha256 | sha256sum -c -
  mark speech_models $K_SM; echo SPEECH_MODELS_OK ) > logs/speech_models.log 2>&1 &
P2=$!
( set -e
  if load_env venv-fh $K_FE; then echo FH_ENV_OK cached; exit 0; fi
  python -m venv --clear venv-fh; . venv-fh/bin/activate
  pip install -q torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128
  PYV=$(python -c "import sys;print(f'cp{sys.version_info[0]}{sys.version_info[1]}')")
  pip install -q "https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.0.post2/flash_attn-2.8.0.post2+cu12torch2.7cxx11abiFALSE-${PYV}-${PYV}-linux_x86_64.whl"
  sed -e "/mediapipe/d" -e "/gradio/d" -e "/nvidia-nccl/d" -e "/xfuser/d" fh/requirements.txt > logs/fh_requirements.txt
  pip install -q -r logs/fh_requirements.txt "xfuser==0.4.3" attrs "huggingface_hub[cli,hf_transfer]<1"
  pip install -q --no-deps mediapipe==0.10.21 && pip install -q absl-py flatbuffers sounddevice "protobuf<5" matplotlib
  python -c "import torch, flash_attn, xformers, mediapipe, xfuser; print('FH imports ok', torch.__version__)"
  save_env venv-fh $K_FE; echo FH_ENV_OK ) > logs/fh_env.log 2>&1 &
P3=$!
( set -e
  if cached fh_weights $K_FW; then echo FH_WEIGHTS_OK cached; exit 0; fi
  pip install -q "huggingface_hub[cli,hf_transfer]<1" hf_transfer
  huggingface-cli download Soul-AILab/SoulX-FlashHead-1_3B --revision 74d81686a7bd750b276ec1ade295bc4077c5868a \
    --include "$MODEL_SUBDIR/*" "$VAE_SUBDIR/*" "config.json" "model_index.json" --local-dir fh-models/SoulX-FlashHead-1_3B
  huggingface-cli download facebook/wav2vec2-base-960h --revision 22aad52d435eb6dbaf354bdad9b0da84ce7d6156 \
    --local-dir fh-models/wav2vec2-base-960h
  du -sh fh-models/*; mark fh_weights $K_FW; echo FH_WEIGHTS_OK ) > logs/fh_weights.log 2>&1 &
P4=$!
wait $P3 || { tail -20 logs/fh_env.log; echo FH_ENV_FAIL; exit 5; }
stamp fh_env_ok
wait $P4 || { tail -20 logs/fh_weights.log; echo FH_WEIGHTS_FAIL; exit 5; }
stamp fh_weights_ok
wait $P1 || { tail -20 logs/speech_env.log; echo SPEECH_ENV_FAIL; exit 6; }
stamp speech_env_ok
wait $P2 || { tail -20 logs/speech_models.log; echo SPEECH_MODELS_FAIL; exit 7; }
stamp speech_models_ok
stamp EVAL_SETUP_DONE
UAV_ROOT=$A bash boot.sh
ok=0
for i in $(seq 1 240); do
  grep -q "READY port" logs/stream.log 2>/dev/null && grep -q "SPEECH READY" logs/speech.log 2>/dev/null && { ok=1; break; }
  pgrep -f fh_stream_server.py >/dev/null || { sleep 2; grep -q "READY port" logs/stream.log 2>/dev/null || break; }
  sleep 2
done
tail -n 4 logs/speech.log logs/stream.log
[ $ok = 1 ] || { (grep -E "Error|Trace" logs/stream.log logs/speech.log | tail -5) || true; echo SERVERS_READY_FAIL; exit 8; }
stamp EVAL_READY
