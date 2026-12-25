"""The eight steps of one avatar and the jobs behind them. All names and texts come from the lists in trainer/data.

A job is small, knows its input, its settings and its memory, and runs the same way on every place (trainer/gpu).
"""
from __future__ import annotations

from ..home import load

STEPS = {"upload": "Upload", "check": "Check", "look": "Look", "movements": "Movements", "voice": "Voice",
         "face": "Face and lips", "teach": "Teach", "publish": "Publish"}
CLIP_TRIES = load("checks")["tries"]["clip"]
AGAIN = 3  # so often a part that I mark is made again

# Estimated seconds on one RTX 5090 until a job is good. From the time table of the plan: a clip needs four tries of 90 seconds,
# and 25 for loading, checking and saving each. Stage 7 measures the real ones.
SECONDS = {"picture": 40, "voice": 60, "pose": 60, "look-addon": 3600, "clip": 4 * (90 + 25), "voice-text": 600,
           "voice-addon": 1500, "voice-test": 300, "lips": 120, "lesson": 300}
MEMORY_GB = {"picture": 8, "voice": 8, "pose": 8, "look-addon": 12, "clip": 8, "voice-text": 8, "voice-addon": 16, "voice-test": 8, "lips": 24, "lesson": 8}


def _job(step: str, item: str, kind: str, name: str, needs=(), inputs=(), **settings) -> dict:
    return {"id": f"{step}.{item}", "step": step, "item": item, "kind": kind, "name": name, "needs": list(needs), "inputs": list(inputs),
            "settings": settings, "seconds": SECONDS[kind], "memory_gb": MEMORY_GB[kind],
            "state": "open", "tries": [], "round": 0, "chosen": 0, "again": 0, "wrong": ""}


def check_jobs(avatar: dict) -> list[dict]:
    """Step 2: the pictures that nobody uploaded, and four voices to choose from."""
    own = {p["id"]: p["file"] for p in avatar["pictures"]}
    voices = load("voice")
    jobs = [_job("check", p["id"], "picture", p["text"], inputs=list(own.values())) for p in load("pictures")["pictures"] if p["id"] not in own]
    for i, v in enumerate(voices["voices"]):
        words = avatar["voice_words"] if i == 0 and avatar["voice_words"] else v["description"].replace("A man", f"A {avatar['look']}")
        jobs.append(_job("check", f"voice_{v['id']}", "voice", v["name"], description=words, say=_named(voices["sample_sentence"], avatar)))
    return jobs


def _named(text: str, avatar: dict) -> str:
    return text.replace("Eitan", avatar["name"] or "your teacher")


def training_jobs(avatar: dict) -> list[dict]:
    """Steps 3 to 7. The twelve movements of the first test come first: they carry a short lesson."""
    moves, faces, poses = load("movements"), load("expressions"), load("poses")
    words = moves["words"][avatar["look"]]
    person = {"person": avatar["look"]}
    pose = {p["id"]: f"look.pose_{p['id']}" for p in poses["poses"]}

    def clip(step: str, m: dict, name: str, start: str, end: str, frames: int, extra: str) -> dict:
        return _job(step, m["id"], "clip", name, needs=dict.fromkeys([pose[start], pose[end]]), text=f"{m['text'].format(**words)} {extra}", first=start,
                    last=end, frames=frames, frames_per_second=moves["frames_per_second"], size=640)

    jobs = [_job("look", "addon", "look-addon", "The look add-on")]
    jobs += [_job("look", f"pose_{p['id']}", "pose", p["name"], text=p["text"].format(**person), background=poses["background"]) for p in poses["poses"]]
    first, count, clips = moves["first_test"], {}, []
    for m in moves["movements"]:
        count[m["group"]] = count.get(m["group"], 0) + 1
        clips.append(clip("movements", m, f"{moves['groups'][m['group']]['name']} {count[m['group']]}", m["from"], m["to"], m["frames"], moves["add_to_every_text"]))
    jobs += sorted(clips, key=lambda j: first.index(j["item"]) if j["item"] in first else len(first))
    jobs += [_job("voice", "text", "voice-text", "Ten minutes of the chosen voice"),
             _job("voice", "addon", "voice-addon", "The voice add-on", needs=["voice.text"]),
             _job("voice", "test", "voice-test", "Twenty test sentences", needs=["voice.addon"])]
    jobs += [clip("face", e, e["name"], "face", "face", 81, faces["add_to_every_text"]) for e in faces["expressions"]]
    jobs.append(_job("face", "lips", "lips", "Lips and voice", needs=["voice.addon", pose["face"]]))
    jobs.append(_job("teach", "lesson", "lesson", "The sample lesson", needs=[j["id"] for j in jobs]))
    return jobs


def jobs_of_part(part: str, item: str, jobs: list[dict]) -> list[dict]:
    """The jobs that make a part again. The first two belong to the first yes, the other six are the parts of the second yes."""
    groups = {m["id"]: m["group"] for m in load("movements")["movements"]}
    belongs = {
        "pictures": lambda j: j["kind"] == "picture",
        "voices": lambda j: j["kind"] == "voice",
        "look": lambda j: j["step"] == "look",
        "movements": lambda j: j["step"] == "movements",
        "expressions": lambda j: j["step"] == "face" and j["kind"] == "clip",
        "voice": lambda j: j["step"] == "voice",
        "writing": lambda j: groups.get(j["item"]) in ("write", "stylus", "back"),
        "questions": lambda j: j["step"] == "teach",
    }[part]
    return [j for j in jobs if belongs(j) and item in ("", j["item"], j["item"].removeprefix("voice_"))]
