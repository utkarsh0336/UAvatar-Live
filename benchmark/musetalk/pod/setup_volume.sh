#!/usr/bin/env bash
# ONE-TIME: fill a RunPod network volume (mounted at /workspace) for the Live Video Call pods.
# Run on a pod that has the volume mounted, after copying the bundle to /workspace/uav-mt (see build_bundle.sh).
# Result: /workspace/uav-mt/{src (MuseTalk @ pin + weights), venv (MuseTalk), venv-speech, speech-models, backend,
#          avatars/nancy_it, idle-cache}; ends with VOLUME_DONE. Idempotent: re-running checks hashes and skips work.
set -euo pipefail
A=/workspace/uav-mt; cd $A; mkdir -p logs
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 HF_HUB_ENABLE_HF_TRANSFER=1
t0=$(date +%s); stamp(){ echo "== $(( $(date +%s) - t0 ))s $*"; }
# 1) MuseTalk code + weights + venv (same steps as the benchmark setup, but on the volume)
UAV_ROOT=$A bash $A/setup_pod.sh
stamp musetalk_ok
# 2) speech venv: same packages/versions as the backend (requirements.lock), GPU onnxruntime for Kokoro
[ -d venv-speech ] || python -m venv --system-site-packages venv-speech   # sees the image's CUDA/cuDNN pip libs
venv-speech/bin/pip install -q -r requirements-speech.txt
venv-speech/bin/pip uninstall -q -y onnxruntime || true                   # kokoro-onnx pulls the CPU build
venv-speech/bin/pip install -q --force-reinstall --no-deps onnxruntime-gpu==1.23.2
venv-speech/bin/python -c "import onnxruntime as o; assert 'CUDAExecutionProvider' in o.get_available_providers(), o.get_available_providers()"
stamp speech_env_ok
# 3) speech models: copied in the bundle from the backend's own model cache; verify hashes
(cd speech-models && sha256sum -c ../speech_models.sha256)
stamp speech_models_ok
# 4) first boot renders the listening idle loop into idle-cache (reused by every later pod)
UAV_BOOT_ONCE=1 bash $A/boot.sh
stamp VOLUME_DONE
