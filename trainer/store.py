"""The store for the large free models of this device. They lie in the private folder, outside of OneDrive, never in git.

    python -m trainer.store list            what there is: name, size, licence and its page, folder
    python -m trainer.store get pictures    reads the licence again on the page of the model, says the size, then loads it, with its own Python
    python -m trainer.store check           compares every file with its checksum

A stopped "get" goes on where it was. Each model is fixed to one version, and the checksums are those that its page names for this version.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import venv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from .files import write
from .lists import load
from .settings import REPO, big, no_window, same_text

PAGE = "https://huggingface.co/"
SPARE = 20 * 2**30  # so much of the disk stays free
LARGE, PIECES = 500 * 2**20, 8  # a file that is larger comes over so many connections at once: some lines give each only a small part
LOST = 8 * 2**20  # when the power goes, so much at the end of a file may not have reached the disk
LIST = "checksums.json"  # beside the model: size and checksum of each file
STOPPED = (OSError, urllib.error.URLError, TimeoutError)


@dataclass(frozen=True)
class Model:
    folder: str
    repo: str
    version: str
    files: tuple[str, ...]
    licence: str  # as its page has to name it
    with_it: tuple[str, ...] = field(default=(), kw_only=True)  # models that it cannot work without: "get" loads them too
    code: tuple[str, str] = field(default=(), kw_only=True)  # its program: the address for git, and the one version of it. It lies beside the model, in "code"
    python: str = ""  # its environment: envs/<python>, from trainer/requirements-<python>.txt
    python_gb: float = 0  # to load
    also: tuple[Model, ...] = ()  # what it needs from other pages, into the same folder


MODELS = {  # by the id in trainer/data/models.json
    # Its page says "other", and below "Component Licenses": the weights and VAE_Wan are Apache 2.0, "If you only use Pro variant (VAE_WAN), the whole workflow is
    # under Apache-2.0". Model_Lite and VAE_LTX (Open RAIL-M) are never loaded.
    "live-face": Model("SoulX-FlashHead-1_3B", "Soul-AILab/SoulX-FlashHead-1_3B", "74d81686a7bd750b276ec1ade295bc4077c5868a", ("Model_Pro/*", "VAE_Wan/*", "README.md"), "other", "face", 3.0,
                       with_it=("live-face-ear",), code=("https://github.com/Soul-AILab/SoulX-FlashHead", "8ca0f753181ec972eb6eff8455638f0878a74317")),
    "live-face-ear": Model("wav2vec2-base-960h", "facebook/wav2vec2-base-960h", "22aad52d435eb6dbaf354bdad9b0da84ce7d6156", ("model.safetensors", "*config.json"), "apache-2.0"),
    "pictures": Model("FLUX.2-klein-4B", "black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294",
                      ("transformer/*", "text_encoder/*", "tokenizer/*", "vae/*", "scheduler/*", "model_index.json"), "apache-2.0", "pictures", 3.0),
    # trainer/steps/clips_program.py says why these: the video model in 4 bit, the add-ons for four steps, the reader of the text in 6 bit, the picture packer and the settings
    "clips-draft": Model("Wan2.2-I2V-A14B", "QuantStack/Wan2.2-I2V-A14B-GGUF", "6c6717459277b9cd1f72579d78a0fd62a79e57dc", ("*-Q4_K_M.gguf",), "apache-2.0", "clips", 3.0, (
        Model("", "lightx2v/Wan2.2-Distill-Loras", "57adea585d1d21085e2dfc91ce3c7b646cdd9345", ("wan2.2_i2v_A14b_*_noise_lora_rank64_lightx2v_4step_1022.safetensors",), "apache-2.0"),
        Model("", "Wan-AI/Wan2.2-I2V-A14B-Diffusers", "596658fd9ca6b7b71d5057529bbf319ecbc61d74", ("vae/*", "tokenizer/*", "transformer/config.json", "text_encoder/config.json"), "apache-2.0"),
        Model("", "city96/umt5-xxl-encoder-gguf", "b535255bee98c2b0a59ea7c0ae2dcd0c6657b3b7", ("umt5-xxl-encoder-Q6_K.gguf",), "apache-2.0"))),
    # The whole model, in 32 bit as its makers give it (117.5 GB): only for a large rented card, in the Volume of Modal. steps/clips_full_program.py says how
    "clips-full": Model("Wan2.2-I2V-A14B-full", "Wan-AI/Wan2.2-I2V-A14B-Diffusers", "596658fd9ca6b7b71d5057529bbf319ecbc61d74",
                        ("transformer/*", "transformer_2/*", "text_encoder/*", "tokenizer/*", "vae/*", "scheduler/*", "model_index.json"), "apache-2.0", "clips", 3.0),
    # A large movement that a real adult has shown in a film (69.4 GB): only its two halves, everything else comes from "clips-full". Written down on 1 January 2027, never loaded and
    # never tried; its page says Apache 2.0. steps/clips_led_program.py says how
    "clips-led": Model("Wan2.2-VACE-Fun-A14B", "alibaba-pai/Wan2.2-VACE-Fun-A14B", "4438caabbfdd7437bbb0283d86cb200d1b7223ba",
                       ("high_noise_model/*", "low_noise_model/*"), "apache-2.0", "clips", 3.0, with_it=("clips-full",)),
    # The three small ones that finish a clip share one Python and one program (steps/finish_program.py)
    "cutout": Model("BiRefNet", "ZhengPeng7/BiRefNet", "ee8863f3d5a45cee9a24359528309b5b8b8ced06",
                    ("BiRefNet_config.py", "birefnet.py", "config.json", "model.safetensors"), "mit", "finish", 3.0),
    # The weights 4.25 of Practical-RIFE, the version that its makers recommend. They have them only on Google Drive; this copy has the same numbers, compared on 26 December 2026
    "between": Model("RIFE-4.25", "mlx-community/RIFE-4.25", "6b650eaa5664aab280119511fe944861491aa15e", ("config.json", "model.safetensors"), "mit", "finish", 3.0),
    "tip": Model("SAM-2.1-small", "facebook/sam2.1-hiera-small", "ee5bba1d82bb8749febdf90f45e84b687142ba03",
                 ("config.json", "model.safetensors", "preprocessor_config.json", "processor_config.json", "video_preprocessor_config.json"), "apache-2.0", "finish", 3.0),
    # His films for the known sentences of a lesson (steps/speaking_program.py): the code and the weights that ran in this repository on 22 December 2026 (docs/STATUS.md, Phase 3
    # Run A). It runs in the Python of the live face: the program says how. The pages: "apache-2.0" and "mit"
    "speaking": Model("SoulX-FlashTalk-14B", "Soul-AILab/SoulX-FlashTalk-14B", "f3fda6499a6022862cadd39fc41ae63b64706e1b",
                      ("*.safetensors", "*.json", "*.pth", "google/*", "xlm-roberta-large/*", "LICENSE.txt"), "apache-2.0", "face", 3.0, with_it=("speaking-ear",),
                      code=("https://github.com/Soul-AILab/SoulX-FlashTalk", "2ba2e1e801d59a9f526212a5aae5d374db8f2978")),
    # To be tested against "speaking", and no lesson uses it (the owner, 29 December 2026). Its page declares no licence for the weights, so `get` refuses it: see licence_says
    "speaking-films": Model("AptAvatar", "TaoLiveAIGC/AptAvatar", "e5ae7ce74e1766693ed19473c3b51247351a0c78",
                            ("*.safetensors", "*.json", "*.pth", "google/*", "xlm-roberta-large/*", "LICENSE"), "apache-2.0", "face", 3.0, with_it=("speaking-ear",),
                            code=("https://github.com/TaoLiveAIGC/AptAvatar", "c3cc19ca4481d0aafa35998fe6a538003e5cef61")),
    "speaking-ear": Model("chinese-wav2vec2-base", "TencentGameMate/chinese-wav2vec2-base", "3991242c806928916fff4a8c0e4f76acf661b743",
                          ("config.json", "preprocessor_config.json", "pytorch_model.bin"), "mit"),
    "voice": Model("VoxCPM2", "openbmb/VoxCPM2", "7936080b41163874f38610f46f438e2c0757f9fd", ("*.json", "*.py", "model.safetensors", "audiovae.pth"), "apache-2.0", "voxcpm", 3.0),
}


class Refused(Exception):
    """In one sentence, why not."""


def about(id: str) -> dict:
    return next(m for m in load("models")["models"] if m["id"] == id)


def folder(id: str) -> Path:
    return big("models") / MODELS[id].folder


def python(name: str) -> Path:
    return big(f"envs/{name}") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def there(id: str) -> bool:
    """Everything has arrived: the list of checksums is written last."""
    return (folder(id) / LIST).is_file() and (not MODELS[id].python or _packages_there(MODELS[id].python)) and _code_there(id) and all(map(there, MODELS[id].with_it))


# --- the page of the model ---
def _ask(address: str) -> dict:
    with urllib.request.urlopen(address, timeout=30) as r:
        return json.load(r)


def licence_now(m: Model) -> str:
    """What the page of the model says today, not what it said when this list was written."""
    return str((_ask(f"{PAGE}api/models/{m.repo}").get("cardData") or {}).get("license") or "none")


def licence_says(id: str, m: Model | None = None) -> str:
    """What the page says today, or the reason why this model is not loaded. A page without any licence counts only with the makers' own written answer: the owner puts its address
    into trainer/data/models.json ("licence_said"). A page that names another licence is refused, whatever stands there."""
    m = m or MODELS[id]
    now, said = licence_now(m), str(about(id).get("licence_said", ""))
    if now == m.licence:
        return now
    if now == "none" and m is MODELS[id] and said.startswith("https://"):
        return f"none; the makers said {m.licence}: {said}"
    raise Refused(f"The page of {m.repo} names no licence. Nothing is loaded before its makers have confirmed {m.licence} in writing." if now == "none" else
                  f"The page of {m.repo} names another licence than before ({m.licence}): {now}. Nothing was loaded: look at it first.")


def files(m: Model) -> dict[str, dict]:
    """Size and checksum of each file. Large files have a sha256, small ones the number that git gives them."""
    return {s["rfilename"]: {"size": s["size"], "sum": s["lfs"]["sha256"] if s.get("lfs") else s["blobId"]}
            for s in _ask(f"{PAGE}api/models/{m.repo}/revision/{m.version}?blobs=true")["siblings"] if any(fnmatch(s["rfilename"], f) for f in m.files)}


def right(path: Path, want: dict) -> bool:
    if not path.is_file() or path.stat().st_size != want["size"]:
        return False
    with open(path, "rb") as f:
        if len(want["sum"]) == 64:
            return hashlib.file_digest(f, "sha256").hexdigest() == want["sum"]
        return hashlib.sha1(b"blob %d\0" % want["size"] + f.read()).hexdigest() == want["sum"]


def _fetch(m: Model, name: str, want: dict, to: Path) -> str:
    path = to / name
    if right(path, want):
        return "is there"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    begun = part.stat().st_size if part.is_file() else 0
    many = PIECES if want["size"] - begun > LARGE else 1
    step = -(-(want["size"] - begun) // many) if want["size"] > begun else 0
    pieces = [(path.with_name(f"{path.name}.part-{begun}-{n}"), begun + n * step, min(want["size"], begun + (n + 1) * step)) for n in range(many)] if step else []
    if step:
        with ThreadPoolExecutor(many) as several:
            for end in [several.submit(_piece, f"{PAGE}{m.repo}/resolve/{m.version}/{name}", *p) for p in pieces]:
                end.result()
        with open(part, "ab") as whole:
            for file, _, _ in pieces:
                with open(file, "rb") as f:
                    shutil.copyfileobj(f, whole, 1 << 22)
        for file, _, _ in pieces:
            file.unlink()
    if right(part, want):
        os.replace(part, path)
        return "loaded"
    part.unlink(missing_ok=True)  # complete and wrong
    raise Refused(f"{name} did not arrive as its page describes it. Try again later.")


def _piece(address: str, file: Path, begin: int, end: int) -> None:
    """One part of a file. It goes on where it stopped: a line that breaks off is normal with files of this size."""
    if file.is_file():
        os.truncate(file, max(0, file.stat().st_size - LOST))
    for last in (False, False, False, False, True):
        have = file.stat().st_size if file.is_file() else 0
        if have == end - begin:
            return
        try:
            ask = urllib.request.Request(address, headers={"Range": f"bytes={begin + have}-{end - 1}"})
            with urllib.request.urlopen(ask, timeout=60) as r, open(file, "ab" if r.status == 206 else "wb") as f:
                if r.status != 206 and begin:
                    raise OSError("This page does not give parts of a file.")
                shutil.copyfileobj(r, f, 1 << 20)
        except STOPPED:
            if last:
                raise
    if file.stat().st_size != end - begin:
        raise Refused(f"{file.name} did not arrive completely. The same command goes on from here.")


# --- a Python of its own ---
def _packages_there(name: str) -> bool:
    mark, wanted = big(f"envs/{name}") / "packages.txt", REPO / f"trainer/requirements-{name}.txt"
    return python(name).is_file() and same_text(mark, wanted)


def environment(name: str, say: str) -> None:
    """Tools that do not go together each get a Python of their own."""
    if _packages_there(name):
        return
    print(say, flush=True)
    wanted = REPO / f"trainer/requirements-{name}.txt"
    if not python(name).is_file():
        venv.create(big(f"envs/{name}"), with_pip=True)
    subprocess.run([python(name), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", wanted], check=True, creationflags=no_window())
    if alone := re.findall(r"^# alone: (\S+)$", wanted.read_text("utf-8"), re.M):  # packages that ask for much more than what is used of them
        subprocess.run([python(name), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps", *alone], check=True, creationflags=no_window())
    (big(f"envs/{name}") / "packages.txt").write_bytes(wanted.read_bytes())


# --- the program of a model ---
def _git(*words: str, at: Path) -> str:
    return subprocess.run(["git", "-C", at, *words], capture_output=True, text=True, encoding="utf-8", check=True, creationflags=no_window()).stdout.strip()


def _code_there(id: str) -> bool:
    """The number of a version is a checksum of all its files, so git itself says whether they are the right ones."""
    to = folder(id) / "code"
    try:
        return not MODELS[id].code or (to / ".git").is_dir() and _git("rev-parse", "HEAD", at=to) == MODELS[id].code[1]
    except (OSError, subprocess.CalledProcessError):
        return False


def _load_code(id: str) -> None:
    (address, version), to = MODELS[id].code, folder(id) / "code"
    try:
        if not (to / ".git").is_dir():
            subprocess.run(["git", "init", "--quiet", to], check=True, creationflags=no_window())
        _git("fetch", "--quiet", "--depth", "1", address, version, at=to)
        _git("-c", "advice.detachedHead=false", "checkout", "--quiet", "--force", version, at=to)
    except (OSError, subprocess.CalledProcessError):
        raise Refused(f"The program of the model did not arrive from {address}. Try again later.") from None


# --- the three commands ---
def get(id: str) -> None:
    m, card = MODELS[id], about(id)
    print(f"{card['name']}: {card['use']}")
    want, comes_from, to = {}, {}, folder(id)
    for part in (*m.also, m):  # what is small first
        print(f"  licence   {licence_says(id, part)}, read just now on {PAGE}{part.repo}")
        some = files(part)
        want |= some
        comes_from |= dict.fromkeys(some, part)
    size, missing = sum(w["size"] for w in want.values()), sum(w["size"] for n, w in want.items() if not (to / n).is_file())
    print(f"  size      {size / 1e9:.1f} GB, still to load {missing / 1e9:.1f} GB" + (f", and about {m.python_gb:.0f} GB of free Python packages" if m.python and not _packages_there(m.python) else ""))
    to.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(to).free < missing + SPARE:
        raise Refused(f"The disk is too full: {(missing + SPARE) / 1e9:.0f} GB have to be free.")
    print(f"  folder    {to}", flush=True)
    with ThreadPoolExecutor(1 if m.also else 4) as several:
        for name, how in zip(want, several.map(lambda n: _fetch(comes_from[n], n, want[n], to), want)):
            print(f"  {name:55} {how}", flush=True)
    write(to / LIST, {"model": m.repo, "version": m.version, "licence": m.licence, "files": want} | ({"also": [{"model": a.repo, "version": a.version} for a in m.also]} if m.also else {}))
    if m.python:
        environment(m.python, "The free Python packages for it are loaded ...")
    if not _code_there(id):
        print(f"  code      {m.code[0]}, version {m.code[1][:8]}", flush=True)
        _load_code(id)
    for other in m.with_it:
        if not there(other):
            get(other)
    print("Ready.")


def check(id: str) -> list[str]:
    """The files that are missing or not as they came."""
    return [n for n, w in json.loads((folder(id) / LIST).read_text("utf-8"))["files"].items() if not right(folder(id) / n, w)]


def show() -> None:
    for id, m in MODELS.items():
        card, size = about(id), "not loaded"
        if (folder(id) / LIST).is_file():
            size = f"{sum(w['size'] for w in json.loads((folder(id) / LIST).read_text('utf-8'))['files'].values()) / 1e9:.1f} GB" + ("" if there(id) else ", its Python is missing")
        print(f"{id}\n  name      {card['name']}\n  use       {card['use']}\n  size      {size}\n  licence   {card['licence']}, {PAGE}{m.repo}\n  folder    {folder(id)}")


def main(words: list[str]) -> int:
    match words:
        case ["list"]:
            show()
        case ["get", *ids] if ids and set(ids) <= set(MODELS):
            for id in ids:
                get(id)
        case ["check", *ids] if set(ids) <= set(MODELS):
            wrong = 0
            for id in ids or [i for i in MODELS if (folder(i) / LIST).is_file()]:
                if not (folder(id) / LIST).is_file():
                    raise Refused(f"“{id}” is not loaded.")
                bad = check(id)
                wrong += len(bad)
                print(f"{id}: {'every file is right' if not bad else 'wrong or missing: ' + ', '.join(bad)}")
            return bool(wrong)
        case _:
            print(f"{__doc__}\nModels: {', '.join(MODELS)}")
            return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, *STOPPED) as e:
        sys.exit(f"{e}")
