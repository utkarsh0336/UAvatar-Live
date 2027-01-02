"""Secrets in the whole history of git (task 14.3, round 3). A key that was ever pushed is public for good, also when a later commit took it out: it has to be made invalid.

    python -m school release secrets            every version of every file in every branch
    python -m school release secrets --here     only the files of the newest commit

It says where something lies and of what kind it is, never the thing itself: this output may stand in a log at GitHub.
"""
from __future__ import annotations

import math
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LARGEST = 10 * 1024 * 1024  # a larger file is a film or a model; keys are not written there

KINDS: dict[str, re.Pattern[bytes]] = {k: re.compile(v) for k, v in {
    "private key": rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----\s+[A-Za-z0-9+/=]{20}",
    "key of Amazon": rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "key of GitHub": rb"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,})\b",
    "key of a language model": rb"\bsk-(?:ant-|proj-|or-v1-)?[A-Za-z0-9_-]{32,}",
    "key of Hugging Face": rb"\bhf_[A-Za-z0-9]{30,}\b",
    "key of Google": rb"\bAIza[0-9A-Za-z_-]{35}\b",
    "key of Slack": rb"\bxox[abprs]-[0-9A-Za-z-]{20,}",
    "key of Modal": rb"\ba[ks]-[A-Za-z0-9]{22}\b",
    "key of RunPod": rb"\brpa_[A-Z0-9]{30,}",
    "key of Stripe": rb"\b[sr]k_live_[0-9A-Za-z]{20,}",
    "signed token": rb"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{20,}",
    "login in an address": rb"\b[a-z][a-z0-9+]{2,12}://[^\s:/@\"'<>{}$%]{1,40}:([^\s:/@\"'<>{}$%]{8,})@[a-z0-9.-]+",
    "password or key with its name": rb"(?i)(?:pass(?:word|wd)|secret|token|api[_-]?key|private[_-]?key)[\"']?\s*[:=]\s*[\"']([A-Za-z0-9+/=_.~-]{16,})[\"']",
}.items()}
BARE = {"login in an address", "password or key with its name"}  # what stands there can be a word. All others have a beginning and a length that no word has
NAMES = re.compile(r"(^|/)(\.env(\.(?!example$)[\w.]+)?|credentials[\w.-]*\.json|id_(rsa|ed25519|ecdsa)|[\w.-]+\.(pem|p12|pfx|keystore|jks))$")

# What looks like a secret and is none. (place, kind) -> why. The place is a whole path, so that a new file is looked at anew.
NONE: dict[tuple[str, str], str] = {}


@dataclass(frozen=True)
class Found:
    kind: str
    path: str
    line: int
    blob: str


def _random(text: bytes) -> bool:
    """A key looks like thrown dice; a word such as "the-name-of-the-token" does not, nor does "abcdefgh12345678", which somebody typed for a test."""
    n = len(text)
    bits = -sum(v / n * math.log2(v / n) for v in Counter(text).values())
    in_order = sum(b - a in (0, 1) for a, b in zip(text, text[1:]))
    return bits >= 3.5 and in_order < n / 3 and any(48 <= b <= 57 for b in text) and any(b > 64 for b in text)


def _typed(text: bytes) -> bool:
    """One sign again and again, or the letters in their order: somebody showed the form of a key. Not "without a digit": one in 28 keys of Amazon has none, and with the rule for
    words every eighth of them was passed over (until 2 January 2027)."""
    return len(set(text)) < len(text) / 4 or sum(b - a in (0, 1) for a, b in zip(text, text[1:])) >= len(text) / 2


def look(content: bytes, path: str, blob: str = "") -> list[Found]:
    found = [Found("file for secrets", path, 1, blob)] if NAMES.search(path) and content.strip() else []
    for kind, pattern in KINDS.items():
        for m in pattern.finditer(content):
            said = m.group(m.lastindex or 0)
            if kind in BARE and not _random(said) or kind not in BARE and kind != "private key" and _typed(said) or (path, kind) in NONE:
                continue
            found.append(Found(kind, path, content.count(b"\n", 0, m.start()) + 1, blob))
    return found


def _git(root: Path, *words: str) -> str:
    return subprocess.run(["git", "-C", str(root), *words], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def history(root: Path | None = None, here: bool = False) -> tuple[int, list[Found]]:
    """(how many versions of files were read, what was found). Each version is read once, whatever number of commits hold it."""
    root = root or ROOT
    if here:
        lines = (line.split(None, 3) for line in _git(root, "ls-tree", "-r", "HEAD").splitlines())
        names = {line[2]: line[3] for line in lines if line[1] == "blob"}
    else:
        names = dict(line.split(" ", 1) for line in _git(root, "rev-list", "--objects", "--all").splitlines() if " " in line)
    found, n = [], 0
    with subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        for blob, path in names.items():
            git.stdin.write(blob.encode() + b"\n")
            git.stdin.flush()
            _, what, size = git.stdout.readline().split()
            content = _read(git.stdout, int(size))
            if what == b"blob" and len(content) <= LARGEST:
                n += 1
                found += look(content, path, blob)
        git.stdin.close()
    return n, sorted(found, key=lambda f: (f.kind, f.path, f.line))


def _read(stream, size: int) -> bytes:
    content = stream.read(size)
    stream.read(1)  # the end of the line after each file
    return content


def where(root: Path, blob: str) -> str:
    """The commit that brought it, and whether it was ever pushed."""
    first = _git(root, "log", "--all", "--reverse", f"--find-object={blob}", "--format=%h %as").splitlines()
    if not first:
        return "no commit"
    pushed = _git(root, "branch", "-r", "--contains", first[0].split()[0]).strip()
    return f"{first[0]}, {'pushed: public' if pushed else 'only on this computer'}"


def command(here: bool = False) -> int:
    n, found = history(here=here)
    for f in found:
        print(f"  {f.kind:32} {f.path}:{f.line}  ({where(ROOT, f.blob)})")
    print(f"{n} versions of files read, {len(found)} places to look at. A real key: make it invalid where it was made, then write a new one outside the repository.")
    return 1 if found else 0
