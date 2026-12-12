#!/usr/bin/env bash
# FlashHead Pro FIXED-AUDIO SMOKE TEST, run ON a fresh, user-approved GPU Pod.
#
# Purpose: verify GPU/software compatibility, render the consented face with the
# frozen A02-en-long clip for visual review of face and lip-sync, and collect
# initial generation timings. It is NOT a live-conversation latency benchmark
# and it does NOT measure warm-model (model already resident) latency.
#
# NOT YET EXECUTED ANYWHERE. Prepared locally; syntax-checked only.
# It never stops or terminates the Pod: billing continues until the Pod is
# terminated through the provider and that state is confirmed.
#
# Required env:
#   RUN_ID        run identifier, e.g. fh-pro-smoke-01
#   INPUT_IMAGE   file name of the consented photo inside $WORK/inputs
#   INPUT_AUDIO   file name of the frozen WAV inside $WORK/inputs
#   CUTOFF_EPOCH  unix time (UTC seconds) after which no new work starts and any
#                 running step is killed; set to Pod start + 70 min (see docs)
# Optional env:
#   WORK             default /workspace/uav (must contain tools/ and inputs/)
#   FLASHHEAD_COMMIT git commit to check out (default: pinned below; the step fails on mismatch)
#   FH_HF_REVISION / W2V_HF_REVISION  Hugging Face revisions (default: pinned below)
#   LOSSY_ACCEL      FLASHHEAD_LOSSY_ACCEL value, default 0 (1 needs vLLM; out of scope)
#   FRAMES_PER_CHUNK default 28 (Pro: frame_num 33 - 5 motion frames)
#
# Operator stop: `touch $WORK/STOP` prevents any further step; kill the running
# step's process (it then fails and collect() runs).
# Exit codes: 0 done; 1 a step failed; 3 cutoff reached or STOP file. Every path ends in
# collect(), which writes $WORK/results/$RUN_ID.tar.gz and its .sha256.

set -u -o pipefail

: "${RUN_ID:?set RUN_ID}"
: "${INPUT_IMAGE:?set INPUT_IMAGE}"
: "${INPUT_AUDIO:?set INPUT_AUDIO}"
: "${CUTOFF_EPOCH:?set CUTOFF_EPOCH (unix seconds)}"
WORK="${WORK:-/workspace/uav}"
LOSSY_ACCEL="${LOSSY_ACCEL:-0}"
FRAMES_PER_CHUNK="${FRAMES_PER_CHUNK:-28}"
FH_REPO="https://github.com/Soul-AILab/SoulX-FlashHead.git"
# Pins resolved 2026-12-11 from official upstream (GitHub main HEAD; HF model API sha).
FLASHHEAD_COMMIT="${FLASHHEAD_COMMIT:-8ca0f753181ec972eb6eff8455638f0878a74317}"
FH_HF_REVISION="${FH_HF_REVISION:-74d81686a7bd750b276ec1ade295bc4077c5868a}"
W2V_HF_REVISION="${W2V_HF_REVISION:-22aad52d435eb6dbaf354bdad9b0da84ce7d6156}"
TEST_LABEL="FIXED-AUDIO SMOKE TEST (FlashHead Pro, lossy accel off): GPU compatibility, face/lip-sync review, initial generation timings. Not live latency; no warm-model measurement."
# Two generations, each a NEW Python process that reloads the model:
RUN1="run1_new_process_first"              # first load after download; includes model load + in-process first-chunk warm-up
RUN2="run2_new_process_repeat_cached_files" # repeat in a new process; model files likely in OS page cache; model reloaded

TOOLS="$WORK/tools"
INPUTS="$WORK/inputs"
OUT="$WORK/results/$RUN_ID"
mkdir -p "$OUT/logs" "$OUT/videos"
EVENTS="$OUT/events.jsonl"
CLOCK_ID="$(hostname)-boot$(cut -d. -f1 /proc/uptime 2>/dev/null || echo 0)-$$"
VENV="$WORK/venv"
PY="$VENV/bin/python"
COLLECT_RESERVE_S=180   # time kept back for collect() before the cutoff
EXTRA_STEP_ARGS=()

remaining() { echo $(( CUTOFF_EPOCH - $(date +%s) - COLLECT_RESERVE_S )); }

step() {  # step NAME TIMEOUT_S MIN_NEEDED_S CMD...
  local name="$1" timeout="$2" need="$3"; shift 3
  local left; left=$(remaining)
  if [ -e "$WORK/STOP" ]; then   # operator stop (e.g. the T+50 setup gate)
    echo "!! STOP file present; not starting ${name}"
    echo "{\"skipped_step\": \"$name\", \"reason\": \"operator_stop\"}" >> "$OUT/skipped.jsonl"
    collect; exit 3
  fi
  if [ "$left" -lt "$need" ]; then
    echo "!! cutoff: ${left}s left before reserve, ${name} needs ${need}s; not starting it"
    echo "{\"skipped_step\": \"$name\", \"reason\": \"cutoff\", \"left_s\": $left}" >> "$OUT/skipped.jsonl"
    collect; exit 3
  fi
  [ "$timeout" -gt "$left" ] && timeout="$left"
  python3 "$TOOLS/pod/run_step.py" --events "$EVENTS" --run-id "$RUN_ID" --clock-id "$CLOCK_ID" \
    --step "$name" --timeout "$timeout" --log "$OUT/logs/$name.log" ${EXTRA_STEP_ARGS[@]+"${EXTRA_STEP_ARGS[@]}"} -- "$@"
}

collect() {
  echo "== collecting artefacts into $OUT"
  if [ -n "${SMI_PID:-}" ]; then kill "$SMI_PID" 2>/dev/null || true; fi
  [ -x "$PY" ] && uv pip freeze --python "$PY" > "$OUT/pip_freeze.txt" 2>&1
  (cd "$WORK/SoulX-FlashHead" 2>/dev/null && git rev-parse HEAD) > "$OUT/flashhead_commit.txt" 2>&1
  (cd "$OUT/videos" && sha256sum ./* > ../video_sha256.txt 2>/dev/null)
  # Manifests hold private file names and the consent reference: they travel only
  # inside this archive, which is stored locally under the git-ignored benchmark/runs/.
  cp "$INPUTS"/*manifest*.json "$OUT/" 2>/dev/null
  cat > "$OUT/run_info.json" <<JSON
{"test_label": "$TEST_LABEL",
 "runs": {"$RUN1": "new process; first model load after download; chunk 0 includes in-process warm-up",
          "$RUN2": "new process; same inputs; model reloaded from likely OS-cached files; NOT a warm-model measurement"},
 "lossy_accel": "$LOSSY_ACCEL", "cutoff_epoch": $CUTOFF_EPOCH, "finished_epoch": $(date +%s)}
JSON
  python3 "$TOOLS/bench.py" summarize "$EVENTS" --gpu-csv "$OUT/gpu.csv" --allow-invalid \
    --test-label "$TEST_LABEL" --out "$OUT/summary.json" > "$OUT/summary.txt" 2>&1
  tar -czf "$WORK/results/$RUN_ID.tar.gz" -C "$WORK/results" "$RUN_ID"
  (cd "$WORK/results" && sha256sum "$RUN_ID.tar.gz" > "$RUN_ID.tar.gz.sha256")
  echo "== ARCHIVE: $WORK/results/$RUN_ID.tar.gz ($(du -h "$WORK/results/$RUN_ID.tar.gz" | cut -f1))"
  echo "== SHA256:  $(cut -d' ' -f1 "$WORK/results/$RUN_ID.tar.gz.sha256")"
  echo "== Download and verify it, then TERMINATE the Pod and confirm it is gone."
}

fail() { echo "!! $1 failed; no further paid steps"; collect; exit 1; }

nvidia-smi --query-gpu=timestamp,name,memory.used,memory.total,utilization.gpu \
  --format=csv,noheader,nounits -lms 500 > "$OUT/gpu.csv" 2>/dev/null &
SMI_PID=$!

step env_info 60 60 bash -c 'nvidia-smi; python3 --version; df -h / /workspace; uname -a' || true
step verify_audio 60 60 python3 "$TOOLS/bench.py" verify-manifest "$INPUTS/audio_manifest.json" --files-dir "$INPUTS" \
  || fail verify_audio
step verify_asset 60 60 python3 "$TOOLS/bench.py" verify-manifest "$INPUTS/asset_manifest.json" --files-dir "$INPUTS" \
  || fail verify_asset

# --- one-time setup (repeats on every fresh Pod) ---
# Ubuntu 24.04 marks system Python as externally managed (PEP 668): use the
# preinstalled uv, falling back to pip --break-system-packages only to get uv.
step install_python310 600 300 bash -c "command -v uv >/dev/null || python3 -m pip install -q --break-system-packages uv; uv python install 3.10 && uv venv -p 3.10 '$VENV'" \
  || fail install_python310
step install_torch 900 300 uv pip install --python "$PY" torch==2.7.1 torchvision==0.22.1 \
  --index-url https://download.pytorch.org/whl/cu128 || fail install_torch
step clone_flashhead 300 60 bash -c "git clone -q '$FH_REPO' '$WORK/SoulX-FlashHead' && cd '$WORK/SoulX-FlashHead' && git checkout -q '$FLASHHEAD_COMMIT' && test \"\$(git rev-parse HEAD)\" = '$FLASHHEAD_COMMIT' && git rev-parse HEAD" \
  || fail clone_flashhead
step install_requirements 1200 300 uv pip install --python "$PY" -r "$WORK/SoulX-FlashHead/requirements.txt" \
  || fail install_requirements
# Stop condition: flash-attn must install within 20 min (a long source build means stop).
step install_flash_attn 1200 300 bash -c "uv pip install --python '$PY' pip ninja setuptools wheel && '$PY' -m pip install flash_attn==2.8.0.post2 --no-build-isolation" \
  || fail install_flash_attn
step install_ffmpeg 600 120 bash -c 'command -v ffmpeg >/dev/null || (apt-get update -qq && apt-get install -y -qq ffmpeg)' \
  || fail install_ffmpeg
# Pin and download in one step. Pro only: never fetch Model_Lite/ or VAE_LTX/
# (LTX 0.9 VAE licence excludes commercialization). huggingface_hub<1.0 keeps
# transformers==4.57.3 (from requirements.txt) satisfied.
# Download at the PINNED revisions only. Pro only: never fetch Model_Lite/ or VAE_LTX/
# (LTX 0.9 VAE licence excludes commercialization). huggingface_hub<1.0 keeps
# transformers==4.57.3 (from requirements.txt) satisfied.
step download_weights 1200 300 bash -c "uv pip install --python '$PY' -q 'huggingface_hub<1.0' && '$PY' - <<'PY'
import json
from huggingface_hub import snapshot_download
base = '$WORK/SoulX-FlashHead/models/'
pins = {'Soul-AILab/SoulX-FlashHead-1_3B': '$FH_HF_REVISION', 'facebook/wav2vec2-base-960h': '$W2V_HF_REVISION'}
snapshot_download('Soul-AILab/SoulX-FlashHead-1_3B', revision=pins['Soul-AILab/SoulX-FlashHead-1_3B'],
                  local_dir=base + 'SoulX-FlashHead-1_3B',
                  allow_patterns=['Model_Pro/*', 'VAE_Wan/*', 'config.json', 'model_index.json'])
snapshot_download('facebook/wav2vec2-base-960h', revision=pins['facebook/wav2vec2-base-960h'],
                  local_dir=base + 'wav2vec2-base-960h', ignore_patterns=['*.h5', '*.msgpack', '*.ot'])
json.dump({'pinned': pins, 'source': 'pinned in smoke_flashhead_pro.sh'}, open('$OUT/hf_revisions.json', 'w'), indent=1)
print('downloaded at pinned revisions', pins)
PY
du -sh '$WORK/SoulX-FlashHead/models'/*" || fail download_weights
if [ -d "$WORK/SoulX-FlashHead/models/SoulX-FlashHead-1_3B/Model_Lite" ] || [ -d "$WORK/SoulX-FlashHead/models/SoulX-FlashHead-1_3B/VAE_LTX" ]; then
  fail "licence guard (Lite/LTX files present)"
fi

# --- precision evidence: what the pinned launch path sets, plus runtime support ---
# generate_video.py -> flash_head/inference.py builds FlashHeadPipeline without param_dtype,
# whose default is torch.bfloat16 at the pinned commit; LOSSY_ACCEL=0 disables FP8 GEMM,
# FP16 VAE accumulation and the fused bf16 RoPE kernel. Recorded, not assumed.
step precision_evidence 120 60 bash -c "cd '$WORK/SoulX-FlashHead' && echo commit \$(git rev-parse HEAD) && \
  grep -n 'param_dtype=' flash_head/src/pipeline/flash_head_pipeline.py | head -3 && \
  grep -n 'FlashHeadPipeline(' -A6 flash_head/inference.py && \
  echo FLASHHEAD_LOSSY_ACCEL=$LOSSY_ACCEL && \
  '$PY' -c 'import torch;print(\"torch\",torch.__version__,\"cuda\",torch.version.cuda,\"gpu\",torch.cuda.get_device_name(0),\"bf16_supported\",torch.cuda.is_bf16_supported())'" \
  || fail precision_evidence

# --- two generations, each a separate process (model reloaded each time) ---
# run1 needs >= 8 min left; run2 >= 6 min, otherwise it is skipped and collection starts.
NEED=480
for RUN in "$RUN1" "$RUN2"; do
  EXTRA_STEP_ARGS=(--flashhead-chunks --run-label "$RUN" --frames-per-chunk "$FRAMES_PER_CHUNK")
  step "generate_$RUN" 900 "$NEED" \
    env -C "$WORK/SoulX-FlashHead" CUDA_VISIBLE_DEVICES=0 FLASHHEAD_LOSSY_ACCEL="$LOSSY_ACCEL" \
      "$PY" generate_video.py \
      --ckpt_dir "$WORK/SoulX-FlashHead/models/SoulX-FlashHead-1_3B" \
      --wav2vec_dir "$WORK/SoulX-FlashHead/models/wav2vec2-base-960h" \
      --model_type pro \
      --cond_image "$INPUTS/$INPUT_IMAGE" \
      --audio_path "$INPUTS/$INPUT_AUDIO" \
      --audio_encode_mode stream \
      --base_seed 42 \
      --save_file "$OUT/videos/$RUN.mp4" \
    || fail "generate_$RUN"
  NEED=360
done
EXTRA_STEP_ARGS=()

collect
echo "== smoke test script finished"
