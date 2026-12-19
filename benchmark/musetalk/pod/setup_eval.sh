#!/usr/bin/env bash
# ONE approved staging evaluation (2026-12-12): set up the Live Video Call pod on TEMPORARY pod storage
# (no network volume). Run on the pod after the bundle is unpacked to /root/uav-mt. Steps run in parallel where
# safe: MuseTalk env+weights | speech env | speech models (same pinned URLs + sha256 as the hosted Docker image).
# Ends with EVAL_SETUP_DONE, then boots both servers (boot.sh) and waits for READY.
set -euo pipefail
A=/root/uav-mt; cd $A; mkdir -p logs
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 HF_HUB_ENABLE_HF_TRANSFER=1
t0=$(date +%s); stamp(){ echo "== $(( $(date +%s) - t0 ))s $*"; }
stamp start
( set -e
  python -m venv --system-site-packages venv-speech
  venv-speech/bin/pip install -q -r requirements-speech.txt
  venv-speech/bin/pip uninstall -q -y onnxruntime || true
  venv-speech/bin/pip install -q --force-reinstall --no-deps onnxruntime-gpu==1.23.2
  echo SPEECH_ENV_OK ) > logs/speech_env.log 2>&1 &
P1=$!
( set -e
  get() { curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 --max-time 900 -o "$1" "$2"; }
  mkdir -p speech-models/kokoro speech-models/whisper/base.en; cd speech-models
  get kokoro/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx &
  get kokoro/voices-v1.0.bin  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin &
  for f in config.json model.bin tokenizer.json vocabulary.txt; do
    get whisper/base.en/$f https://huggingface.co/Systran/faster-whisper-base.en/resolve/main/$f & done
  wait
  grep -E "kokoro/(kokoro-v1.0.onnx|voices-v1.0.bin)|base.en/(config.json|model.bin|tokenizer.json|vocabulary.txt)" ../speech_models.sha256 | sha256sum -c -
  echo SPEECH_MODELS_OK ) > logs/speech_models.log 2>&1 &
P2=$!
UAV_ROOT=$A bash setup_pod.sh > logs/setup_pod.log 2>&1 || { tail -20 logs/setup_pod.log; echo MUSETALK_FAIL; exit 5; }
stamp musetalk_ok
wait $P1 || { tail -20 logs/speech_env.log; echo SPEECH_ENV_FAIL; exit 6; }
stamp speech_env_ok
wait $P2 || { tail -20 logs/speech_models.log; echo SPEECH_MODELS_FAIL; exit 7; }
stamp speech_models_ok
stamp EVAL_SETUP_DONE
UAV_ROOT=$A bash boot.sh
ok=0
for i in $(seq 1 150); do
  grep -q "READY port" logs/stream.log 2>/dev/null && grep -q "SPEECH READY" logs/speech.log 2>/dev/null && { ok=1; break; }
  pgrep -f mt_stream_server.py >/dev/null || { sleep 2; grep -q "READY port" logs/stream.log 2>/dev/null || break; }
  sleep 2
done
tail -n 4 logs/speech.log logs/stream.log
[ $ok = 1 ] || { (grep -E "Error|Trace" logs/stream.log logs/speech.log | tail -5) || true; echo SERVERS_READY_FAIL; exit 8; }
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
stamp EVAL_READY
