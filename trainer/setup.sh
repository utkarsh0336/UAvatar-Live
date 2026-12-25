#!/usr/bin/env bash
# Makes this Linux computer ready for the Avatar Trainer. One command, in the folder of the repository:
#
#     bash trainer/setup.sh
#
# It uses the Python 3.12 of this computer. If there is none, it loads a free one (31 MB) into the private data folder: nothing is installed into the system.
# Everything else is in trainer/prepare.py.
set -euo pipefail
release=20261215
name="cpython-3.12.16+$release-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
sha=482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad

data="${UAVATAR_TRAINER_DATA:-$HOME/Documents/UAvatar-private/avatar-trainer}"
big="${UAVATAR_TRAINER_BIG:-$data}"
envs="$big/envs"

find_python() {
  for try in "$envs/python/bin/python3.12" python3.12 python3; do
    if "$try" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null; then
      command -v "$try"
      return
    fi
  done
}

python="$(find_python)"
if [ -z "$python" ]; then
  echo "This computer has no Python 3.12. A free one is loaded, 31 MB ..."
  mkdir -p "$envs"
  # A connection that hangs is given up and tried again.
  curl -fsSL --connect-timeout 20 --speed-time 30 --speed-limit 1000 --retry 5 --retry-all-errors -o "$envs/python.tar.gz" "https://github.com/astral-sh/python-build-standalone/releases/download/$release/${name/+/%2B}"
  if ! echo "$sha  $envs/python.tar.gz" | sha256sum --check --status; then
    rm "$envs/python.tar.gz"
    echo "The loaded Python is not the one that was expected. It was deleted and not used. Run this command again."
    exit 1
  fi
  tar -xzf "$envs/python.tar.gz" -C "$envs"
  rm "$envs/python.tar.gz"
  python="$(find_python)"
fi
cd "$(dirname "$0")/.."
exec "$python" -m trainer.prepare "$@"
