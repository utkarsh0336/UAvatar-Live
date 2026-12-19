#!/usr/bin/env bash
# Builds the FlashHead live bundle (code + Nancy portrait + speech code; no weights, no secrets) -> mt_bundle.tgz
set -euo pipefail
W=/tmp/fhb; rm -rf $W; B=$W/uav-mt; mkdir -p $B/logs $B/backend/uav_backend $B/fh
P=/mnt/c/Users/USER/Desktop/UAvatar-Live/benchmark; R=/mnt/c/Users/USER/Desktop/UAvatar-Live/backend
FH=/mnt/c/Users/USER/Documents/UAvatar-private/flashhead
cp $P/flashhead/pod/detail_hd.py $FH/in/nancy_hd840.png $B/
cp $P/flashhead/pod/fh_stream_server.py $P/flashhead/pod/setup_eval.sh $P/flashhead/pod/boot.sh $B/
cp $P/musetalk/pod/speech_worker.py $P/musetalk/pod/requirements-speech.txt $P/musetalk/pod/stream_probe.py $B/
cp $R/uav_backend/__init__.py $R/uav_backend/speech.py $B/backend/uav_backend/
M=/mnt/c/Users/USER/.cache/uavatar-live/models
(cd $M && find kokoro whisper/base.en -type f ! -name "*.int8.onnx" | sort | xargs sha256sum) > $B/speech_models.sha256
cp -r $FH/code/flash_head $FH/code/requirements.txt $FH/code/LICENSE $B/fh/
find $B/fh -name ".DS_Store" -delete
echo "SoulX-FlashHead @ 8ca0f753181ec972eb6eff8455638f0878a74317 (Apache-2.0); weights HF 74d81686 (DiT Apache-2.0, VAE_LTX Open-RAIL-M)" > $B/fh/PIN.txt
cp $FH/in/nancy512.png $B/nancy512.png
mkdir -p $B/idle-lib && cp $FH/idle-lib/*.mp4 $FH/idle-lib/*.hd $FH/idle-lib/index.json $B/idle-lib/
sed -i 's/\r$//' $B/*.sh
cd $W && tar czf mt_bundle.tgz uav-mt && sha256sum mt_bundle.tgz | cut -c1-64 && ls -la mt_bundle.tgz
cp mt_bundle.tgz /mnt/c/Users/USER/Documents/UAvatar-private/deploy/mt_bundle_fh.tgz
