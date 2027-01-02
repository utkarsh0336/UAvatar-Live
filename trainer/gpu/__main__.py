"""python -m trainer gpu <word>: the rented card of Modal. No key ever appears on the screen or in a log.

    all                  THE ONE COMMAND: every stage in its order, what is done and what is due (trainer/gpu/all_runs.py; docs/GPU-RUNBOOK.md)
    all --next           the one stage that is due: it checks everything, asks for your limit and your yes, and goes on where it stopped
    all --good|--bad|--again|--skip <stage>    your word on a stage
    all --practise       the whole way with a made-up Modal on this PC; nothing is rented

Every word below that starts something at Modal asks for your yes first, each time, and says what it can cost at most. What is left of a limit is no yes.

Single trials, each only inside a limit of its own (limits --step t_<word>=<dollars>); `all --next` starts the same ones. --cost: only the estimate, and beside it the most that it can take:
    call [--who nancy,jarvis,eitan] [--cost] [--again]    the live call as it really is, measured: the face alone, then face, ear and voice at once, 20 tries each (trainer/gpu/call_try.py)
    call --table         its table for docs/STRICT_INTERACTION.md. Only numbers of a real card
    clip [--cost]        one short movement with the real models: the turn to the board
    class [--cost|--practise]    one live class of ten minutes, measured from this PC. Only when it was good can the school give a class a card
    load [2|3|4] [--cost]        so many live classes at the same time, one card each
    beside [--cost|--practise]   the expressive voice on one card beside the face: pictures a second, first sound, memory. Until it fits, the voice stays off
    tongues [he] [ar] [--cost]   the test sentences in Hebrew and Arabic; names the missing ears before anything is paid

The first test (prompt 14), and the keys, limits and books:
    key modal            types in the Modal token (hidden) and keeps it in the key store of the system
    key modal --move     moves it from ~/.modal.toml into the key store, and out of the file only after a call with the stored key has worked
    key proxy            makes the proxy token of the live bridge and keeps it in the key store
    key ssh acecloud|amd makes an SSH key pair: the private half into the key store, the public half shown for the portal (no machine is made)
    modal <words>        Modal's own command, with the key from the key store, only words that look: app list|logs, container list, billing, volume list|ls
    proof                Modal's own lists: nothing runs (ours or else), and the Volumes with what they cost a day
    stop-all             stops every app and container of ours, then the proof
    prove-stop           a container that waits on a quarter core, stopped from here while it runs (practice, a few cents at most)
    ready [job]          before every start: what is missing, each thing by its name, within a minute and without a card. job: button (everything behind the button), pictures, clips,
                         voice, film, lesson, or a step a to f. --here: only what this PC knows, nothing is asked at Modal. --json: for a program
    limits               the owner's limits for the month that runs, asked one after the other: dollars for everything at Modal, for each step, and rupees for one run with the
                         button. They lie only in the private folder. Limits of an earlier month never count
    plan                 seconds and dollars of every step, from today's prices; writes <private>/rented/modal/plan.md
    spent                the ledger of this month beside the bill of Modal, and the Volumes
    fill [ids]           the models into the Volume, without a GPU
    practise [parts]     the way of every step without a GPU, with the stand-ins: clips, measure, live; or speaking (the way of his speaking films), apt, fast (the ways of the two tests)
    step a|b|c|d|e|f     one step of prompt 14 on the card, in its wall; only when nothing runs at Modal; the same step again while it still runs follows it.
                         a [--compiled | --clip-only]: each kind once, very short (--clip-only: its clip again with the rest of its wall, before b); d: --pictures talk_open,ask_1,listen_3 (pictures of the middle, its own wall), --talk (HIS TALK: three talks of a minute, its own wall), --clips wait_1,ask_1 [--changes file.json], then d --clips film: the film again
    step speaking --try  his speaking films (trainer/gpu/speaking.py), booked in d with a wall of its own: the first look, ten pieces. First: fill speaking
    step speaking [--seeds 11,12] [--films s01-close,...] [--cost]    every film of the lesson, or only these; which sentences the near camera sees: trainer/gpu/speaking.py; --cost: only the estimate
    step apt --try [--cost]  the test of AptAvatar (trainer/gpu/speaking.py): the pieces that FlashTalk had, for the judges. Only with a confirmed licence and the owner's wall steps.t_apt_try.
                         First: fill speaking-films, practise apt
    step fast [--again] [--cost]   the test of the faster live face (trainer/gpu/fast.py), only with the owner's wall steps.t_fast. First: practise fast [--again]
    films [film=seed|good|again ...] [--cameras 1|2] [--two]  after fetch speaking-lesson-01, and after this PC has repaired them (steps/speaking_finish.py): the films go into the lesson; --cameras 1: it stays on camera 1; --two: two films at a time, if 4 GB of memory are free
    practise late        the way of the late pass without a GPU
    step late --try --from speaking-try-2  the late pass (trainer/gpu/late.py): finished films once more through the whole Wan 2.2, for teeth, fingers, eyelids, hair and cloth;
                         booked in d with walls of its own. The first look: one film with a seam at three strengths, the near camera at two
    step late --from speaking-lesson-01 [--films a,b] [--sigma 0.55] [--steps 6] [--high 960] [--near 832] [--repaired] [--cost]    every film that the lesson plays, from its beginning;
                         --repaired: films that this PC has repaired (runs/<run>/repaired/<film>/raw.mkv) go up and are taken instead
    late sheet late-<run>  after fetch late-<run>: before and after beside each other, for the eye
    films --late [...]   after fetch late-speaking-lesson-01: the films with the late pass go into the lesson, the others stay as they are
    again reasons.json   every clip in it gets "again" with its reason (the judges'), through the trainer's own word: no longer shown, made again in d
    choose clip=run|old,...  after b (or d) is fetched and judged: the new try of that run goes into the avatar as its next try and is used (the old ones stay)
    judge c good|bad     what the judges said: e begins only after "c good"
    talk [port] [--practice]  the page "Talk with Eitan" for our admin on http://127.0.0.1:8797: price, what is left, one button (step e);
                         --practice: the same way without a card, with the stand-ins
    fetch <run>          everything of a run onto this PC, with a check that every file opens
    home <run>           fetch, and then what was made goes into the avatar as its next try: the voice add-on of step f, its reading, voices, pictures, poses.
                         Clips and expressions are not taken: they are looked at and chosen (choose)
    clean practice|wan|speaking|apt|led|all  deletes what the stand-ins made (after the practice), the whole Wan model (after step d), the model of the speaking films (after
                         they are fetched), AptAvatar (after its test), the model that follows a film, or both Volumes (at the end)
    setup                makes envs/modal

The name of a run holds its day: b-twelve-20270104, and -2 for a second one on that day. `spent` names them all. A run that broke off goes on under its name.
Behind step, practise, fetch, home, choose, again and judge: --avatar <id> for whom it is. Without it: eitan.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import sys
from pathlib import Path

from . import cloud, fast, keys, late, prompt14, speaking


def _say(said) -> None:
    print(keys.hide(json.dumps(said, indent=1, ensure_ascii=False) if not isinstance(said, str) else said), flush=True)


def key(words: list[str]) -> str:
    if words[:1] == ["proxy"]:
        said = cloud.run_app("proxy-token", {}, 120, secret=True)  # its answer holds the secret: it is not shown
        if not said.get("key"):
            raise cloud.Refused(said.get("problem", "Modal made no proxy token."))
        keys.put("modal-proxy-key", said["key"])
        keys.put("modal-proxy-secret", said["secret"])
        return "The proxy token of the live bridge is in the key store."
    if words[:1] == ["ssh"] and words[1:2] in (["acecloud"], ["amd"]):  # the module makes the key; the public half goes into the portal, the private half never leaves the key store
        from . import byhand

        return "The public half, for the portal of " + words[1] + ": " + byhand.make_key(words[1])
    if words[:1] != ["modal"]:
        raise cloud.Refused("key modal | key modal --move | key proxy | key ssh acecloud|amd")
    if "--move" in words:
        return move_from_file()
    keys.put("modal-token-id", getpass.getpass("Token ID (ak-...): "))
    keys.put("modal-token-secret", getpass.getpass("Token secret (as-...): "))
    cloud.apps()
    return "The Modal token is in the key store, and Modal answers with it."


def move_from_file(file: Path | None = None) -> str:
    """The token of ~/.modal.toml into the key store. Out of the file only after `modal app list` and `modal billing summary` have worked with the stored key."""
    import tomllib

    file = file or Path.home() / ".modal.toml"
    if not file.is_file():
        raise cloud.Refused(f"There is no {file}.")
    profiles = tomllib.loads(file.read_text("utf-8"))
    with_token = {name: p for name, p in profiles.items() if isinstance(p, dict) and p.get("token_id")}
    if not with_token:
        cloud.apps()
        return f"{file} holds no token any more; the one in the key store works."
    name = next((n for n, p in with_token.items() if p.get("active")), next(iter(with_token)))
    keys.put("modal-token-id", with_token[name]["token_id"])
    keys.put("modal-token-secret", with_token[name]["token_secret"])
    cloud.apps()
    cloud.bill()
    kept = [line for line in file.read_text("utf-8").splitlines(keepends=True) if not line.strip().startswith(("token_id", "token_secret"))]
    file.write_text("".join(kept), "utf-8")
    if "token_" in file.read_text("utf-8"):
        raise cloud.Refused(f"The token is in the key store, but {file} still holds a part of it: delete it there by hand.")
    return f"The Modal token of the profile '{name}' is in the key store and no longer in {file}. Modal answered with the stored key (app list, billing summary)."


def plan() -> dict:
    """From today's prices: what each step may cost, and what it is expected to cost."""
    r = cloud.rates()
    hourly, small = cloud.per_hour(r, gpu=True), cloud.per_hour(r, gpu=False)
    expected = {  # seconds on the card, with starting and loading; from the measured times of prompts 10 to 12 and the size of the work, not measured on this card yet
        "a": {"what": "back_2 with 9 pictures (the picture model for its middle, the whole video model, the finishing; 0.50 of the wall), then ONE live container: "
                      "the face for half a minute, two answers, a one-sentence film with the turn and the writing, the bridge with one call through the tunnel "
                      "(not compiled; --compiled adds 180 to 300 s and does not fit the wall)", "seconds": 340 + 420},
        "b": {"what": "the twelve clips, 581 pictures made by the model, to_class_1 is to_board_1 backwards; the three middles first with the picture model, "
                      "then the video model loaded once", "seconds": 4000},
        "c": {"what": "ONE run: ten minutes of the live face (compiled), ten answers, the same face, the 20 second film (face, turn, writing), "
                      "the recording of HIS TALK (two minutes, two questions, one interruption)", "seconds": 1100 + 350},
        "d": {"what": "new tries of the clips sent back (eleven after b) in one run, two rounds at most; then the film again whenever one of its clips was made again", "seconds": 2100 + 300},
        "e": {"what": "Talk with Eitan: at most 20 minutes and 4 for starting", "seconds": 1440},
        "f": {"what": "the voice add-on: the training text in his voice, then exactly 100 steps (about six rounds over his sentences); the look add-on waits (no tool runs look.train)", "seconds": 900},
    }
    for s, e in expected.items():
        e |= {"wall": cloud.STEPS[s], "dollars": round(e["seconds"] / 3600 * hourly, 2), "longest_s": min(cloud.seconds_for(cloud.STEPS[s], hourly), cloud.LONGEST * cloud.ESTIMATE[s])}
    said = {"dollars_an_hour_on_the_card": round(hourly, 3), "dollars_an_hour_without_a_card": round(small, 3), "steps": expected,
            "storage_a_day": {"whole_models_140_gib": round(cloud.storage_dollars(140, r, 1), 2), "without_wan_22_gib": round(cloud.storage_dollars(22, r, 1), 2)},
            "month_wall": cloud.MONTH, "practice_wall": cloud.PRACTICE}
    rows = "\n".join(f"| {s} | {e['what']} | {e['seconds']} | {e['dollars']:.2f} | {e['wall']:.2f} | {e['longest_s']} |" for s, e in expected.items())
    book, parts = cloud.ledger(), cloud.bill_parts()
    st, stored = cloud.storage(book, r["storage"]), cloud.stored_dollars(book, r, parts)
    practice = sum(p.get("dollars", 0) for p in book["practice"])
    done = "\n".join(f"| {p.get('began', '')} | {p.get('what', '')} | {p.get('seconds', '')} | {p.get('dollars', 0):.3f} | {p.get('nothing_runs')} |" for p in book["practice"])
    (cloud.folder() / "plan.md").write_text(f"""# Prompt 14 on Modal: seconds and dollars (private, never in git)

From Modal's prices of {cloud.datetime.now():%Y-%m-%d %H:%M}: {hourly:.3f} dollars an hour for one RTX-PRO-6000 with 4 cores and 48 GiB (the most it may take),
{small:.3f} without a card. The wall of the month: {cloud.MONTH:.0f} dollars for everything on Modal; practice without a card at most {cloud.PRACTICE:.2f}.
A step may use {cloud.SHARE:.0%} of its wall for work; the rest pays starting and what the bill shows late. Each step has its wall; what a, b and c leave goes to the next one in the order. e's {cloud.STEPS['e']:.2f} dollars always stay for the owner; f only if its wall is left beyond them.
The order: a, b, fetch, judge and choose from b's tries, then c; d, e and f after c (cloud.in_order).

| Step | What | Seconds (estimate) | Dollars (estimate) | Wall | Longest seconds |
|---|---|---|---|---|---|
{rows}

Stored: all models about {said['storage_a_day']['whole_models_140_gib']} dollars a day, without Wan about {said['storage_a_day']['without_wan_22_gib']}: `python -m trainer gpu clean wan` right after d is fetched.
The Volumes this month: {st['so_far']:.2f} dollars stored until now, {st['to_come']:.2f} still to come until the month ends (nothing is planned to be deleted);
the wall of the month keeps {stored:.2f} for them (0: Modal gives it back).

Worst case, every step at its whole wall (4 cores and 48 GiB as limits, the container ending by its own time limit): a {cloud.STEPS['a']:.2f}, b {cloud.STEPS['b']:.2f}, c {cloud.STEPS['c']:.2f},
then the month cuts: d at most {max(0.0, cloud.MONTH - cloud.STEPS['e'] - stored - practice - book.get('start', 0.0) - cloud.STEPS['a'] - cloud.STEPS['b'] - cloud.STEPS['c']):.2f}, e at most {cloud.STEPS['e']:.2f},
f nothing; with practice {practice:.2f}, the bill before {book.get('start', 0.0):.2f} and the Volumes {stored:.2f}: {cloud.MONTH:.2f} at the most. No step runs twice at once (a lock, and Modal's list before every start).

## Functions without a GPU so far (each one: stopped and proven afterwards)

| Began | What | Seconds of the driver | Dollars (counted high) | Nothing runs afterwards |
|---|---|---|---|---|
{done}

Counted together: {sum(p.get('dollars', 0) for p in book['practice']):.3f} of {cloud.PRACTICE:.2f} dollars for practice. Steps with a GPU so far: {book['steps'] or 'none'}.
""", "utf-8")
    return said


def _typed(what: str) -> bool:
    try:
        return input(f"{what} Type yes: ").strip().lower() == "yes"
    except EOFError:  # nobody is at the keyboard
        return False


def main(words: list[str]) -> int:
    if words[:1] in (["all"], ["talk"]):  # the one asks itself, together with the limit; the other has a button
        return _do(words)
    with cloud.asking(_typed):
        return _do(words)


def _do(words: list[str]) -> int:
    word, rest = (words[0], words[1:]) if words else ("", [])
    if not words or any(w in ("-h", "--help", "help") for w in words[:2]) and word != "modal":  # help never runs a word
        print(__doc__)
        return 0
    try:
        if "--avatar" in rest:  # for whom: everything below asks cloud.who(), also in the container
            at = rest.index("--avatar")
            if not re.fullmatch(r"[a-z0-9-]{1,40}", "".join(rest[at + 1:at + 2])):
                raise cloud.Refused("--avatar needs the id of an avatar on this PC, for example --avatar noa")
            os.environ["TRAINER_WHO"] = rest[at + 1]
            del rest[at:at + 2]
        if word == "key":
            _say(key(rest))
        elif word == "modal":
            if tuple(rest[:2]) not in LOOKING and tuple(rest[:1]) not in LOOKING:
                raise cloud.Refused("Only words that look pass here (" + ", ".join(" ".join(w) for w in LOOKING) + "): every start goes through a step and its wall.")
            _say(cloud.cli(*rest, seconds=600))
        elif word == "prove-stop":
            _say(cloud.prove_stop())
        elif word == "proof":
            said = cloud.proof()
            _say(said)
            return 0 if said["nothing_runs"] else 3
        elif word == "stop-all":
            _say({"stopped": cloud.stop_all(), "proof": cloud.proof()})
        elif word == "all":
            from . import all_runs
            _say(all_runs.main(rest))
        elif word == "call":
            from . import call_try
            who = next((rest[i + 1] for i, w in enumerate(rest[:-1]) if w == "--who"), ",".join(call_try.WHO))
            if set(rest) - {"--who", who, "--cost", "--again", "--table"}:
                raise cloud.Refused("call [--who nancy,jarvis,eitan] [--cost] [--again] [--table]")
            _say(call_try.table() if "--table" in rest else call_try.step(who=tuple(who.split(",")), only_cost="--cost" in rest, again="--again" in rest))
        elif word in ("clip", "class", "load", "beside", "tongues"):
            _say(trial(word, rest))
        elif word == "ready":
            from . import ready
            jobs = [w for w in rest if not w.startswith("--")]
            if set(rest) - {"--here", "--json", *jobs} or len(jobs) > 1:
                raise cloud.Refused("ready [job] [--here] [--json]")
            said = ready.check(jobs[0] if jobs else "button", ask="--here" not in rest)
            _say(said if "--json" in rest else ready.shown(said))
            return 0 if said["may"] else 3
        elif word == "limits":
            from . import ready
            _say(ready.limits(rest))
        elif word == "home" and len(rest) == 1:
            _say(prompt14.home(rest[0]))
        elif word == "plan":
            _say(plan())
        elif word == "spent":
            book = cloud.ledger()
            parts, r = cloud.bill_parts(), cloud.rates()
            _say({"bill_this_month": parts["all"], "of_it_volumes": parts["volumes"], "counted": round(cloud.counted(book), 3),
                  "volumes_this_month_with_what_is_to_come": cloud.stored_dollars(book, r, parts), "storage": cloud.storage(book, r["storage"]),
                  "open": [{"id": e.get("id"), "reserved": e.get("reserved", e.get("dollars")), "began": e.get("began")} for _, e in cloud._open(book)],
                  "reserved_while_open": round(sum(e.get("reserved", e.get("dollars", 0.0)) or 0.0 for _, e in cloud._open(book)), 3),
                  "steps": [{k: s.get(k) for k in ("step", "word", "run", "dollars", "seconds", "nothing_runs", "open")} for s in book["steps"]],  # an open line has no seconds yet
                  "practice": [{k: p.get(k) for k in ("what", "dollars", "seconds", "nothing_runs", "open")} for p in book["practice"]]})
        elif word == "fill":
            _say(prompt14.fill(rest or None))
        elif word == "practise" and rest == ["speaking"]:
            _say(speaking.practise())
        elif word == "step" and rest[:1] == ["speaking"]:
            seeds = next((rest[i + 1] for i, w in enumerate(rest[:-1]) if w == "--seeds"), "11,12")
            only = next((rest[i + 1].split(",") for i, w in enumerate(rest[:-1]) if w == "--films"), [])
            _say(speaking.step(first_look="--try" in rest, seeds=[int(s) for s in seeds.split(",")], only_cost="--cost" in rest, only=only))
        elif word == "practise" and rest == ["apt"]:
            _say(speaking.practise_apt())
        elif word == "step" and rest[:1] == ["apt"]:
            if set(rest[1:]) - {"--try", "--cost"} or "--try" not in rest:  # there is only the test: it makes no film of a lesson
                raise cloud.Refused("step apt --try [--cost]")
            _say(speaking.apt(only_cost="--cost" in rest))
        elif word == "practise" and rest in (["fast"], ["fast", "--again"]):
            _say(fast.practise(second="--again" in rest))
        elif word == "step" and rest[:1] == ["fast"]:
            if set(rest[1:]) - {"--again", "--cost"} or len(rest) != len(set(rest)):
                raise cloud.Refused("step fast [--again] [--cost]")
            _say(fast.step(only_cost="--cost" in rest, second="--again" in rest))
        elif word == "practise" and rest == ["late"]:
            _say(late.practise())
        elif word == "step" and rest[:1] == ["late"]:
            _say(late.step(**late_words(rest[1:])))
        elif word == "late" and rest[:1] == ["sheet"] and len(rest) == 2:
            from . import late_sheet
            _say(late_sheet.sheet(rest[1]))
        elif word == "films" and "--late" in rest:
            _say(late.films([w for w in rest if w != "--late"]))
        elif word == "films":
            _say(speaking.films(rest))
        elif word == "practise":
            _say(prompt14.practise(parts=tuple(rest) or ("clips", "measure", "live")))
        elif word == "step" and rest:
            clips = next((rest[i + 1].split(",") for i, w in enumerate(rest) if w == "--clips"), None)
            changes = next((json.loads(Path(rest[i + 1]).read_text("utf-8")) for i, w in enumerate(rest) if w == "--changes"), None)
            command = rest[rest.index("--record") + 1:] if "--record" in rest else None
            _say(prompt14.step(rest[0], clips=clips, changes=changes, command=command, compiled="--compiled" in rest, clip_only="--clip-only" in rest,
                                     pictures=next((rest[i + 1].split(",") for i, w in enumerate(rest) if w == "--pictures"), None), talk="--talk" in rest))
        elif word == "choose" and rest:
            _say(prompt14.choose(rest))
        elif word == "again" and len(rest) == 1:  # a file {clip: the judges' reason}: each goes back through the trainer's own word on one result
            _say(prompt14.send_back(json.loads(Path(rest[0]).read_text("utf-8"))))
        elif word == "judge" and len(rest) == 2:
            _say(cloud.judge(*rest))
        elif word == "fetch" and rest:
            _say(prompt14.fetch(rest[0]))
        elif word == "clean" and rest:
            _say(clean(rest[0]))
        elif word == "talk":
            from . import talk
            numbers = [w for w in rest if w.isdigit()]
            talk.serve(int(numbers[0]) if numbers else 8797, practice="--practice" in rest)
        elif word == "setup":
            _say(cloud.setup())
        else:
            print(__doc__)
            return 2
    except (cloud.Refused, keys.NoKeyStore) as e:
        print(keys.hide(str(e)), file=sys.stderr)
        return 1
    return 0


def trial(word: str, words: list[str]) -> list[dict] | dict:
    """One trial of step t. Each asks for its own limit in the private file, and starts nothing without it."""
    from . import beside, class_try, trials

    cost, practice, more = "--cost" in words, "--practise" in words, [w for w in words if w not in ("--cost", "--practise")]
    allowed = {"load": ("2", "3", "4"), "tongues": trials.LANGUAGES}.get(word, ())
    if set(more) - set(allowed) or word == "load" and len(more) > 1 or cost and practice or practice and word not in ("class", "beside"):
        raise cloud.Refused(f"{word} is not understood like this. Look: python -m trainer gpu help")
    if practice:
        return (class_try if word == "class" else beside).practise()
    if word == "tongues":
        return trials.tongues(more, only_cost=cost)
    if word == "load":
        return class_try.step(cards=int(more[0]) if more else 2, only_cost=cost)
    return {"clip": trials.clip, "class": class_try.step, "beside": beside.step}[word](only_cost=cost)


def late_words(words: list[str]) -> dict:
    """What stands behind `step late`. A word that is not known is refused: it would cost money for something else than was meant."""
    takes, out, words = {"--from": ("run", str), "--films": ("films", lambda v: v.split(",")), "--sigma": ("sigma", float), "--steps": ("steps", int), "--high": ("high", int), "--near": ("near", int)}, {}, list(words)
    while words:
        w = words.pop(0)
        if w in (alone := {"--try": "first", "--cost": "only_cost", "--repaired": "mended"}):
            out[alone[w]] = True
        elif w in takes and words:
            name, kind = takes[w]
            try:
                out[name] = kind(words.pop(0))
            except ValueError:
                raise cloud.Refused(f"{w} needs a number") from None
        else:
            raise cloud.Refused(f"“{w}” is not understood: step late --from <run> [--try] [--films a,b] [--sigma 0.55] [--steps 6] [--high 960] [--near 832] [--repaired] [--cost]")
    return out


PRACTICE_RUNS = ("practice-clips", "practice-measure", "practice-live")
LOOKING = {("app", "list"), ("app", "logs"), ("container", "list"), ("billing",), ("volume", "list"), ("volume", "ls"), ("--help",)}


def _deleted(*parts: str) -> None:
    """What is no longer stored counts no more for the wall of the month."""
    from datetime import datetime

    book = cloud.ledger()
    for part in parts:
        book.setdefault("deleted", {})[part] = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    cloud._save(book)


def _listing(path: str) -> list[dict]:
    import json

    try:
        return json.loads(cloud.cli("volume", "ls", "uavatar-work", path, "--json", seconds=120) or "[]")
    except (ValueError, cloud.Refused):
        return []


def clean(what: str) -> dict:
    """Stored gigabytes cost every day: the Wan model after step d, everything at the end of December."""
    if what in ("wan", "speaking", "apt", "led"):
        from ..store import MODELS

        model = MODELS[{"wan": "clips-full", "speaking": "speaking", "apt": "speaking-films", "led": "clips-led"}[what]].folder
        cloud.cli("volume", "rm", "-r", "uavatar-models", f"/{model}", seconds=600)
        _deleted(what)
        return {"deleted": f"uavatar-models/{model}"}
    if what == "practice":  # what the stand-ins made is never a clip: it goes when the check is done, here and on Modal
        import shutil

        gone, there = [], {e.get("filename", "").strip("/").removeprefix("runs/") for e in _listing("/runs")}
        mine = {d.name for d in (cloud.folder() / "runs").glob("practice-*")} | {r for r in there if r.startswith("practice-")}
        for run in sorted(set(PRACTICE_RUNS) | mine):  # every practice run: practice-a, practice-e, ... too
            if run in there:
                cloud.cli("volume", "rm", "-r", "uavatar-work", f"/runs/{run}", seconds=600)
                gone.append(f"uavatar-work/runs/{run}")
            here = cloud.folder() / "runs" / run
            if here.is_dir():
                shutil.rmtree(here)
                gone.append(str(here))
        return {"deleted": gone}
    if what == "all":
        for name in ("uavatar-models", "uavatar-work"):
            cloud.cli("volume", "delete", name, "--yes", seconds=600)
        _deleted(*cloud.STORED)
        tokens = cloud.run_app("proxy-delete", {}, 120, lambda _: None)
        for name in ("modal-proxy-key", "modal-proxy-secret"):
            keys.forget(name)
        return {"deleted": ["uavatar-models", "uavatar-work"], "proxy_tokens": tokens}
    raise cloud.Refused("clean practice | clean wan | clean speaking | clean apt | clean led | clean all")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
