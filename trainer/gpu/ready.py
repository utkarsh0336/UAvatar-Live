"""python -m trainer gpu ready [job] [--avatar <id>] [--here] [--json]: may this job begin on the rented card? Every missing thing by its name, within a minute and without a card.

    ready                the card behind the button: everything that it can make
    ready pictures|clips|voice|film|lesson     only one kind of work
    ready a|b|c|d|e|f    one step of the first test
    ready clip|class|beside|load|tongues     one trial
    --here               only what this PC knows: nothing is asked at Modal

It starts nothing and changes nothing. At Modal it only reads lists: what runs, the bill of the month, and the names and sizes of the files on the Volumes.
Each line is yes, no, or "not known"; only a no holds the work back. What was never measured is called so.
"""
from __future__ import annotations

import ast
import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .. import small_models, store, voice_models
from ..files import write
from ..jobs import plan as planned
from ..settings import REPO, data, no_window, settings
from ..tools import TOOLS
from . import card, cloud, keys

KINDS = {"button": tuple(k for kinds in card.TAKES.values() for k in kinds), "pictures": ("picture.make", "pose.make"), "clips": ("clip.make",),
         "voice": ("voice.make", "voice.read", "voice.train", "voice.prove"), "film": ("face.film",), "lesson": ("lesson.make",)}
STEPS = {"a": ("jobs", "live"), "b": ("jobs",), "c": ("measure",), "d": ("jobs", "measure"), "e": ("live",), "f": ("voices",)}
LIVE = ("live-face", "live-face-ear", "voice", "small", "speech", "answers")  # what the live lesson needs on the Volume
TRIALS = {"call": ("voice",), "clip": (), "class": ("live-face", "live-face-ear"), "load": ("live-face", "live-face-ear"), "beside": ("live-face", "live-face-ear", "voice"),
          "tongues": ("voice", "speech", "ear-he", "ear-ar")}  # the trials of step t (cloud.TESTS), each with a limit of its own; clip: as clip.make; call: VoxCPM2 for Hebrew; its other models lie on the Volume of the calls
# What each kind of work opens: the models of trainer/store.py, and the two sets of small files. The whole video model, because only that one is on the Volume
NEEDS = {"picture.make": ("pictures", "small"), "pose.make": ("pictures", "cutout", "small"), "clip.make": ("clips-full", "pictures", "cutout", "between", "tip", "small"),
         "voice.make": ("voice", "speech"), "voice.read": ("voice", "speech"), "voice.train": ("voice", "speech"), "voice.prove": ("voice", "speech"), "lesson.make": ("voice", "speech"),
         "face.film": ("live-face", "live-face-ear", "voice", "speech")}
FREE = ("apache-2.0", "mit")  # the licences with which a model may be used for money
SAID = {"live-face": "its page says “other”; its note says Apache 2.0 for the part that is used"}  # read by a person, and written down in trainer/store.py
DISK_GB = 10
LIMIT_OF_A_TRIAL = "The limit of this trial"
NOTHING = "Nothing of ours runs at Modal"


@dataclass
class Line:
    what: str
    ok: bool | None  # None: not known, and no reason to wait
    say: str = ""


def images() -> dict[str, set[str]]:
    """The Pythons in each image of modal_app.py, and which function has which image. Read as text: the package of Modal is not in this Python."""
    tree = ast.parse(cloud.APP.read_text("utf-8"))
    pythons, of = {}, {}
    for node in tree.body:
        made = node.value.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.IfExp) else getattr(node, "value", None)  # FAST: as the words of cloud.FASTER build it
        if isinstance(node, ast.Assign) and isinstance(made, ast.Call) and getattr(made.func, "id", "") == "_image":
            pythons[node.targets[0].id] = {a.value for a in made.args}
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            for call in (d for d in node.decorator_list if isinstance(d, ast.Call)):
                if image := next((k.value.id for k in call.keywords if k.arg == "image" and isinstance(k.value, ast.Name)), ""):
                    of[node.name] = image
    return {name: pythons.get(image, set()) for name, image in of.items()}


def pythons_for(kind: str) -> set[str]:
    """What has to be in the image: the Python of every model that this kind of work opens, and the one of the ear."""
    wants = {store.MODELS[m].python for m in NEEDS[kind] if m in store.MODELS and store.MODELS[m].python}
    return wants | ({"voice"} if "speech" in NEEDS[kind] else set())


def right_image(kinds: tuple[str, ...]) -> str:
    """"" or what is missing."""
    have = images()
    for kind in kinds:
        machine = card.machine_for(kind)
        if not machine:
            return f"no function of modal_app.py takes the job {kind}"
        if missing := pythons_for(kind) - have.get(machine, set()):
            return f"the function {machine} does {kind}, but its image has no {', '.join(sorted(missing))}"
    return ""


# --- what this PC knows ---
def here(job: str) -> list[Line]:
    out = []
    try:
        exe = cloud.python()
        has = subprocess.run([exe, "-c", "import importlib.metadata as m; print(m.version('modal'))"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, creationflags=no_window()).stdout.strip()
        wants = next(line.split("==")[1].strip() for line in (REPO / "trainer/requirements-modal.txt").read_text("utf-8").splitlines() if line.startswith("modal=="))
        out.append(Line("Modal's own program", has == wants or not has and None, f"{has or 'its version is not known'}" + ("" if has == wants else f", {wants} was tried here. python -m trainer gpu setup")))
    except (cloud.Refused, OSError, subprocess.SubprocessError) as e:
        out.append(Line("Modal's own program", False, str(e)))
    try:
        there = bool(keys.get("modal-token-id") and keys.get("modal-token-secret"))
        out.append(Line("The key of Modal", there, "in the key store" if there else "missing: python -m trainer gpu key modal"))
        if job in ("a", "e", "call", "class", "load"):
            there = bool(keys.get("modal-proxy-key") and keys.get("modal-proxy-secret"))
            out.append(Line("The key of the live bridge", there, "in the key store" if there else "missing: python -m trainer gpu key proxy"))
    except keys.NoKeyStore as e:
        out.append(Line("The key of Modal", False, str(e)))
    try:
        cloud.of_this_month()
        walls = cloud.walls()
        out.append(Line("The limits in dollars", True, f"given for {walls.get('FOR', cloud.this_month())}"))
        if job in STEPS and job != "d" and not walls["STEPS"].get(job):
            out.append(Line(f"The limit of step {job}", False, "it is 0: python -m trainer gpu limits"))
        if job in TRIALS and not walls["STEPS"].get(f"t_{job}"):
            out.append(Line(LIMIT_OF_A_TRIAL, False, f"none was given: python -m trainer gpu limits --step t_{job}=<dollars>"))
    except cloud.Refused as e:
        out.append(Line("The limits in dollars", False, str(e)))
    if job in KINDS:
        rupees = settings().limits.rupees
        out.append(Line("The limit in rupees for one run", rupees > 0, f"₹{rupees:,.0f} at most, and {settings().limits.run_hours:g} hours" if rupees else "none was given: python -m trainer gpu limits"))
    kinds = KINDS.get(job, ())
    if kinds:
        wrong = right_image(kinds)
        out.append(Line("The right image for each job", not wrong, wrong or "every job has its Python"))
    from .trials import LANGUAGES, ear_missing
    for code in LANGUAGES if job == "tongues" else ():
        missing = ear_missing(code)
        out.append(Line(f"The yes for the ear {code}", not missing, missing or "given"))
    models = needed(job)
    bad = [m for m in models if m in store.MODELS and store.MODELS[m].licence not in FREE and m not in SAID]
    out.append(Line("The licences", not bad, f"not free for this use: {', '.join(bad)}" if bad else "free for this use" + "".join(f"; {m}: {say}" for m, say in SAID.items() if m in models)))
    free = shutil.disk_usage(data()).free / 1e9
    out.append(Line("Room on this PC for the results", free >= DISK_GB, f"{free:.0f} GB are free" + ("" if free >= DISK_GB else f", {DISK_GB} are needed")))
    return out + whose(job)


def needed(job: str) -> tuple[str, ...]:
    if job in KINDS:
        from ..service import leads
        led = ("clips-led",) if "clip.make" in KINDS[job] and leads.in_use() else ()
        return (*dict.fromkeys(m for kind in KINDS[job] for m in NEEDS[kind]), *led)
    if job in TRIALS:
        return NEEDS["clip.make"] if job == "clip" else TRIALS[job]
    clips, voice = NEEDS["clip.make"], NEEDS["voice.train"]
    return tuple(dict.fromkeys(m for word in STEPS[job] for m in {"jobs": clips, "voices": voice}.get(word, LIVE)))


def whose(job: str) -> list[Line]:
    """The avatar: whether its photos may go to a rented card, what is open, and what it is expected to take."""
    from . import prompt14
    from .modal_place import Modal

    if job == "call":  # not an avatar of the trainer: the three of the calls
        from . import call_try

        return [Line(f"The picture of {call_try.WHO[w].name}", None if why else True, why or "it may go to a rented card") for w in call_try.WHO for why in (call_try.consent(w),)] + [
            Line("Expected", None, f"about {cloud.TESTS[job] / 60:.0f} minutes on the card, an estimate; at most {min(cloud.LONGEST * cloud.TESTS[job] / 60, call_try.MOST_MINUTES):.0f}, then it ends by itself")]
    try:
        a, folder = prompt14.avatar()
    except cloud.Refused as e:
        return [Line("The avatar", False, str(e))]
    out = [Line("The avatar", True, f"{a.name}, {'a real person, and the signed form allows it' if a.person == 'real' else 'made by AI'}")]
    if job in STEPS:
        try:
            why = cloud.in_order(cloud._read() or {"steps": [], "practice": []}, job, {"c": "measure", "e": "live", "f": "voices"}.get(job, "jobs"))
        except cloud.Refused as e:
            why = str(e)
        out.append(Line(f"The order of the steps: {job}", not why, why or "it is its turn"))
        seconds = cloud.ESTIMATE[job]
        out.append(Line("Expected", None, f"about {seconds / 60:.0f} minutes on the card, an estimate; at most {cloud.LONGEST * seconds / 60:.0f}, then it ends by itself"))
        return out
    if job in TRIALS:
        seconds = cloud.TESTS[job]
        out.append(Line("Expected", None, f"about {seconds / 60:.0f} minutes on the card" + (", on each of them" if job == "load" else "") + f", an estimate; at most {cloud.LONGEST * seconds / 60:.0f}, then it ends by itself"))
        return out
    phase = "checking" if a.state in ("draft", "checking") or a.before == "checking" and a.state in ("stopped", "failed", "first_yes") else "training"
    open_ = [j for j in planned.plan(a, phase, "modal", failed=True) if j.kind in KINDS[job]]
    if not open_:
        out.append(Line("What is open", None, "nothing of this kind is open now"))
    else:
        from ..jobs import ledger
        e = ledger.estimate(Modal, 1, open_)
        out.append(Line("What is open", True, f"{len(open_)} parts; about {e.seconds / 3600:.1f} hours and ₹{e.inr:,.0f}, an estimate from December's runs for the clips, and not measured for the others"))
        if gone := sorted({f for j in open_ for f in j.inputs.values() if f and not (folder / f).is_file() and not j.needs}):
            out.append(Line("The files that go in", False, f"missing: {', '.join(gone[:4])}"))
    return out


# --- what Modal says ---
def there(job: str, line) -> list[Line]:
    """`line`: modal_place.Line. Every answer is a list that Modal gives for nothing."""
    out = []
    seen = cloud.proof(tries=1, volumes=False)
    mine = cloud.ours_run(seen)
    out.append(Line(NOTHING, not mine, "it still runs: python -m trainer gpu stop-all" if mine else "nothing" + ("" if seen["nothing_runs"] else f"; somebody else does: {', '.join(seen['apps_running'])}")))
    try:
        cloud.of_this_month()
        book = cloud.ledger()
        room = cloud.room(book)
        hour = cloud.per_hour(cloud.rates(), gpu=True)
        out.append(Line("Room in the limit of this month", room > hour * 5 / 60, f"enough for {max(0.0, room) / hour:.1f} hours of the card" if room > 0 else "it is used up"))
    except cloud.Refused as e:
        out.append(Line("Room in the limit of this month", False, str(e)))
    out.append(Line("The credit", None, "Modal tells it only on its page: modal.com/settings/usage. Look there once before the first run"))
    sizes: dict[str, int] = line.do("sizes", {"volume": "models", "path": "/"}, 120).get("sizes", {})
    for model in needed(job):
        out.append(weights(model, sizes, lambda file: line.ask("read", {"volume": "models", "file": file}).get("text", "")))
    if job == "call":
        from . import call_try

        gone = call_try.missing_models()
        out.append(Line("On the Volume of the calls", not gone, f"missing: {', '.join(gone)}. cd backend, then python -m uav_backend.modal_gpu fill --yes" if gone else "the face, the ears and the voice"))
    return out


def weights(model: str, sizes: dict[str, int], read) -> Line:
    """Whether a model lies on the Volume: each file of its own list with its size, in the version and with the licence that stand in trainer/store.py."""
    what, fill = f"On the Volume: {model}", f"python -m trainer gpu fill {model}"
    if model == "small":
        gone = [name for name in small_models.FILES if not sizes.get(name)]
        return Line(what, not gone, f"missing: {', '.join(gone)}. {fill}" if gone else f"{len(small_models.FILES)} small files")
    if model == "speech":
        gone = [name for name in voice_models.FILES if not sizes.get(name)]
        return Line(what, not gone, f"missing: {', '.join(gone)}. {fill}" if gone else f"{len(voice_models.FILES)} files")
    if model.startswith("ear-"):
        folder, wanted = f"whisper-{model.removeprefix('ear-')}", ("config.json", "model.bin", "tokenizer.json")
        gone = [name for name in wanted if not sizes.get(f"{folder}/{name}")]
        return Line(what, not gone, f"missing: {', '.join(gone)}. {fill}" if gone else "there")
    if model == "answers":
        found = any(name.startswith("ollama/manifests/") and "qwen3.5" in name for name in sizes)
        return Line(what, found, "there" if found else f"missing. {fill}")
    m = store.MODELS[model]
    try:
        said = json.loads(read(f"{m.folder}/{store.LIST}") or "{}")
    except ValueError:
        said = {}
    if not said:
        some = sum(size for name, size in sizes.items() if name.startswith(f"{m.folder}/"))
        return Line(what, False, f"{'only a part is there, ' + format(some / 1e9, '.1f') + ' GB' if some else 'missing'}. {fill}")
    if said.get("version") != m.version:
        return Line(what, False, f"another version than the one that was tried. {fill}")
    if said.get("licence") not in (m.licence, None):
        return Line(what, False, f"it was loaded with the licence “{said.get('licence')}”, and trainer/store.py says “{m.licence}”: look at its page first")
    if m.code and not any(name.startswith(f"{m.folder}/code/") for name in sizes):
        return Line(what, False, f"its program is missing. {fill}")
    wrong = [name for name, want in said["files"].items() if sizes.get(f"{m.folder}/{name}") != want["size"]]
    if wrong:
        return Line(what, False, f"{len(wrong)} of {len(said['files'])} files are missing or have another size, for example {wrong[0]}. {fill}")
    return Line(what, True, f"{len(said['files'])} files, {sum(w['size'] for w in said['files'].values()) / 1e9:.1f} GB, each with its size")


def check(job: str = "button", ask: bool = True) -> dict:
    """{"job", "may", "why", "lines", "begin", "at"}. Written beside the ledger too, so that a page can show when it was looked at last."""
    from .modal_place import Away, Line as Wire

    if job not in KINDS and job not in STEPS and job not in TRIALS:
        raise cloud.Refused(f"There is no job “{job}”: {', '.join((*KINDS, *STEPS, *TRIALS))}.")
    lines = here(job)
    if not ask:
        lines.append(Line("What lies at Modal", None, "not asked"))
    elif all(x.ok is not False for x in lines if x.what in ("Modal's own program", "The key of Modal")):
        wire = Wire()
        try:
            lines += there(job, wire)
        except (Away, cloud.Refused, subprocess.TimeoutExpired) as e:
            lines.append(Line("Modal answers", False, keys.hide(str(e))))
        finally:
            wire.close()
    else:
        lines.append(Line("What lies at Modal", False, "it can be asked only with its program and its key"))
    bad = [x for x in lines if x.ok is False]
    begin = f"python -m trainer gpu step {job}" if job in STEPS else f"python -m trainer gpu {job}" if job in TRIALS else "the button “Train” or “Start the check” in the trainer, or the admin's yes in the school"
    said = {"job": job, "may": not bad, "why": f"{bad[0].what}: {bad[0].say}" if bad else "", "begin": begin, "at": f"{datetime.now():%Y-%m-%d %H:%M}", "lines": [asdict(x) for x in lines]}
    write(cloud.folder() / "ready.json", said)
    return said


def shown(said: dict) -> str:
    signs = {True: "yes", False: "NO ", None: "-  "}
    rows = [f"  {signs[x['ok']]}  {x['what']}" + (f": {x['say']}" if x["say"] else "") for x in said["lines"]]
    return "\n".join([*rows, "", f"It may begin, with {said['begin']}." if said["may"] else f"It does not begin. {said['why']}"])


# --- the owner's limits for a month ---
def limits(words: list[str], ask=input) -> str:
    """python -m trainer gpu limits [--month 30 --practice 1 --rupees 500 --step a=1,b=5]: asks for what was not said. Nothing at Modal is asked.
    The old file stays beside the new one. An empty answer keeps the number that stands in the brackets."""
    file = cloud.folder() / "walls.json"
    try:
        old = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        old = {}
    given = {words[i].removeprefix("--"): words[i + 1] for i in range(0, len(words) - 1, 2) if words[i].startswith("--")}
    if len(words) % 2 or set(given) - {"month", "practice", "rupees", "step"}:
        raise cloud.Refused("limits [--month 30] [--practice 1] [--rupees 500] [--step a=1,b=5]")

    def number(name: str, question: str, before: float) -> float:
        said = given[name] if name in given else ask(f"{question} [{before:g}]: ") if not given else ""
        try:
            n = float(said.strip() or before)
            if not 0 <= n < 100000:
                raise ValueError
            return n
        except ValueError:
            raise cloud.Refused(f"“{said}” is not a number. Nothing was changed.") from None

    if given and "month" not in given and old and _month_of() != cloud.this_month():  # one number for a new month would bring back every other limit of the old one
        raise cloud.Refused(f"The limits were given for {_month_of()}. Say what this month may cost first: python -m trainer gpu limits. Nothing was changed.")
    month = number("month", "Dollars for everything at Modal in this month", float(old.get("month", 0)))
    practice = number("practice", "Dollars of it for practice without a card", float(old.get("practice", min(1.0, month))))
    steps = {s: float(old.get("steps", {}).get(s, 0)) for s in cloud.ESTIMATE} | {k: v for k, v in old.get("steps", {}).items() if k not in cloud.ESTIMATE}
    for pair in filter(None, given.get("step", "").split(",")):
        name, _, value = pair.partition("=")
        try:
            steps[name.strip()] = float(value)
        except ValueError:
            raise cloud.Refused(f"“{pair}” is not understood: --step a=1,b=5. Nothing was changed.") from None
    rupees = number("rupees", "Rupees that one run with the button may cost at most", settings().limits.rupees)
    if old:
        write(file.with_name(f"walls-{old.get('for') or 'before'}-{datetime.now():%Y%m%d-%H%M%S}.json"), old)
    write(file, old | {"for": cloud.this_month(), "month": month, "practice": practice, "steps": steps})
    cloud.walls()
    _rupees(rupees)
    return f"The limits hold for {cloud.this_month()}: {month:g} dollars for everything at Modal, ₹{rupees:,.0f} for one run with the button. They lie only in the private folder. A limit starts nothing: each start asks for your yes."


def _month_of() -> str:
    """For which month the limits hold; one that cannot be read holds for none."""
    try:
        return cloud.walls()["FOR"]
    except cloud.Refused:
        return "another month"


def _rupees(most: float) -> None:
    """Into trainer.toml, and nothing else in it is touched."""
    file = data() / "trainer.toml"
    lines = file.read_text("utf-8-sig").splitlines() if file.is_file() else []
    at = next((n for n, line in enumerate(lines) if line.strip() == "[limits]"), None)
    new = f"rupees = {most:g}"
    if at is None:
        lines += ["", "[limits]", new] if lines else ["[limits]", new]
    else:
        end = next((n for n in range(at + 1, len(lines)) if lines[n].strip().startswith("[")), len(lines))
        here_ = next((n for n in range(at + 1, end) if lines[n].split("=")[0].strip() == "rupees"), None)
        lines[at + 1:at + 1] = [new] if here_ is None else []
        if here_ is not None:
            lines[here_] = new
    write(file, ("\n".join(lines).strip() + "\n").encode())
    settings()
