"""What the face does in ten simulated minutes of a call, with UAV_REACTIONS off and on: python docs/reactions/measure.py

The caller says the lines of cases.json in a mixed order, the rules (backend/uav_backend/reactions.py) choose, and the same class that moves the picture on the page
(frontend/src/visit/alive.ts) moves, without a browser. Only numbers about made-up lines: how it looks to a person, nobody has judged. No sound, no model, a few seconds.
"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
from uav_backend.mood import mood  # noqa: E402
from uav_backend.reactions import Reactions  # noqa: E402

MINUTES, CALLS = 10, 5
CASES = json.loads((HERE / "cases.json").read_text("utf-8"))["cases"]
GRAVE = ("bad_news", "trouble", "mixed")


def judged(case: dict, kind: str, grave: int, said: list[str]) -> dict:
    """What fits here. A case stands for itself in cases.json; in a long call "thank you" may come right after a death, and news may come twice."""
    like = case
    if case["say"] in said[-6:] and case["kind"] in (*GRAVE, "good_news", "surprise"):
        like = next(c for c in CASES if c["kind"] == "repeated" and ("serious" in c["emotion"]) == (case["kind"] in GRAVE))
    elif grave < 2 and kind in ("thanks", "greeting", "statement", "denied", "story", "surprise"):
        like = next(c for c in CASES if c["kind"] == "after_serious")
    return {"kind": like["kind"] if like is not case else kind, "may": like["may"], "never": like["never"], "grave": "serious" in like["emotion"] or case["kind"] == "insult"}


def call(seed: int) -> dict:
    """Times in seconds from the beginning of the call. Each line: he speaks, pauses, his words are known, the avatar thinks and answers under the live face, then it is quiet."""
    luck, rules = random.Random(seed), Reactions("measure", seed)
    t, turn, cues, states, lines, order, said, grave = 1.0, 0, [], [], [], [], [], 99  # grave: so many lines ago there was bad news
    while t < MINUTES * 60:
        order = order or luck.sample(CASES, len(CASES))
        case = order.pop()
        for line in [*case.get("before", []), case["say"]]:
            turn += 1
            of = case if line is case["say"] else None
            if not line:  # silence
                t += case["pause_s"]
                continue
            long = max(.9, len(line.split()) / 2.6)
            end = t + long
            cues += [[t, {"type": "speech"}], [end + .25, {"type": "pause", "spokeS": long}]]
            known = end + luck.uniform(.35, .7)  # the ear needs its time
            cues.append([known, {"type": "mood", "mood": mood(line)}])
            for m in rules.hears(line, turn, round(end * 16000)):
                due = m["offset_samples"] / m["sample_rate"]
                if known <= due + m["expires_ms"] / 1000:  # as the page does it: never before its moment, never too late
                    cues.append([max(known, due), {"type": "reaction", "what": m}])
            thinks, speaks = end + .65, end + luck.uniform(1.8, 2.8)
            over = speaks + luck.uniform(2, 6)
            states += [[thinks, "thinking"], [speaks, "speaking"], [over, "listening"]]
            if of:
                lines.append({"id": case["id"], "from": end, "to": speaks, **judged(case, case["kind"], grave, said)})
            said.append(line)
            grave = 0 if mood(line) == "serious" and case["kind"] not in ("insult", "denied") else grave + 1
            t = over + luck.uniform(1.2, 4)
    return {"seconds": MINUTES * 60, "seed": seed + 1, "cues": sorted(cues, key=lambda c: c[0]), "states": states, "lines": [x for x in lines if x["to"] < MINUTES * 60]}


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "calls.json"
        file.write_text(json.dumps([call(s) for s in range(1, CALLS + 1)]), "utf-8")
        return subprocess.run(["node", str(HERE / "life.mjs"), str(file)]).returncode


if __name__ == "__main__":
    sys.exit(main())
