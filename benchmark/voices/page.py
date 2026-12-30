"""Hears every clip once more, takes the best try of each line and builds the page.

    python -m benchmark.voices.page hear [voice ...]     raw/<voice>/heard.json for the voices that are there: words, names, codes, manner of speaking
    python -m benchmark.voices.page build                index.html, sounds/, key.json and results.json, with all voices that have every line
"""
from __future__ import annotations

import base64
import hashlib
import json
import random
import shutil
import statistics
import sys
from pathlib import Path

from .hear import Ear, compare
from .lines import AVATARS, FOLDER, lines, said
from .sound import RATE, even, loudness, manner, read, save

NAMES = {"kokoro-now": "Kokoro, jaisa call mein pehle tha", "kokoro-best": "Kokoro, sudhara hua", "voxcpm2": "VoxCPM2", "qwen-aiden": "Qwen3-TTS, Aiden", "qwen-ryan": "Qwen3-TTS, Ryan",
         "qwen-serena": "Qwen3-TTS, Serena", "qwen-vivian": "Qwen3-TTS, Vivian", "chatterbox": "Chatterbox Turbo (sirf tulna ke liye)"}


def hear(voices: list[str], folder: Path = FOLDER, ear=None) -> None:
    ear, all_lines = ear or Ear(), {line["id"]: line for line in lines(folder)}
    for voice in voices or [v for v in NAMES if (folder / "raw" / v).is_dir()]:
        file = folder / "raw" / voice / "heard.json"
        out = json.loads(file.read_text("utf-8")) if file.is_file() else {}
        for clip in sorted((folder / "raw" / voice).glob("*/*-*.wav")):
            name, mark = f"{clip.parent.name}/{clip.stem}", clip.stat().st_mtime_ns
            if not clip.stem.split("-")[0].isdigit():
                continue
            line = all_lines[int(clip.stem.split("-")[0])]
            sound, rate = read(clip)
            if out.get(name, {}).get("of") != mark:
                out[name] = {"of": mark, "heard": ear.hear(sound, rate)} | manner(sound, rate, len(" ".join(map(said, line["says"])).split()))
            out[name] |= compare(" ".join(line["says"]), out[name]["heard"], line["must"])
        file.write_text(json.dumps(out, indent=1, ensure_ascii=False), "utf-8")
        print(f"{voice}: {sum(h['right'] for h in out.values())} of {len(out)} clips with every word and name")


def best_tries(heard: dict, avatar: str, count: list[int]) -> dict[int, str]:
    """For each line the try with every word and name; among these the one nearest to the usual height and pace of this voice, so that it stays one person."""
    own = {k.split("/")[1]: h for k, h in heard.items() if k.startswith(avatar + "/")}
    if not own:
        return {}
    high, pace = statistics.median(h["hertz"] or 1 for h in own.values()), statistics.median(h["words_a_second"] for h in own.values())
    far = lambda h: abs(h["hertz"] / max(1, high) - 1) * 4 + abs(h["words_a_second"] / max(.1, pace) - 1) * 2  # noqa: E731
    return {n: min(tries, key=lambda t: (len(own[t]["names_wrong"]), len(own[t]["missing"]), far(own[t]))) for n in count if (tries := [t for t in own if t.split("-")[0] == str(n)])}


def orders(voices: list[str], many: int, dice: random.Random) -> list[list[str]]:
    """One order for each line. Of many draws the one in which no voice stands in the same place too often: the first one heard has an advantage."""
    def uneven(rows):
        return sum(max(0, sum(r[place] == v for r in rows) - many / len(voices)) ** 2 for v in voices for place in range(len(voices)))
    return min(([dice.sample(voices, len(voices)) for _ in range(many)] for _ in range(3000)), key=uneven)


def build(folder: Path = FOLDER) -> dict:
    rows, clips, solution, results = lines(folder), {}, {}, {}
    ids = [r["id"] for r in rows]
    taken: dict[str, dict[str, dict[int, str]]] = {a: {} for a in AVATARS}
    for voice in NAMES:
        file = folder / "raw" / voice / "heard.json"
        if not file.is_file():
            continue
        heard = json.loads(file.read_text("utf-8"))
        made = json.loads((folder / "raw" / voice / "made.json").read_text("utf-8"))
        for avatar in AVATARS:
            tries = best_tries(heard, avatar, ids)
            if len(tries) == len(ids):  # a voice with a missing line is not on the page
                taken[avatar][voice] = tries
                firsts = [m.get("heard_first", m["first"]) for k, m in made.items() if k.startswith(avatar + "/") and "first" in m]
                own = [heard[f"{avatar}/{t}"] | made.get(f"{avatar}/{t}", {}) for t in tries.values()]
                results[f"{avatar}/{voice}"] = {
                    "right_lines": sum(o["right"] for o in own), "of": len(own), "understood": round(statistics.mean(o["understood"] for o in own), 3), "names_wrong": [n for o in own for n in o["names_wrong"]],
                    "hertz": statistics.median(o["hertz"] for o in own), "moves": round(statistics.mean(o["moves"] for o in own), 1), "words_a_second": round(statistics.mean(o["words_a_second"] for o in own), 2),
                    "work_for_a_second": round(sum(o["took"] for o in own) / sum(o["seconds"] for o in own), 3) if all("took" in o for o in own) else made.get("first", {}).get("middle", {}).get("share"),
                    "about": made.get("about"), "first": made.get("first", {}).get("middle") or (round(statistics.median(firsts), 3) if firsts else None)}
    mark = hashlib.sha256(json.dumps([taken, rows], sort_keys=True).encode()).hexdigest()
    dice = random.Random(mark)
    shutil.rmtree(folder / "sounds", ignore_errors=True)
    for avatar, voices in taken.items():
        for line, order in zip(rows, orders(list(voices), len(rows), dice) if voices else []):
            place = f"{avatar}/{line['id']}"
            clips[place], solution[place] = [], {}
            for letter, voice in zip("ABCDEFGHIJ", order):
                sound = even(*read(folder / "raw" / voice / avatar / f"{voices[voice][line['id']]}.wav"))
                name = f"sounds/{AVATARS[avatar].lower()}-{line['id']}-{letter}.wav"
                save(folder / name, sound, RATE)
                clips[place].append({"letter": letter, "src": name})
                solution[place][letter] = voice
                results[f"{avatar}/{voice}"].setdefault("lufs", []).append(round(loudness(sound, RATE), 1))
    key = {"build": mark[:6], "names": {v: NAMES[v] for v in {v for s in solution.values() for v in s.values()}}, "solution": solution}
    data = {"build": mark[:6], "avatars": [{"id": a, "name": n} for a, n in AVATARS.items() if taken[a]], "lines": [{"id": r["id"], "kind": r["kind"], "text": " ".join(r["says"])} for r in rows],
            "clips": clips, "key": base64.b64encode(json.dumps(key).encode()).decode()}
    page = Path(__file__).with_name("page.html").read_text("utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    (folder / "index.html").write_text(page, "utf-8")
    (folder / "key.json").write_text(json.dumps(key | {"tries": taken}, indent=1, ensure_ascii=False), "utf-8")
    (folder / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), "utf-8")
    return results


if __name__ == "__main__":
    if sys.argv[1] == "hear":
        hear(sys.argv[2:])
    else:
        for name, r in build().items():
            print(name, json.dumps({k: v for k, v in r.items() if k not in ("about",)}, ensure_ascii=False))
