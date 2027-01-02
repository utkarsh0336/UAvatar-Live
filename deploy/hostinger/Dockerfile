# UAvatar-Live (English voice call; video replies optional and off by default) for a Linux host.
# Build from the repository root:  docker build -f deploy/hostinger/Dockerfile -t uavatar-live:local .
# The image holds code and public model files only. Secrets come from an env file at run time, and Nancy's
# portrait is mounted read-only from the host. Nothing private is baked in.

# ---------- 1. Frontend build ----------
FROM node:22-bookworm-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
# Sofia's face (CC BY 4.0, 48 MB, checksum-pinned) is not in git. A failed download ends the build here.
COPY frontend/scripts/sofia/iris.mjs ./scripts/sofia/
RUN node scripts/sofia/iris.mjs
COPY frontend/ ./
RUN npm run build

# ---------- 2. Model files (public, checksum-pinned) ----------
FROM python:3.12-slim-bookworm AS models
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /models
# Kokoro v1.0 ONNX (Apache-2.0), Whisper base.en and small.en (second opinion on unsure lines) in
# CTranslate2 format (MIT).
RUN set -eu; \
    get() { curl -fsSL --retry 5 --retry-all-errors --connect-timeout 20 --speed-limit 50000 --speed-time 30 --max-time 900 -o "$1" "$2"; }; \
    mkdir -p kokoro whisper/base.en whisper/small.en; \
    get kokoro/kokoro-v1.0.onnx  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx; \
    get kokoro/voices-v1.0.bin   https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin; \
    for f in config.json model.bin tokenizer.json vocabulary.txt; do \
      get whisper/base.en/$f https://huggingface.co/Systran/faster-whisper-base.en/resolve/main/$f; \
      get whisper/small.en/$f https://huggingface.co/Systran/faster-whisper-small.en/resolve/main/$f; \
    done; \
    printf '%s\n' \
      "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5  kokoro/kokoro-v1.0.onnx" \
      "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  kokoro/voices-v1.0.bin" \
      "f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb  whisper/base.en/config.json" \
      "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef  whisper/base.en/model.bin" \
      "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df  whisper/base.en/tokenizer.json" \
      "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf  whisper/base.en/vocabulary.txt" \
      "666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae  whisper/small.en/config.json" \
      "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a  whisper/small.en/model.bin" \
      "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df  whisper/small.en/tokenizer.json" \
      "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf  whisper/small.en/vocabulary.txt" \
      | sha256sum -c -

# ---------- 3. Runtime ----------
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 openssh-client tini \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY deploy/hostinger/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock
COPY backend/uav_backend ./uav_backend
COPY backend/tests ./tests
# The avatars: the same files that the website is built from.
COPY frontend/src/profiles /app/profiles
COPY --from=web /src/frontend/dist /app/static
COPY --from=models /models /models
# For LIVE_GPU=modal only; nothing here runs without that setting. The client of Modal (Apache 2.0, pinned) has a Python of its own, because its
# packages differ from those of the server; /opt/live holds the files that the container at Modal is made of, laid out as in the repository.
COPY trainer/requirements-modal.txt /tmp/requirements-modal.txt
RUN python -m venv /opt/modal && /opt/modal/bin/pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements-modal.txt
COPY backend/modal_live/live_app.py /opt/live/backend/modal_live/
COPY trainer/requirements-face-fast.txt /opt/live/trainer/
COPY backend/uav_backend/__init__.py backend/uav_backend/speech.py backend/uav_backend/voices.py backend/uav_backend/voice_choice.py backend/uav_backend/speakable.py backend/uav_backend/interim.py backend/uav_backend/language.py backend/uav_backend/language_words.json /opt/live/backend/uav_backend/
COPY benchmark/flashhead/pod/fh_stream_server.py benchmark/flashhead/pod/detail_hd.py /opt/live/benchmark/flashhead/pod/
COPY benchmark/musetalk/pod/speech_worker.py benchmark/musetalk/pod/requirements-speech.txt /opt/live/benchmark/musetalk/pod/
RUN useradd --uid 10001 --create-home uav && mkdir -p /data/video-replies && chown -R uav /data
USER uav
ENV PYTHONUNBUFFERED=1 \
    DEPLOY_MODE=hosted \
    BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=8787 \
    STATIC_DIR=/app/static \
    AVATAR_PROFILES=/app/profiles \
    MEDIA_DIR=/data/media \
    PRESENTER_IMAGE=/data/media/nancy-portrait.png \
    VIDEO_OUT_DIR=/data/video-replies \
    VIDEO_RENDERER=none \
    WHISPER_MODEL_DIR=/models/whisper/base.en \
    WHISPER_ESCALATE_MODEL_DIR=/models/whisper/small.en \
    SALES_VARIATION=1 \
    KOKORO_MODEL=/models/kokoro/kokoro-v1.0.onnx \
    KOKORO_VOICES=/models/kokoro/voices-v1.0.bin \
    LIVE_GPU_MODAL_PYTHON=/opt/modal/bin/python \
    LIVE_GPU_APP_FILE=/opt/live/backend/modal_live/live_app.py \
    UAV_ENV_FILE=/nonexistent
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8787/api/health',timeout=4).status==200 else 1)"
ENTRYPOINT ["tini", "--"]
CMD ["python", "-m", "uav_backend.server"]
