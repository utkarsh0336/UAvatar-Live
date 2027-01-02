"""Two small trials of step "t", each inside a limit of its own: one short movement before anything dearer, and the test sentences in Hebrew and Arabic.

    python -m trainer gpu clip [--cost]                one short movement of --avatar with the real models: the turn to the board (CLIP, 33 pictures), made by the whole video model in one
                                                       piece, and the finishing. Inside the limit t_clip. Its avatar has to have its poses already
    python -m trainer gpu tongues [he] [ar] [--cost]   the 20 test sentences of each language in the chosen voice of --avatar, and the ear of that language hears them again.
                                                       Inside the limit t_tongues. Without the ear nothing starts, and it says which model is missing

Whether a movement looks real and a voice sounds like a person of that language, only a person can say: both are fetched and then looked at or listened to.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Callable

from .. import languages
from ..contract import Job
from ..jobs import plan
from ..lists import load
from . import cloud, prompt14
from .speaking import left_of

LANGUAGES = tuple(t.code for t in languages.all_() if t.code != "en")  # every language that no ear and no voice has been tried in
FROM = {"clip": "the same turn, made in two halves, took 3.9 minutes in December (measured); loading the video model 1 to 3 more (from the first clip of a run beside the others), the rest is for the start and was not timed",
        "tongues": "never measured"}
# The turn to the board: a class with one fixed camera needs it most. Not back_2: no such class asks for it, and its December orders were refused. Those of the turn were refused too, so this is another one:
CLIP = "to_board_1"  # in one piece and not in two halves over a made picture (“like on a turntable”, a fist), and not “the head first, then the shoulders” (the head went alone, the body stayed)
TURN = ("{Who} turns to the board on the right in one even movement of the whole body: the head is only a little ahead, and the shoulders, the hips and the feet turn with it from the beginning. Nothing moves before the turn. "
        "While {he} turns, the right hand brings the stylus up to the height of the chest, five clear fingers hold it, and the left hand sinks open to the side.")
SEED = 21  # December had 4, 5 and 11


def expected(word: str) -> dict:
    seconds = cloud.TESTS[word]
    return {"seconds_on_the_card": seconds, "dollars": round((seconds + 90) / 3600 * cloud.per_hour(cloud.rates(), gpu=True), 2), "from": FROM[word]}


def ear_missing(code: str) -> str:
    """"" or the sentence that says which model is not there and what has to be given first. Nothing is loaded here (trainer/voice_models.py ear() does that, and only with a yes)."""
    row = next((x for x in load("languages")["languages"] if x["code"] == code), None)
    if code not in LANGUAGES or not row or not row["ears"]:
        return f"There is no such language here: {', '.join(LANGUAGES)}."
    for ear in row["ears"]:
        what = f"The ear for {row['called']} is missing: {ear['from']}, {ear['gb']} GB, {ear['licence']}"
        if not ear["yes"]:
            return f"{what}. It needs the owner's yes: then \"yes\": true in trainer/data/languages.json."
        if not (ear.get("version") and ear.get("files")):
            return f"{what}. Its version and the checksums of its files have to stand in trainer/data/languages.json, as its page gives them."
    return ""


def turn(a) -> dict:
    """The order of the trial, in the form of a --changes file. After a trial that came to its end the next one (`all --again clip`) has another seed: the same one would be the same film, paid twice."""
    made = sum(cloud.finished(e) for e in cloud.ledger()["steps"] if e.get("step") == "t" and e.get("word") == "clip")
    return {"text": TURN.format(**load("movements")["words"][a.look]), "seed": SEED + made, "settings": {"half_way": False}}


def clip(shown: Callable[[str], None] = print, only_cost: bool = False) -> list[dict]:
    if only_cost:
        return [expected("clip") | cloud.told(expected("clip"), "clip")]
    most = left_of("clip", cloud.ledger(), "t")
    a, folder = prompt14.avatar()
    run = prompt14.named("clip", "t", "clip")
    shown(json.dumps({"run": run} | cloud.told(expected("clip"), "clip", most)))
    prompt14.clip_jobs(a, folder, [CLIP], run, {CLIP: turn(a)})
    prompt14.upload_jobs(run, shown)
    return [cloud.gpu_step("t", "clip", {"run": run}, shown, dollars=most)]


def tongues(codes: list[str] | None = None, shown: Callable[[str], None] = print, only_cost: bool = False) -> list[dict]:
    if only_cost:
        return [expected("tongues") | cloud.told(expected("tongues"), "tongues")]
    codes = codes or list(LANGUAGES)
    for code in codes:  # before anything is asked or paid: a card that only says "not checked" is money for nothing
        if why := ear_missing(code):
            raise cloud.Refused(why)
    most = left_of("tongues", cloud.ledger(), "t")
    a, folder = prompt14.avatar()
    run = prompt14.named("tongues", "t", "tongues")
    shown(json.dumps({"run": run} | cloud.told(expected("tongues"), "tongues", most)))
    prove_jobs(a, folder, codes, run)
    prompt14.upload_jobs(run, shown)
    return [cloud.gpu_step("t", "tongues", {"run": run}, shown, dollars=most)]


def prove_jobs(a, folder: Path, codes: list[str], run: str) -> Path:
    """One job for each language, as the training makes its English one (voice.prove)."""
    voice = next((v.file for v in a.voices if v.id == a.voice and v.file), "")
    if not voice or not (folder / voice).is_file():
        raise cloud.Refused(f"{a.name} has no voice yet: first the four voices, and your choice.")
    addon = next((r.file for r in a.others if r.id == "voice_addon" and r.file and (folder / r.file).is_file()), "")
    root = cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    for n, code in enumerate(codes, 1):
        to = root / f"{n:02d}-voice_test_{code}"
        (to / "in").mkdir(parents=True)
        inputs = {name: f"{name}{Path(file).suffix}" for name, file in (("voice", voice), ("addon", addon)) if file}
        for name, file in (("voice", voice), ("addon", addon)):
            if file:
                shutil.copyfile(folder / file, to / "in" / inputs[name])
        job = Job(id=f"{a.id}.voice.voice_test_{code}.{run}", avatar=a.id, place="modal", kind="voice.prove", step="voice", item=f"voice_test_{code}", name=f"Test sentences, {code}", attempt=1, needs=[],
                  inputs=inputs, settings={"language": code}, memory_gb=80, minutes=round(plan.seconds("voice.prove", "modal") / 60, 2))
        (to / "job.json").write_text(job.model_dump_json(indent=1), "utf-8")
    return root


def checked(run: str, shown: Callable[[str], None] = print) -> tuple[bool | None, str]:
    """A finished run onto this PC, and what its own checks say: (False, the first thing that is wrong), or (None, what a person has to look at). Never a yes: that only a person gives."""
    from ..checks import problem
    from ..contract import JobResult

    came = prompt14.fetch(run, shown)
    if came["do_not_open"]:
        return False, f"{came['do_not_open'][0]} does not open. Fetch it again: python -m trainer gpu fetch {run}"
    done = [d for d in sorted((Path(came["folder"]) / "done").glob("*")) if (d / "result.json").is_file() and ".before-" not in d.name]
    if not done:
        return False, "nothing was finished"
    for d in done:
        result = JobResult.model_validate_json((d / "result.json").read_bytes())
        if why := result.error or problem(result.checks) or ("" if result.files else "it made no file"):
            return False, f"{d.name[3:]}: {why}"
    return None, "; ".join(str(d / "out") for d in done)
