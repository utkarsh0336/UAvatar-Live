"""The page on which the owner hears today's voice and the told one side by side, without names (page.html, as for the voices of 30 December).

    python -m benchmark.voices.manners_page build [way]        VOICES_FOLDER/index.html, sounds/, and key.js with the solution, which the page reads only when it is asked
    python -m benchmark.voices.manners_page solve <file>       the result text of the owner, copied into a file: how often each voice was chosen

Jarvis and Nancy: kokoro-best against VoxCPM2 with its manner. The AI teacher: his own voice as the lesson tells it today against the same voice with the manner.
No try is chosen by its sound. It is the first one in which the ear program found every word, as the lesson does it too.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import shutil
import sys
from pathlib import Path

from .manners import LINES, WHO, folder, fresh, rows
from .sound import RATE, even, loudness, read, save

NAMES = {"today": "Aaj ki awaaz", "told": "Nayi awaaz, bhaav ke saath"}
TODAY = {"jarvis": "kokoro", "nancy": "kokoro", "teacher": "today"}
WORDS = {
    "title": "Kaun si awaaz asli insaan jaisi lagti hai?",
    "intro": "Headphone lagao. Har sentence ke liye A aur B dono suno, phir woh chuno jo us baat ke liye zyada asli aur sahi lagti hai. A aur B har sentence mein badal sakte hain. "
             "Volume dono ka barabar hai. Beech mein rukna ho to ruk jao, chuna hua yaad rehta hai. Sab AI awaazein hain, kisi asli insaan ki copy nahi.",
    "ask": "Play dabao, dono suno, phir ek chuno",
}


def first_right(heard: dict, who: str, line: str, way: str) -> str:
    tries = sorted((n for n in heard if n.startswith(f"{who}/{line}/{way}/")), key=lambda n: int(n.rsplit("/", 1)[1]))
    return next((n for n in tries if heard[n]["right"]), tries[0]) if tries else ""


def halves(many: int, dice: random.Random) -> list[bool]:
    """In half of the sentences today's voice is A, and never more than three times in a row."""
    while True:
        row = [n % 2 == 0 for n in range(many)]
        dice.shuffle(row)
        if not re.search("1111|0000", "".join("01"[x] for x in row)):
            return row


def build(way: str = "words", where: Path | None = None) -> dict:
    where = where or folder()
    heard, clips, solution, tries, mark = fresh(rows(where / "heard.jsonl")), {}, {}, {}, hashlib.sha256()
    picked = {f"{w}/{x.id}": {"today": first_right(heard, w, x.id, TODAY[w]), "told": first_right(heard, w, x.id, way)} for w in WHO for x in LINES if w in x.who}
    picked = {k: v for k, v in picked.items() if all(v.values())}
    mark.update(json.dumps([picked, {n: heard[n]["of"] for v in picked.values() for n in v.values()}], sort_keys=True).encode())
    dice, shown = random.Random(mark.hexdigest()), where / "sounds"
    shutil.rmtree(shown, ignore_errors=True)
    for w in WHO:
        own = [k for k in picked if k.startswith(w + "/")]
        for n, (k, today_first) in enumerate(zip(own, halves(len(own), dice) if own else []), 1):
            clips[k], solution[k] = [], {}
            for letter, kind in zip("AB", ("today", "told") if today_first else ("told", "today")):
                sound, name = even(*read(where / "raw" / f"{picked[k][kind]}.wav")), f"sounds/{w}-{n}-{letter}.wav"
                save(where / name, sound, RATE)
                clips[k].append({"letter": letter, "src": name})
                solution[k][letter], tries[f"{k}/{kind}"] = kind, {"try": picked[k][kind], "lufs": round(loudness(sound, RATE), 1)}
    build_id = mark.hexdigest()[:6]
    data = {"build": build_id, "avatars": [{"id": w, "name": n} for w, n in WHO.items() if any(k.startswith(w + "/") for k in clips)], "words": WORDS, "equal": True, "keyFile": "key.js",
            "lines": [{"id": x.id, "kind": x.title.removeprefix("Teacher: "), "text": x.say} for x in LINES], "clips": clips}
    if (where / "hindi/index.html").is_file():  # hindi.py page
        data["more"] = {"href": "hindi/index.html", "textContent": "Dusra page: Hindi aur English mein kaun si awaaz sahi bolti hai?"}
    page = Path(__file__).with_name("page.html").read_text("utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    (where / "index.html").write_text(page, "utf-8")
    key = {"build": build_id, "names": NAMES, "solution": solution, "tries": tries}
    (where / "key.js").write_text("window.KEY = " + json.dumps(key, indent=1, ensure_ascii=False) + ";\n", "utf-8")
    return key


def solve(text: str, where: Path | None = None) -> dict:
    """{"Jarvis": {"today": 3, "told": 8, "=": 1, "-": 0, "open": 0}, ...}"""
    key = json.loads((where or folder()).joinpath("key.js").read_text("utf-8").removeprefix("window.KEY = ").rstrip().removesuffix(";"))
    if f"page {key['build']}" not in text:
        raise SystemExit("This result belongs to another build of the page")
    out, who = {}, ""
    for line in text.splitlines():
        if line.strip() in WHO.values():
            who = next(w for w, n in WHO.items() if n == line.strip())
            out[WHO[who]] = dict.fromkeys(("today", "told", "=", "-", "open"), 0)
        elif who and (m := re.match(r"(\d+) [^:]+: (A\b|B\b|dono ek jaise|koi nahi|baaki)", line)):
            places = [k for k in key["solution"] if k.startswith(who + "/")]
            out[WHO[who]][{"dono ek jaise": "=", "koi nahi": "-", "baaki": "open"}.get(m[2]) or key["solution"][places[int(m[1]) - 1]][m[2]]] += 1
    return out


if __name__ == "__main__":
    if sys.argv[1] == "solve":
        print(json.dumps(solve(Path(sys.argv[2]).read_text("utf-8")), ensure_ascii=False))
    else:
        made = build(*sys.argv[2:])
        print(made["build"], len(made["solution"]), "sentences; not the first try:", [v["try"] for v in made["tries"].values() if not v["try"].endswith(("/11", "/kokoro/1"))], "loudness", {v["lufs"] for v in made["tries"].values()})
