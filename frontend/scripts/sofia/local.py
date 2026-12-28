"""Windows local preview with isolated CPU-only Ollama and a private Python environment."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT.parent / "sofia-local"
FRONT = ROOT / "frontend"
OLLAMA = DATA / "ollama"
PYTHON = DATA / "env/Scripts/python.exe"
VOICE = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
URL = "http://127.0.0.1:"
MODELS = ("all-minilm:22m", "qwen3.5:2b")


def environment():
    DATA.mkdir(exist_ok=True)
    OLLAMA.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update(OLLAMA_HOST="127.0.0.1:11634", OLLAMA_MODELS=str(DATA/"models"), OLLAMA_NO_CLOUD="1",
               OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="2", OLLAMA_CONTEXT_LENGTH="2048",
               OLLAMA_VULKAN="0", OLLAMA_NOPRUNE="1", CUDA_VISIBLE_DEVICES="-1", OMP_NUM_THREADS="2",
               SOFIA_LIVE="1", SOFIA_OLLAMA=URL+"11634", SOFIA_VOICE_DIR=str(DATA/VOICE), GOMAXPROCS="2",
               OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS="2", VITE_TRAINER="0",
               PIP_CACHE_DIR=str(DATA/"pip"), npm_config_cache=str(DATA/"npm"), PYTHONUTF8="1")
    return env


def fetch(url, target, expected):
    if not target.exists():
        subprocess.run(["curl.exe", "-fL", "--retry", "1", "-C", "-", url, "-o", str(target)+".part"], check=True)
        Path(str(target)+".part").replace(target)
    with target.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {target}")


def setup(env):
    print("First setup downloads standalone Ollama, Supertonic, two local models and dependencies (about 5 GB).")
    if shutil.disk_usage(DATA).free < 110_000_000_000:
        raise SystemExit("Not enough free space to keep 100 GB available.")
    if not (OLLAMA/"ollama.exe").is_file():
        archive = DATA/"standalone.zip"
        fetch("https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip", archive,
              "29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891")
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not any(key in name.lower() for key in ("cuda", "vulkan", "rocm", "mlx", "nvidia", "hipblas")):
                    z.extract(name, OLLAMA)
    if not (DATA/VOICE/"voice.bin").is_file():
        archive = DATA/(VOICE+".tar.bz2")
        fetch("https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"+archive.name, archive,
              "82fa96f91c4ef8abaaE3a14a3f4153facf88bed821d1f7331cec2700f432c427")
        with tarfile.open(archive) as tar:
            tar.extractall(DATA, filter="data")
    if not PYTHON.is_file():
        subprocess.run([sys.executable, "-m", "venv", DATA/"env"], env=env, check=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "numpy==2.5.4", "sherpa-onnx==2.0.4",
                    "soundfile==0.14.0", "callable-lipsync==0.5.0", "pocketsphinx==5.0.4",
                    "espeakng-loader==0.2.4", "phonemizer==3.6.0"], env=env, check=True)
    if not (FRONT/"node_modules/vite/bin/vite.js").exists():
        subprocess.run([shutil.which("npm.cmd"), "ci", "--ignore-scripts", "--no-fund", "--no-audit"],
                       cwd=FRONT, env=env, check=True)


def wait_for(process, url, seconds=60):
    for _ in range(seconds*2):
        if process.poll() is not None:
            raise SystemExit("Local process failed to start. Check the messages above.")
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except OSError:
            time.sleep(.5)
    raise SystemExit("Local startup timed out.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--setup", action="store_true", help="Download the dependencies and models, then start.")
    args = ap.parse_args()
    if sys.platform != "win32" or sys.version_info < (3, 12):
        raise SystemExit("Use Python 3.12 on Windows.")
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    current = kernel.GetCurrentProcess()
    if not kernel.SetPriorityClass(current, 0x40) or not kernel.SetProcessAffinityMask(current, 15):
        raise SystemExit("Could not set low priority and four logical processors.")
    for port in (5290, 8890, 11634):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Port {port} is already in use. No process has been stopped.")
    if not shutil.which("ffmpeg") or not shutil.which("node"):
        raise SystemExit("Node.js and FFmpeg are required.")
    env = environment()
    if args.setup:
        setup(env)
    if not PYTHON.is_file():
        raise SystemExit("First run with --setup.")
    local = dict(env, HOME=str(OLLAMA), USERPROFILE=str(OLLAMA), APPDATA=str(OLLAMA), LOCALAPPDATA=str(OLLAMA))
    started = []

    def start(command, cwd, values):
        p = subprocess.Popen(command, cwd=cwd, env=values, creationflags=subprocess.IDLE_PRIORITY_CLASS)
        started.append(p)
        return p

    try:
        exe = OLLAMA/"ollama.exe"
        wait_for(start([exe, "serve"], DATA, local), URL+"11634/api/tags")
        if args.setup:
            for model in MODELS:
                subprocess.run([exe, "pull", model], env=local, cwd=DATA, check=True)
        wait_for(start([PYTHON, "-m", "uav_backend.sofia_live"], ROOT/"backend", env), URL+"8890/api/access")
        wait_for(start(["node", "node_modules/vite/bin/vite.js", "--config", "vite.sofia.config.ts",
                        "--host", "127.0.0.1"], FRONT, env), URL+"5290/")
        print("\nTalk to Sofia at http://127.0.0.1:5290/?session=preview (Ctrl+C to exit)", flush=True)
        while all(p.poll() is None for p in started):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in reversed(started):
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=10)


if __name__ == "__main__":
    main()
