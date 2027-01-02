#!/usr/bin/env bash
# Run in WSL after prep: builds ~/uav-mt/bundle/mt_bundle.tgz (code + compact avatars + pins; no weights, no secrets).
set -euo pipefail
W=~/uav-mt; P=/mnt/c/Users/USER/Desktop/UAvatar-Live/benchmark/musetalk/pod
rm -rf $W/bundle; B=$W/bundle/uav-mt; mkdir -p $B/avatars $B/logs
cp $P/mt_stream_server.py $P/still_idle.py $P/lib_idle.py $P/stream_probe.py $P/requirements-pod.txt $P/setup_pod.sh $P/start_servers.sh $B/
# live call (volume layout): speech worker + boot/setup scripts + the backend's speech code (no config, no secrets)
cp $P/speech_worker.py $P/boot.sh $P/setup_volume.sh $P/setup_eval.sh $P/requirements-speech.txt $B/
R=/mnt/c/Users/USER/Desktop/UAvatar-Live/backend; mkdir -p $B/backend/uav_backend
cp $R/uav_backend/__init__.py $R/uav_backend/speech.py $R/uav_backend/voices.py $R/uav_backend/voice_choice.py $R/uav_backend/speakable.py $R/uav_backend/interim.py $R/uav_backend/language.py $R/uav_backend/language_words.json $B/backend/uav_backend/
# speech models from the backend's own cache (Whisper base.en, Kokoro v1.0 + voices), pinned by sha256
# The sha256 list always ships; the files themselves only with UAV_BUNDLE_SPEECH_MODELS=1 (else the pod downloads them).
M=/mnt/c/Users/USER/.cache/uavatar-live/models
(cd $M && find kokoro whisper/base.en -type f ! -name "*.int8.onnx" | sort | xargs sha256sum) > $B/speech_models.sha256
if [ "${UAV_BUNDLE_SPEECH_MODELS:-0}" = 1 ]; then
  mkdir -p $B/speech-models/whisper && cp -r $M/whisper/base.en $B/speech-models/whisper/ && cp -r $M/kokoro $B/speech-models/
fi
cp $W/src/models/hf_revisions.json $B/
grep -E "musetalkV15/|sd-vae/|whisper/" $W/src/models/weights.sha256 > $B/weights_pod.sha256
# InfiniteTalk-base avatar, compact: base video + masks + boxes + latents + 3 reference frames for the decode check
I=$B/avatars/nancy_it; mkdir -p $I/ref_frames
cp -r $W/avatars/nancy_it/masks $W/avatars/nancy_it/coords.pkl $W/avatars/nancy_it/mask_coords.pkl $W/avatars/nancy_it/latents.pt $I/
cp $W/in/it_base_155810.mp4 $I/base.mp4
for i in 0 100 200; do cp $W/avatars/nancy_it/frames/$(printf %08d $i).png $I/ref_frames/$i.png; done
python3 - <<PY
import json; m=json.load(open("$W/avatars/nancy_it/avatar.json")); m["video_file"]="base.mp4"; json.dump(m,open("$I/avatar.json","w"),indent=1)
PY
# nancy_it2: same Nancy, 57 s speaking base (it_base_155810 frames 0-6 + LivePortrait idle segments + frames 7-148),
# prepared on a GPU pod (prep_avatar.py --coords --device cuda); shipped compact the same way when present
I2=$W/avatars/nancy_it2
if [ -f $I2/avatar.json ]; then
  I=$B/avatars/nancy_it2; mkdir -p $I/ref_frames
  cp -r $I2/masks $I2/coords.pkl $I2/mask_coords.pkl $I2/latents.pt $I/
  cp $W/in/it_base2.mp4 $I/base.mp4; cp $I2/ref_frames/*.png $I/ref_frames/
  python3 - <<PY
import json; m=json.load(open("$I2/avatar.json")); m["video_file"]="base.mp4"; json.dump(m,open("$I/avatar.json","w"),indent=1)
PY
fi
# nancy_it3: expressive speaking base, 37 s of Nancy's own InfiniteTalk renders (11 Dec) joined with 6-frame fades
I3=$W/avatars/nancy_it3
if [ -f $I3/avatar.json ]; then
  I=$B/avatars/nancy_it3; mkdir -p $I/ref_frames
  cp -r $I3/masks $I3/coords.pkl $I3/mask_coords.pkl $I3/latents.pt $I/
  cp $W/in/it_base3.mp4 $I/base.mp4; cp $I3/ref_frames/*.png $I/ref_frames/
  python3 - <<PY
import json; m=json.load(open("$I3/avatar.json")); m["video_file"]="base.mp4"; json.dump(m,open("$I/avatar.json","w"),indent=1)
PY
fi
cp -r $W/avatars/nancy_still $B/avatars/
cp $W/in/reply_it02.wav $B/reply_it02.wav
# Version D alive-idle library (LivePortrait, rendered offline on the local GPU): MP4 segments + index.json
LIB=/mnt/c/Users/USER/Documents/UAvatar-private/idle-life-01/library
if [ -f $LIB/index.json ]; then mkdir -p $B/idle-lib && cp $LIB/index.json $LIB/*.mp4 $B/idle-lib/; fi
sed -i 's/\r$//' $B/*.sh
cd $W/bundle && tar czf mt_bundle.tgz uav-mt && sha256sum mt_bundle.tgz | cut -c1-64 > mt_bundle.sha256 && ls -la mt_bundle.tgz && cat mt_bundle.sha256
