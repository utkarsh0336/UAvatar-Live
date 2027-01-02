"""Plays the sentences of cases-live.json into the chooser that answers while the person still speaks (backend/uav_backend/clauses.py), judges what comes, and measures:

    python docs/reactions/live.py            all parts of the file, in Python
    python docs/reactions/live.py --why      and what went wrong, case by case

Under a minute, no sound, no model. Numbers about these sentences only: what a real caller says is more colourful, and how it looks no human has judged.
live.mjs plays the same in JavaScript; backend/tests/test_clauses.py holds the two equal.

Parts: `cases`: used to repair the rules. `later`: written before anybody looked at how those do, and not used for repairs. `heard`, `heard_later`: the same two for Hindi and Spanish spoken by voices of Kokoro and heard by Whisper small while the
sound grew; what the ear gets wrong stays in, so not all of them can be right. Hebrew has no voice here, and Hebrew and Spanish in the first two parts come word by word as written. All Hebrew and Spanish is written by the AI and read by nobody.
`talk`: [language, line, what talk() says of it].

A case: `ear`: what the ear guessed: [up to which second it had heard, all words so far, how many characters were sure or null]; `pauses`: [he is silent from, he goes on at, or null: no more words come]; `ends`, `final`: the line is over,
and its words as the last ear read them; `before`: lines before it; `want`: one of these must come from `clear`, when the words stood in the guess for good, until `by`; an attentive look may be there already; `never`;
`no_smile_from`; `off`: what was shown must be taken back by then; `long`: a long neutral talk; `bad_news`: a smile that is not wanted there counts as a wrong smile.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
from uav_backend.clauses import MOODS, RULES, Line  # noqa: E402

FILE = HERE / "cases-live.json"
SEEDS = range(10)
GAP_S = 3.0  # between two lines


def play(case: dict, seed: int) -> list[tuple[float, dict]]:
    """(second of the line at which it was decided, the message). Times of the messages are counted from the beginning of the call; `base` in the case's own line is taken off by `when`."""
    line, t, out = Line(seed, session_id="case", person=case.get("person", "caller")), 1.0, []
    for i, text in enumerate(case.get("before", ())):
        line.begins(i + 1, i + 1, round(t * 16000))
        line.heard(text, None, round((t + 2) * 16000))
        line.ends(round((t + 2.6) * 16000), text)
        t += 2.6 + GAP_S
    n = len(case.get("before", ())) + 1
    line.begins(n, n, round(t * 16000))
    steps = [(g[0], 1, lambda at, g=g: line.heard(g[1], g[2], at)) for g in case["ear"]]
    for a, b in case.get("pauses", ()):
        steps += [(a, 0, line.pause)] + ([(b, 2, line.goes_on)] if b is not None else [])
    steps.append((case["ends"], 3, (lambda at: line.dropped()) if case.get("dropped") else lambda at: line.ends(at, case["final"])))
    for second, _, do in sorted(steps, key=lambda s: s[:2]):
        out += [(second, {**x, "offset_s": round(x["offset_samples"] / 16000 - t, 3)} if "offset_samples" in x else x) for x in do(round((t + second) * 16000))]
    return out


def judge(case: dict, found: list[tuple[float, dict]]) -> dict:
    """What is wrong, the wrong smiles, and how long each wanted reaction took from the moment the words were clear. Below 0: it was there before them, because "but" had announced it."""
    wrong, delays = [], []
    shown = [(x["offset_s"], x["reaction"]) for _, x in found if x["type"] == "reaction"]
    face = []  # the moods with the time at which each goes: by itself, for the next one, or because it was taken back
    for t, x in found:
        if x["type"] == "reaction_off" or x["reaction"] in MOODS:
            at = t if x["type"] == "reaction_off" else x["offset_s"]
            if face and face[-1][2] > at:
                face[-1][2] = at
            if x["type"] == "reaction":
                face.append([at, x["reaction"], at + (x["attack_ms"] + x["hold_ms"] + x["release_ms"] / 2) / 1000])
    good = []
    for w in case.get("want", ()):
        hit = next(((s, r) for s, r in shown if r in w["one_of"] and w["clear"] - .05 <= s <= w["by"]), None)
        if not hit and "warm_smile" not in w["one_of"]:  # it may be on his face already, since "but"
            hit = next(((s, r) for s, r, until in face if r in w["one_of"] and s <= w["clear"] < until), None)
        if hit:
            delays.append(hit[0] - w["clear"])
            good.append(hit)
        else:
            wrong.append(f"nothing of {w['one_of']} at {w['clear']}")
    wrong += [f"{r} at {s}" for s, r in shown if r in case.get("never", ())]
    wrong += [f"smile at {s}, after the trouble" for s, r in shown if r == "warm_smile" and s >= case.get("no_smile_from", 1e9) and r not in case.get("never", ())]
    moods = [(s, r) for s, r in shown if r in MOODS]
    if "off" in case and any(s < case["off"]["clear"] for s, _ in moods) and not any(x["type"] == "reaction_off" and t <= case["off"]["by"] for t, x in found):
        wrong.append("it was not taken back")
    if case.get("dropped") and moods and not any(x["type"] == "reaction_off" for _, x in found):
        wrong.append("the line was dropped and he goes on smiling")
    moved = [(x["offset_s"], x["reaction"], x["intensity"]) for _, x in found if x["type"] == "reaction" and x["reaction"] != "still"]
    repeats = sum(a[1] == b[1] and (a[1] not in MOODS or b[0] - a[0] < (3 if a[2] < .4 and b[2] > a[2] else RULES["limits"]["same_mood_s"])) for a, b in zip(moved, moved[1:]))  # the light look after "but" may come back stronger when it has gone
    if repeats:
        wrong.append("the same twice in a row")
    if case.get("long"):
        if len(moved) > 12 * case["ends"] / 60 + 1:
            wrong.append(f"{len(moved)} reactions in {case['ends']} s")
        if len(moved) == len(shown):
            wrong.append("never still")
    smiles = [(s, r) for s, r in shown if r == "warm_smile" and (s, r) not in good] if case.get("bad_news") else []
    return {"wrong": wrong, "smiles": len(smiles), "delays": delays, "moved": len(moved), "still": len(shown) - len(moved), "repeats": repeats}


def part(x: list[float], p: float) -> float:
    x = sorted(x)
    return x[min(len(x) - 1, int(p * len(x)))] if x else float("nan")


def measure(cases: list[dict], why: bool = False) -> dict:
    one = {"cases": len(cases), "right": 0, "plays": 0, "right_plays": 0, "bad_cases": sum(bool(c.get("bad_news")) for c in cases), "wrong_smiles": 0, "delays": [], "moved": 0, "still": 0, "repeats": 0, "seconds": 0.0,
           "long_moved": 0, "long_seconds": 0.0}
    for c in cases:
        all_ = [judge(c, play(c, seed)) for seed in SEEDS]
        bad = [j for j in all_ if j["wrong"] or j["smiles"]]
        one["right"] += not bad
        one["plays"] += len(all_)
        one["right_plays"] += len(all_) - len(bad)
        one["wrong_smiles"] += sum(j["smiles"] > 0 for j in all_)
        one["seconds"] += c["ends"] * len(all_)
        for k in ("moved", "still", "repeats"):
            one[k] += sum(j[k] for j in all_)
        if c.get("long"):
            one["long_moved"] += sum(j["moved"] for j in all_)
            one["long_seconds"] += c["ends"] * len(all_)
        one["delays"] += [d for j in all_ for d in j["delays"]]
        if why and bad:
            print(f"  {c['id']}: {len(bad)} of {len(all_)}: {bad[0]['wrong'] or 'wrong smile'} | {c['final']}")
    return one


def main() -> int:
    data, why = json.loads(FILE.read_text("utf-8")), "--why" in sys.argv
    for name in [x for x in ("cases", "later", "heard", "heard_later") if data.get(x)]:
        for language in dict.fromkeys(c["lang"] for c in data[name]):
            one = measure([c for c in data[name] if c["lang"] == language])
            print(f"{name}, {language}: {one['right']} of {one['cases']} cases, wrong smiles {one['wrong_smiles']} of {one['bad_cases'] * len(SEEDS)}")
        m = measure(data[name], why and name in ("cases", "heard"))  # the later ones are not for repairing
        d = [x * 1000 for x in m["delays"] if x >= 0]
        print(f"{name}: {m['right']} of {m['cases']} cases right with all {len(SEEDS)} seeds ({m['right_plays']} of {m['plays']} plays)")
        print(f"  wrong smiles: {m['wrong_smiles']} of {m['bad_cases'] * len(SEEDS)} plays with bad news")
        print(f"  from the clear words to the reaction: p50 {part(d, .5):.0f} ms, p95 {part(d, .95):.0f} ms, most {max(d, default=0):.0f} ms; not counted, because the look was there already: {len(m['delays']) - len(d)} of {len(m['delays'])}")
        print(f"  reactions in a minute of speech: {m['moved'] / m['seconds'] * 60:.1f} in all, {m['long_moved'] / max(1, m['long_seconds']) * 60:.1f} in the long talks; still on purpose: {100 * m['still'] / max(1, m['still'] + m['moved']):.0f} %; the same twice in a row: {m['repeats']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
