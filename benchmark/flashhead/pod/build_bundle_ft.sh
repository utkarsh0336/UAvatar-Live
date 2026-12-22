#!/usr/bin/env bash
# Builds the FlashTalk live bundle (code + Nancy 416x720 portrait + speech code; no weights, no secrets).
# Same layout as build_bundle_fh.sh so gpu_manager's BundleProvisioner and the backend are unchanged; select it with
# LIVE_GPU_RENDERER=flashtalk LIVE_GPU_GPU_COUNT=8 LIVE_GPU_BUNDLE_PATH=<out>.
#   FT_CODE=<SoulX-FlashTalk clone> NANCY_IMG=<nancy_416x720.png> MODELS=<dir with kokoro/ whisper/base.en/> \
#   OUT=<private dir> bash build_bundle_ft.sh
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../../.." && pwd)
FT_COMMIT=2ba2e1e801d59a9f526212a5aae5d374db8f2978
: "${FT_CODE:?SoulX-FlashTalk clone}" "${NANCY_IMG:?consented 416x720 Nancy crop}" "${MODELS:?speech models}" "${OUT:?output dir}"
[ "$(git -C "$FT_CODE" rev-parse HEAD)" = "$FT_COMMIT" ] || { echo "FlashTalk code is not at $FT_COMMIT" >&2; exit 2; }
W=$(mktemp -d); B=$W/uav-mt; mkdir -p "$B/logs" "$B/backend/uav_backend" "$B/ft"
cp "$HERE/fh_stream_server.py" "$HERE/flashtalk_engine.py" "$HERE/detail_hd.py" "$HERE/setup_eval.sh" "$HERE/boot.sh" "$B/"
cp "$REPO/benchmark/musetalk/pod/speech_worker.py" "$REPO/benchmark/musetalk/pod/requirements-speech.txt" \
   "$REPO/benchmark/musetalk/pod/stream_probe.py" "$B/"
cp "$REPO/backend/uav_backend/__init__.py" "$REPO/backend/uav_backend/speech.py" "$B/backend/uav_backend/"
(cd "$MODELS" && find kokoro whisper/base.en -type f ! -name "*.int8.onnx" | sort | xargs sha256sum) > "$B/speech_models.sha256"
cp -r "$FT_CODE/flash_talk" "$FT_CODE/requirements.txt" "$FT_CODE/LICENSE" "$B/ft/"
find "$B/ft" -name "__pycache__" -prune -exec rm -rf {} +
echo "SoulX-FlashTalk @ $FT_COMMIT (Apache-2.0); weights HF Soul-AILab/SoulX-FlashTalk-14B f3fda649 (apache-2.0); wav2vec TencentGameMate/chinese-wav2vec2-base 3991242c (MIT)" > "$B/ft/PIN.txt"
cp "$NANCY_IMG" "$B/nancy_416x720.png"
sed -i 's/\r$//' "$B"/*.sh
mkdir -p "$OUT"; (cd "$W" && tar czf "$OUT/mt_bundle_ft.tgz" uav-mt)
rm -rf "$W"
sha256sum "$OUT/mt_bundle_ft.tgz"; ls -la "$OUT/mt_bundle_ft.tgz"
