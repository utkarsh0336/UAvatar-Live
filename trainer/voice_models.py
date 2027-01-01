"""The voice and the ear for the live lesson (prompt 8): `python -m trainer voice` makes a Python of their own and loads the models, about 1.3 GB in all.

Only where questions are spoken and answered with sound: the desktop. Without it a lesson runs in the same way, questions are typed and answers are read.
Free for commercial use: Kokoro (Apache 2.0), Whisper base.en and small.en in the form of faster-whisper (MIT). Never in git.

`python -m trainer voice he` (or ar) loads the ear of another language of trainer/data/languages.json, about 1.6 GB, and only when two things stand there: "yes": true (the owner has said
yes to this model) and "files" with the version and the checksum of each file, as its page shows them. Until then it says what is missing and loads nothing.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import urllib.request
import venv
from pathlib import Path

from . import languages
from .lists import load as listed
from .settings import REPO, big, same_text

WANTED = REPO / "trainer/requirements-voice.txt"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
BASE = "https://huggingface.co/Systran/faster-whisper-base.en/resolve/3d3d5dee26484f91867d81cb899cfcf72b96be6c/"
SMALL = "https://huggingface.co/Systran/faster-whisper-small.en/resolve/d1d751a5f8271d482d14ca55d9e2deeebbae577f/"
FILES = {  # below models/: where it comes from, checksum
    "kokoro/kokoro-v1.0.onnx": (KOKORO, "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),
    "kokoro/voices-v1.0.bin": (KOKORO, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    "whisper-base.en/config.json": (BASE, "f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb"),
    "whisper-base.en/model.bin": (BASE, "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef"),
    "whisper-base.en/tokenizer.json": (BASE, "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df"),
    "whisper-base.en/vocabulary.txt": (BASE, "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf"),
    "whisper-small.en/config.json": (SMALL, "666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae"),
    "whisper-small.en/model.bin": (SMALL, "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a"),
    "whisper-small.en/tokenizer.json": (SMALL, "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df"),
    "whisper-small.en/vocabulary.txt": (SMALL, "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf"),
}


def _sum(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(name: str, files: dict[str, tuple[str, str]] = FILES) -> str:
    """One file, if it is missing or wrong. A file with a wrong checksum is not kept."""
    address, sha = files[name]
    path = big("models") / name
    if path.is_file() and _sum(path) == sha:
        return "is there"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    try:
        with urllib.request.urlopen(address + path.name, timeout=60) as r, open(part, "wb") as f:
            while piece := r.read(1 << 20):
                f.write(piece)
        if _sum(part) != sha:
            raise OSError("the file is not the one that was expected")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)
    return "loaded"


def load() -> None:
    folder, exe = big("envs/speech"), big("envs/speech") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    mark = folder / "packages.txt"
    if not (exe.is_file() and same_text(mark, WANTED)):
        print("The free Python packages for the voice are loaded, about 310 MB ...", flush=True)
        if not exe.is_file():
            venv.create(folder, with_pip=True)
        subprocess.run([exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", WANTED], check=True)
        mark.write_bytes(WANTED.read_bytes())
    for name in FILES:
        print(f"  {name:34} {fetch(name)}", flush=True)
    print("The voice and the ear are ready. The answers need Ollama too, with the model of models.json: ollama pull qwen3.5:4b (3.3 GB)")


PLACE = "https://huggingface.co/{source}/resolve/{version}/"


def ear(code: str) -> tuple[int, str]:
    """The ear of one language. (0, what was done) or (1, what is missing); then nothing was loaded."""
    if code not in languages.CODES or not languages.of(code).ears:
        return 1, f"There is no such language: {', '.join(languages.CODES)}."
    if code == "en":
        return 1, "The English ears come with `python -m trainer voice`."
    said = []
    for row in next(x for x in listed("languages")["languages"] if x["code"] == code)["ears"]:
        what = f"{row['folder']}: {row['from']}, {row['gb']} GB, {row['licence']}"
        if not row["yes"]:
            return 1, f"{what}. The owner has not said yes to loading it. Then \"yes\": true in trainer/data/languages.json."
        if not (row.get("files") and row.get("version")):
            return 1, f"{what}. Its version and the checksums of its files are missing in trainer/data/languages.json: read them on its page, nothing is loaded without them."
        files = {f"{row['folder']}/{name}": (PLACE.format(source=row["from"], version=row["version"]), sha) for name, sha in row["files"].items()}
        for name in sorted(files, key=lambda n: n.endswith("model.bin")):  # the large one last: as long as it is missing this ear is not there
            said.append(f"  {name:34} {fetch(name, files)}")
    return 0, "\n".join([*said, f"The ear for {languages.of(code).called} is ready."])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        end, words = ear(sys.argv[1])
        print(words)
        sys.exit(end)
    load()
