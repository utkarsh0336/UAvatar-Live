"""The numbers of spoken.jsonl, heard.jsonl and who.npz as tables. No model, no card.

    python -m benchmark.voices.manners_table pilot            which way of telling a manner does most and breaks least
    python -m benchmark.voices.manners_table sorry            other words for "sorry": silence, lost words, the voice
    python -m benchmark.voices.manners_table make [way]       words, clock, manner for manner, the same voice; also written to results.json
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

import numpy as np

from .manners import AGAIN, LINES, MAIN, MANNERS, SORRY, WHO, folder, fresh, manner_of, name_of, parts, rows
from .manners_measure import NUMBERS, UNITS, against, best_limit, guessed, middle_and_worst, told_apart

NETS = ("ge2e", "camp")


def numbers() -> dict[str, dict]:
    """Every clip with the seven numbers, the height against the usual one of its voice (the middle of its plain clips)."""
    heard = rows(folder() / "heard.jsonl")
    usual = {w: float(np.median([r["hertz"] for n, r in heard.items() if n.startswith(f"{w}/") and "/plain/" in n and r["hertz"]] or [1])) for w in WHO}
    return {n: r | {"of_usual": against(r, usual[parts(n)[0]])} for n, r in heard.items()}


def cells(all_: dict, manner: str, number: str, told: str, plain: str = "plain", who: tuple = tuple(WHO), lines: tuple = ()) -> list[tuple]:
    """For each voice and each line in this manner: the tries with it and the tries without."""
    lines, out = lines or tuple(x.id for x in LINES if x.manner == manner), []
    for w in who:
        for line in lines:
            a, b = ([r["of_usual"][number] for n, r in all_.items() if parts(n)[:3] == (w, line, way)] for way in (told, plain))
            if a and b:
                out.append((np.array(a, float), np.array(b, float)))
    return out


def likeness(names: list[str] | None = None) -> dict:
    """{clip: {net: {"own": likeness to its own reference, "nearest": the voice that is most like it}}}. The other voices are of the same sex and made in the same way."""
    near = dict(np.load(folder() / "who.npz"))
    voices = {w: near[f"raw/like/{w}.wav"] for w in WHO} | {n[11:-4]: v for n, v in near.items() if n.startswith("raw/others/")}
    men = [v for v in voices if not v.startswith("nancy")]
    out = {}
    for n, v in near.items():
        name = n.removeprefix("raw/").removesuffix(".wav")
        who = name.split("/")[0]
        if name.count("/") != 3 or who not in WHO or names is not None and name not in names:
            continue
        group = men if who != "nancy" else [x for x in voices if x.startswith("nancy")]
        alike = {x: (voices[x] * v).sum(1) for x in group}
        out[name] = {net: {"own": float(alike[who][i]), "other": float(max(a[i] for x, a in alike.items() if x != who)), "nearest": max(group, key=lambda x: alike[x][i])} for i, net in enumerate(NETS)}
    return out


def same_voice(told: str) -> dict:
    """`limit`: where the plain clips of a voice and the clips of the other voices are parted best. Then: how many clips with a manner fall under it."""
    alike, out = fresh(likeness()), {}
    for net in NETS:
        of = lambda way, key="own": np.array([r[net][key] for n, r in alike.items() if parts(n)[2] == way])  # noqa: E731
        plain, other = of("plain"), np.concatenate([of("plain", "other"), of(told, "other")])
        limit, mistakes = best_limit(plain, other)
        out[net] = {"limit": round(limit, 3), "mistakes_at_limit": round(mistakes, 3), "other_voices": round(float(np.median(other)), 3)} | {
            way: {"likeness": round(float(np.median(x)), 3), "lowest": round(float(x.min()), 3), "under_limit": round(float((x < limit).mean()), 3),
                  "nearest_is_own": round(float(np.mean([r[net]["nearest"] == parts(n)[0] for n, r in alike.items() if parts(n)[2] == way])), 3), "of": len(x)}
            for way in ("plain", told, "today") if len(x := of(way))}
        out[net]["worst"] = sorted(((round(r[net]["own"], 3), n) for n, r in alike.items() if parts(n)[2] == told))[:6]
        out[net]["by_manner"] = {m: round(float(np.median([r[net]["own"] for n, r in alike.items() if parts(n)[2] == told and manner_of(parts(n)[1]) == m])), 3) for m in MANNERS
                                 if any(parts(n)[2] == told and manner_of(parts(n)[1]) == m for n in alike)}
    near = {n: v for n, v in np.load(folder() / "who.npz").items()}
    at = lambda who, line, way: [near[k] for s in MAIN if (k := f"raw/{name_of(who, line, way, s)}.wav") in near]  # noqa: E731
    both, usual = [], []  # the same line by the same voice: does the manner move the voice further than chance does between two tries?
    for w in WHO:
        for x in LINES:
            plain, with_it = at(w, x.id, "plain"), at(w, x.id, told)
            usual += [(a * b).sum(1) for i, a in enumerate(plain) for b in plain[:i]]
            both += [(a * b).sum(1) for a in plain for b in with_it]
    if both and usual:
        for i, net in enumerate(NETS):
            out[net]["two_plain_tries"], out[net]["plain_and_told"] = round(float(np.median(np.array(usual)[:, i])), 3), round(float(np.median(np.array(both)[:, i])), 3)
    return out


def words(all_: dict, ways: list[str]) -> dict:
    out = {}
    for way in ways:
        for w in WHO:
            own = {n: r for n, r in all_.items() if parts(n)[0] == w and parts(n)[2] == way and "-" not in parts(n)[1]}
            if own:
                out[f"{w}/{way}"] = {"right": sum(r["right"] for r in own.values()), "of": len(own), "understood": round(float(np.mean([r["understood"] for r in own.values()])), 4),
                                     "wrong": [f"{n}: {r['missing']} {r['names_wrong']} | {r['heard']}" for n, r in own.items() if not r["right"]]}
    return out


def clock(ways: list[str]) -> dict:
    spoken, out = fresh(rows(folder() / "spoken.jsonl")), {}
    for way in ways:
        own = [r for n, r in spoken.items() if parts(n)[2] == way and "problem" not in r]
        if own and "heard" in own[0]:
            out[way] = {k: middle_and_worst([r[k] for r in own]) for k in ("first", "heard", "share", "gap")} | {"memory_gb": max(r["memory_gb"] for r in own), "no_end": sum(r["no_end"] for r in own)}
        elif own:
            out[way] = {"first": middle_and_worst([r["first"] for r in own]), "share": middle_and_worst([r["share"] for r in own]), "first_worst": max(r["first_worst"] for r in own)}
    return out


def by_manner(all_: dict, told: str, plain: str = "plain", prefix: str = "") -> dict:
    out = {}
    for m, x in MANNERS.items():
        lines = (f"{prefix}{m}",) if prefix else ()
        out[m] = {k: told_apart(c) | {"wanted": x.expect.get(k, 0)} for k in NUMBERS if (c := cells(all_, m, k, told, plain, lines=lines))}
    return {m: r for m, r in out.items() if r}


def same_sentence(all_: dict, told: str) -> dict:
    """SAME in every manner against itself in the neutral one, and: do the numbers of a clip tell its manner?"""
    out, dice = {}, np.random.default_rng(1)
    for m, x in MANNERS.items():
        if m == "neutral":
            continue
        cs = {k: [(np.array([r["of_usual"][k] for n, r in all_.items() if parts(n)[:3] == (w, f"same-{m}", told)], float),
                   np.array([r["of_usual"][k] for n, r in all_.items() if parts(n)[:3] == (w, "same-neutral", told)], float)) for w in WHO] for k in NUMBERS}
        out[m] = {k: told_apart(c) | {"wanted": x.expect.get(k, 0)} for k, c in cs.items() if all(len(a) and len(b) for a, b in c)}
    hits, all_guesses, by_chance = 0, 0, []
    told_of = defaultdict(lambda: [0, 0])
    for w in WHO:
        own = {n: r for n, r in all_.items() if parts(n)[0] == w and parts(n)[1].startswith("same-") and parts(n)[2] == told}
        if not own:
            continue
        table, names = np.array([[r["of_usual"][k] for k in NUMBERS] for r in own.values()], float), [manner_of(parts(n)[1]) for n in own]
        back = guessed(table, names)
        hits, all_guesses = hits + sum(a == b for a, b in zip(back, names)), all_guesses + len(names)
        for a, b in zip(back, names):
            told_of[b][0] += a == b
            told_of[b][1] += 1
        by_chance.append([np.mean([a == b for a, b in zip(guessed(table, mixed), mixed)]) for mixed in (list(dice.permutation(names)) for _ in range(40))])
    return {"against_neutral": out, "guessed": {"right": hits, "of": all_guesses, "by_chance": round(float(np.mean(by_chance)), 3) if by_chance else None, "by_manner": {m: f"{a}/{b}" for m, (a, b) in told_of.items()}}}


def show(table: dict) -> None:
    for m, r in table.items():
        line = [f"{k} {v['by']:+.1f} {UNITS[k]} ({v['share']:.0%}{'' if v['chance'] > .05 else '*'}{' wanted ' + ('up' if v['wanted'] > 0 else 'down') if v['wanted'] else ''})" for k, v in r.items()]
        print(f"  {m}: " + ", ".join(line))


def pilot() -> None:
    all_, alike = numbers(), likeness()
    ways = sorted({parts(n)[2] for n in all_ if parts(n)[3] <= 3} - {"kokoro", "today", "small"})
    lines = {"glad": "good", "sorry": "bad", "surprised": "surprise", "explain": "slow"}
    for way in ways:
        own = [n for n in all_ if parts(n)[2] == way and parts(n)[0] in ("jarvis", "nancy") and parts(n)[1] in lines.values() and parts(n)[3] <= 3]
        wanted = []
        for m, line in lines.items():
            for k, sign in MANNERS[m].expect.items():
                if way != "plain" and (c := cells({n: r for n, r in all_.items() if parts(n)[3] <= 3}, m, k, way, who=("jarvis", "nancy"), lines=(line,))):
                    wanted.append((m, k, told_apart(c, 1)["share"] if sign > 0 else 1 - told_apart(c, 1)["share"], told_apart(c, 1)["by"]))
        print(f"{way}: right {sum(all_[n]['right'] for n in own)}/{len(own)}, as wanted {np.mean([x[2] for x in wanted]) if wanted else .5:.0%}, like the voice "
              + ", ".join(f"{net} {np.median([alike[n][net]['own'] for n in own if n in alike]):.3f} lowest {min([alike[n][net]['own'] for n in own if n in alike]):.3f}" for net in NETS))
        print("    " + ", ".join(f"{m} {k} {by:+.1f} {s:.0%}" for m, k, s, by in wanted))
        for n in own:
            if not all_[n]["right"]:
                print("    wrong:", n, all_[n]["missing"], all_[n]["names_wrong"], "|", all_[n]["heard"])


def make(told: str = "words") -> dict:
    all_ = fresh(numbers())
    out = {"words": words(all_, ["kokoro", "plain", told, "today", "small"]), "clock": clock(["kokoro", "plain", told, "today", "small"]), "manner": by_manner(all_, told),
           "teacher_against_today": by_manner({n: r for n, r in all_.items() if n.startswith("teacher/")}, told, "today"), "same_sentence": same_sentence(all_, told), "voice": same_voice(told)}
    (folder() / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), "utf-8")
    print("WORDS"), [print(f"  {k}: {v['right']}/{v['of']} right, {v['understood']:.1%} of the words", *("\n      " + x for x in v["wrong"])) for k, v in out["words"].items()]
    print("CLOCK"), [print(f"  {k}: {v}") for k, v in out["clock"].items()]
    print("MANNER against plain (* less than 5% by chance)"), show(out["manner"])
    print("TEACHER against the lesson of today"), show(out["teacher_against_today"])
    print("ONE SENTENCE, every manner against neutral"), show(out["same_sentence"]["against_neutral"])
    print("  guessed from the numbers:", out["same_sentence"]["guessed"])
    print("VOICE"), [print(f"  {k}: {v}") for k, v in out["voice"].items()]
    return out


def sorry() -> dict:
    """Which words for "sorry" are still to be heard, and keep the words and the voice."""
    all_, alike, out = {n: r for n, r in numbers().items() if parts(n)[3] in AGAIN}, likeness(), {}
    for way in ("plain", *SORRY):
        own = {n: r for n, r in all_.items() if parts(n)[2] == way}
        if not own:
            continue
        near = [[alike[n][net]["own"] for n in own if n in alike] for net in NETS]
        out[way] = {"right": sum(r["right"] for r in own.values()), "of": len(own), "silent": sum(r["loud"] < -50 for r in own.values()), "likeness": [round(float(np.median(x)), 3) for x in near if x], "lowest": [round(min(x), 3) for x in near if x],
                    "wrong": {n: r["heard"] for n, r in own.items() if not r["right"]}} | {"against_plain": {k: told_apart(c) for k in NUMBERS if (c := cells(all_, "sorry", k, way))} if way != "plain" else {}}
        print(way, {k: v for k, v in out[way].items() if k != "against_plain"}), show({"": {k: v | {"wanted": MANNERS["sorry"].expect.get(k, 0)} for k, v in out[way]["against_plain"].items()}})
    return out


if __name__ == "__main__":
    {"pilot": pilot, "sorry": sorry, "make": make}[sys.argv[1]](*sys.argv[2:])
