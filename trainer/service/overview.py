"""What follows from the photos, the results and my words. It is worked out again whenever an avatar is saved, so it always fits."""
from __future__ import annotations

from ..contract import Avatar, Clip, Part, Photo, Picture, Result, Step, Voice
from ..jobs.plan import wanted
from ..lists import load
from ..names import NOT_YET, OPTIONAL, OTHERS, PARTS, PICTURES, STEPS

MOVEMENTS, EXPRESSIONS, POSES, VOICES = load("movements"), load("expressions"), load("poses"), load("voice")
FACES = "Facial expressions"
GROUP = {m["id"]: m["group"] for m in MOVEMENTS["movements"]}
WRITING = ("write", "stylus", "back")  # these movements are also the part "writing"


def complete(a: Avatar) -> Avatar:
    """Fills in everything that an avatar needs. What is not there yet has the state "missing"."""
    front = best_photo(a, "head_front")
    a.pictures = _pictures(a, front.file if front else "")
    a.voices = _voices(a)
    a.poses = _kept(a.poses, [Result(id=p["id"], name=p["name"]) for p in POSES["poses"]])
    a.movements, a.expressions = _kept(a.movements, _movements()), _kept(a.expressions, _expressions())
    a.others = _kept(a.others, [Result(id=id, name=name) for id, (_, name, _) in OTHERS.items()])
    where = {id(r): f"{name}/{r.id}" for name in ("pictures", "voices", "poses", "movements", "expressions", "others") for r in getattr(a, name)}
    a.parts = [_part(a, part, name, [where[id(r)] for r in of_part(a, part)]) for part, name in PARTS.items()]
    a.steps = [_step(a, id, name, text) for id, (name, text) in STEPS.items()]
    a.face = front.file if front else ""
    a.practice = any(r.practice for r in (*a.pictures, *a.voices, *a.poses, *a.movements, *a.expressions, *a.others))
    made = of_phase(a, "checking" if a.state in ("draft", "checking", "first_yes") or a.before == "checking" else "training")
    a.percent = 100 if a.state == "ready" else 100 * sum(r.state == "done" for r in made) // len(made)
    if a.progress:
        a.progress.percent = a.percent
    return a


def of_phase(a: Avatar, phase: str) -> list[Result]:
    """Everything that this run makes."""
    return [*a.pictures, *a.voices] if phase == "checking" else [*a.poses, *moving(a), *faces(a), *filter(counts, a.others)]


def moving(a: Avatar) -> list[Clip]:
    return [r for r in a.movements if wanted(a, r)]


def faces(a: Avatar) -> list[Clip]:
    return [r for r in a.expressions if wanted(a, r)]


def counts(r: Result) -> bool:
    """What an avatar is ready without counts only once it is there, or is being made."""
    return r.id not in OPTIONAL or r.state in ("done", "running")


def of_part(a: Avatar, part: str) -> list[Result]:
    """What I judge with this part."""
    others = {r.id: r for r in a.others}
    return {"pictures": a.pictures, "voices": a.voices, "look": [*filter(counts, [others["look"]]), *a.poses], "movements": moving(a), "expressions": faces(a),
            "voice": [others[id] for id in ("voice_text", "voice_addon", "voice_test", "lips")], "writing": [m for m in moving(a) if GROUP[m.id] in WRITING],
            "questions": [others["lesson"]]}[part]


def best_photo(a: Avatar, place: str) -> Photo | None:
    """The photo that counts for this place: a good one before a bad one, one that I put there myself before others, then the newest."""
    return max((p for p in a.photos if p.place == place), key=lambda p: (not p.problem, p.by_me, a.photos.index(p)), default=None)


def _pictures(a: Avatar, front: str) -> list[Picture]:
    old, new = {p.id: p for p in a.pictures if not p.by_me}, []
    if a.face and a.face != front:  # they were made from another photo
        for p in old.values():
            p.state = "waiting" if p.tries else "missing"
    for id, name in PICTURES.items():
        if (mine := best_photo(a, id)) and not a.clothes:  # in other clothes also these are made again, from my photos
            new.append(Picture(id=id, name=name, state="done", file=mine.file, by_me=True, problem=mine.problem, checks=mine.checks))
        else:
            new.append(old.get(id) or Picture(id=id, name=name))
    return new


def _voices(a: Avatar) -> list[Voice]:
    new = []
    for i, v in enumerate(VOICES["voices"]):
        about = a.voice_words if i == 0 and a.voice_words else v["description"].replace("A man", f"A {a.look}")
        new.append(Voice(id=v["id"], name=v["name"], about=about, says=VOICES["sample_sentence"].replace("Eitan", a.name or "your teacher")))
    kept = _kept(a.voices, new)
    for voice, wanted in zip(kept, new):
        if voice.about != wanted.about:  # it was made from other words
            voice.about, voice.says, voice.state = wanted.about, wanted.says, "waiting"
    return kept


def _movements() -> list[Clip]:
    count, all_ = {}, []
    for m in MOVEMENTS["movements"]:
        count[m["group"]] = count.get(m["group"], 0) + 1
        group = MOVEMENTS["groups"][m["group"]]["name"]
        all_.append(Clip(id=m["id"], name=f"{group} {count[m['group']]}", group=group, seconds=m["frames"] / MOVEMENTS["frames_per_second"]))
    return all_


def _expressions() -> list[Clip]:
    return [Clip(id=e["id"], name=e["name"], group=FACES, seconds=81 / MOVEMENTS["frames_per_second"]) for e in EXPRESSIONS["expressions"]]


def _kept(old: list, wanted: list) -> list:
    """Everything that is wanted, in this order. What is there or being made already stays."""
    there = {r.id: r for r in old if r.state != "missing"}
    return [there.get(w.id, w) for w in wanted]


def _of_step(a: Avatar, step: str) -> list[Result]:
    others = [r for r in a.others if OTHERS[r.id][0] == step and counts(r)]
    return [*{"check": [*a.pictures, *a.voices], "look": a.poses, "movements": moving(a), "face": faces(a)}.get(step, []), *others]


def _step(a: Avatar, id: str, name: str, text: str) -> Step:
    mine = _of_step(a, id)
    done, total = sum(r.state == "done" for r in mine), len(mine)
    state = "done" if mine and done == total else "running" if any(r.state == "running" for r in mine) else "failed" if any(r.state == "failed" and r.problem != NOT_YET for r in mine) else "waiting"
    if id == "upload":
        done, total = sum(not p.problem for p in a.photos), len(a.photos)
        state = "done" if done and done == total and best_photo(a, "head_front") else "waiting"
    elif id == "publish":
        done, total, state = int(a.state == "ready"), 1, "done" if a.state == "ready" else "waiting"
    return Step(id=id, name=name, text=text, state=state, done=done, total=total)


def _part(a: Avatar, id: str, name: str, made: list[str]) -> Part:
    part = next((p for p in a.parts if p.id == id), None) or Part(id=id, name=name, at="first" if id in ("pictures", "voices") else "second")
    part.made, states = made, {r.state for r in of_part(a, id)}
    part.state = "done" if states == {"done"} else "running" if "running" in states else "waiting"
    return part
