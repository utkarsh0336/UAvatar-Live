"""python -m trainer gpu all: everything that needs the rented card, in its order, as one command.

    all                          the stages: which are done, which one is due, how long each takes, what it needs, and what only a person can do. Nothing is asked at Modal
    all --next                   the one stage that is due. Before anything that costs: everything is checked, you type a limit for this stage, and then yes. A stage that broke off goes
                                 on where it stopped; what is finished is not paid again
    all --good <stage>           your word after looking: the next stage may come
    all --bad <stage> "why"      it stays closed, and nothing dearer begins
    all --again <stage>          once more, inside a limit that you type again
    all --skip <stage>           not now (only the stages that the first teacher does not need)
    all --practise               the whole way on this PC with a made-up Modal and stand-ins: nothing is rented. It proves the way, never the quality

Behind it: --avatar <id>, for whom it is. The cheapest proofs come first; the training only after both of them were good. Nothing begins by itself, also not when there is credit.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from ..contract import Avatar
from ..files import write
from ..jobs import plan as planned
from ..settings import settings
from . import cloud, keys, ready


@dataclass(frozen=True)
class Stage:
    id: str
    name: str
    kind: str  # "free", "fill" (Modal without a card), "card" (a trial with its own limit in dollars), "button" (the limit in rupees), "you"
    minutes: str  # for "card": the estimate. What it can take at most stands beside it, from longest()
    needs: str = ""
    then: str = ""  # what only a person can do
    later: bool = False  # not needed for the first teacher: it can be left out


STAGES = (
    Stage("setup", "Modal's own program on this PC", "free", "about 2, not measured", "one download from PyPI: modal and what it needs, Apache 2.0"),
    Stage("key", "The key of Modal, and the key of the live bridge", "you", "5", "", "python -m trainer gpu key modal, then python -m trainer gpu key proxy"),
    Stage("limits", "Your limits for this month", "you", "1", "", "python -m trainer gpu limits"),
    Stage("call", "The live call of Nancy, Jarvis and Eitan, measured, also in Spanish, Hindi and Hebrew, and the ears side by side", "card", "46 (56 when the face compiles again)", "a signed consent for Nancy's picture; without it she is left out", "", True),
    Stage("models", "The models on the Volume", "fill", "0 when they lie there; up to 180 for all of them, estimated", "a machine without a card, inside the limit for practice"),
    Stage("clip", "One short movement: the turn to the board", "card", "10 (the same turn alone took 3.9 in December)", "an avatar with its poses", "look at the film: do head and body turn together, hands, stylus, face, clothes. Then --good clip or --bad clip"),
    Stage("class", "One live class of ten minutes", "card", "23 (9.3 of them for compiling, measured; only the first time)", "an avatar with its sample lesson"),
    Stage("pictures", "The button, first part: the missing pictures and four voices", "button", "not measured", "the trainer is open (python -m trainer)",
          "on its page: look at the pictures, listen to the four voices, choose one, “Take this voice”"),
    Stage("train", "The button, second part: poses, movements, voice, lips, sample lesson", "button", "120 to 480 for what a class needs, calculated from the clips of December; the rest was not measured",
          "both proofs were good, and a voice was chosen", "on its page: every movement good or again, with a reason. Then your second yes: he is ready"),
    Stage("lesson", "The first real lesson with a card", "you", "45", "the school is open (python -m school)",
          "in the school: Teaching machines, place Modal, your limits; then a lesson as usual. Afterwards --good lesson or --bad lesson"),
    Stage("beside", "An expressive voice on the card beside the face: does it fit", "card", "19", "", "", True),
    Stage("load", "Two live classes at the same time", "card", "23 on each of two cards", "", "", True),
    Stage("tongues", "The test sentences in Hebrew and Arabic", "card", "15, never measured", "two models that need your yes: the ears for Hebrew and Arabic",
          "a person of each language listens. Then --good tongues or --bad tongues", True),
)
OF = {s.id: s for s in STAGES}
OF_THE_CARD = ("setup", "call", "models", "clip", "class", "beside", "load")  # proofs about the card: they count for every avatar
BEFORE_TRAINING = ("clip", "class")  # without these the dear part does not begin
SIGNS = {"done": "done ", "due": "NEXT ", "you": "YOU  ", "bad": "STOP ", "off": "off  ", "": "     "}


# --- what is done: from the book, the papers of the runs and the avatar. A small file keeps only the words of a person ---
def _words() -> dict:
    """{avatar or "card": {stage: {...}}}"""
    try:
        return json.loads((cloud.folder() / "all.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _of(stage: str) -> str:
    return "card" if stage in OF_THE_CARD else cloud.who()


def _word(stage: str) -> dict:
    return _words().get(_of(stage), {}).get(stage, {})


def _keep(stage: str, **said) -> None:
    words = _words()
    here = words.setdefault(_of(stage), {})
    here[stage] = {k: v for k, v in (here.get(stage, {}) | said | {"at": f"{datetime.now():%Y-%m-%d %H:%M}"}).items() if v is not None}
    write(cloud.folder() / "all.json", words)


def _last(word: str) -> dict:
    """The newest line of this trial in the book. Those of the card are of whatever avatar, the others of this one."""
    book = cloud._read()  # noqa: SLF001 - only read: it opens no new month
    return next((e for e in reversed(book.get("steps", [])) if e.get("step") == "t" and e.get("word") == word and (word in OF_THE_CARD or e.get("who", "eitan") == cloud.who())), {})


def _paper(name: str) -> dict:
    try:
        return json.loads((cloud.folder() / name).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _avatar() -> Avatar | None:
    from . import prompt14

    try:
        return prompt14.avatar()[0]
    except cloud.Refused:
        return None


def state(s: Stage) -> tuple[str, str]:
    """("done" | "due" | "you" | "bad" | "off", a sentence). "you": a person has to do something before it goes on."""
    said = _word(s.id)
    if said.get("skip"):
        return "off", f"left out on {said['at']}"
    if said.get("word") == "good":
        return "done", f"your word, {said['at']}"
    if said.get("word") == "bad":
        return "bad", said.get("why") or "You said: bad."
    return LOOKS[s.id](said)


def _setup(said: dict) -> tuple[str, str]:
    try:
        cloud.python()
        return "done", ""
    except cloud.Refused as e:
        return "due", str(e)


def _key(said: dict) -> tuple[str, str]:
    try:
        gone = [words for words, names in (("python -m trainer gpu key modal", ("modal-token-id", "modal-token-secret")), ("python -m trainer gpu key proxy", ("modal-proxy-key", "modal-proxy-secret")))
                if not all(keys.get(n) for n in names)]
    except keys.NoKeyStore as e:
        return "bad", str(e)
    return ("you", ", then ".join(gone)) if gone else ("done", "")


def _limits(said: dict) -> tuple[str, str]:
    try:
        cloud.of_this_month()
    except cloud.Refused as e:
        return "you", str(e)
    return ("done", f"for {cloud.this_month()}") if cloud.walls()["MONTH"] > 0 and settings().limits.rupees > 0 else ("you", "a limit is still 0: python -m trainer gpu limits")


def _models(said: dict) -> tuple[str, str]:
    """Every trial looks again before it starts, so the word of the last look is enough here."""
    return ("done", f"all there, {said['at']}") if said.get("there") == list(_wanted()) else ("due", "")


def _looked_at(word: str, how: str) -> Callable[[dict], tuple[str, str]]:
    """A trial whose result a person has to look at or listen to."""
    def look(said: dict) -> tuple[str, str]:
        line = _last(word)
        if not line or said.get("again") == line.get("id"):
            return "due", ""
        if line.get("open") or not cloud.finished(line):
            return "due", "It broke off: it goes on, and what is finished is not paid again."
        if said.get("run") != line["run"]:
            return "due", "It is finished at Modal. It comes onto this PC now, and that is free."
        return ("bad", said["wrong"]) if said.get("wrong") else ("you", f"{how} {said.get('look', line['run'])}. Then: all --good {word}, or all --bad {word} \"why\"")
    return look


def _measured(word: str, paper: str, good: str) -> Callable[[dict], tuple[str, str]]:
    """A trial that measures itself: its paper says whether it was good."""
    def look(said: dict) -> tuple[str, str]:
        line = _last(word)
        found = _paper(paper) if paper else (line.get("verdict") or {})
        if line.get("open"):
            return "due", "It still runs, or this PC lost it: it is followed to its end, and not started a second time."
        if not line or said.get("again") == line.get("id"):
            return "due", ""
        if not found or paper and found.get("run") not in (None, line.get("run")):
            return "due", "Its measuring was lost, so it is measured again."
        if found.get(good) is None:
            return ("done", "practice") if keys.made_up() else ("due", "Only practice so far.")
        return ("done" if found[good] else "bad"), str(found.get("why", ""))
    return look


def _call(said: dict) -> tuple[str, str]:
    """Its numbers stand in a table. A target that was missed is work for the call, and no reason to keep the teacher waiting."""
    line = _last("call")
    if line.get("open"):
        return "due", "It still runs, or this PC lost it: it is followed to its end, and not started a second time."
    if not line or said.get("again") == line.get("id"):
        return "due", ""
    good = (line.get("verdict") or {}).get("good")
    if good or good is None and keys.made_up() and line.get("verdict"):
        return "done", "the table: python -m trainer gpu call --table" if good else "practice"
    return "due", f"Only what is missing is measured. {(line.get('verdict') or {}).get('why', '')}".strip()


def _pictures(said: dict) -> tuple[str, str]:
    a = _avatar()
    if a is None:
        return "you", "this avatar is not on this PC: --avatar <id>"
    if a.yes.first and not planned.plan(a, "checking", "modal", failed=True):
        return "done", "the pictures are there and a voice is chosen"
    return _run_of(a, "checking")


def _train(said: dict) -> tuple[str, str]:
    a = _avatar()
    if a is None or not a.yes.first:
        return "you", "first a voice has to be chosen"
    if a.state == "ready" and not planned.plan(a, "training", "modal", failed=True):
        return "done", "he is ready"
    return _run_of(a, "training")


def _run_of(a: Avatar, phase: str) -> tuple[str, str]:
    if a.state in ("checking", "training"):
        return "due", f"It runs: {a.percent} %. It is only followed."
    if a.state in ("stopped", "failed"):
        return "due", f"It stopped. {a.problem.say if a.problem else ''} It goes on inside the limit that you type."
    return ("due", "") if planned.plan(a, phase, "modal", failed=True) else ("you", OF["pictures" if phase == "checking" else "train"].then)


LOOKS: dict[str, Callable[[dict], tuple[str, str]]] = {
    "setup": _setup, "key": _key, "limits": _limits, "call": _call, "models": _models, "clip": _looked_at("clip", "look at the film in"), "class": _measured("class", "class-trial.json", "good"),
    "pictures": _pictures, "train": _train, "lesson": lambda said: ("you", OF["lesson"].then), "beside": _measured("beside", "voice-beside.json", "fits"), "load": _measured("load", "", "good"),
    "tongues": _looked_at("tongues", "listen to the sentences in")}


def _wanted() -> tuple[str, ...]:
    return tuple(dict.fromkeys((*ready.needed("button"), *ready.needed("class"), "answers")))


def table() -> list[dict]:
    """Every stage with its state. Only the first one that is not done is due; what comes behind it waits."""
    rows, found = [], False
    for s in STAGES:
        where, say = state(s)
        now = where in ("done", "off") or not found
        rows.append({"id": s.id, "name": s.name, "state": where if now else "", "say": say if now else "", "minutes": s.minutes, "needs": s.needs, "then": s.then, "kind": s.kind, "later": s.later})
        found = found or where not in ("done", "off")
    return rows


def longest(stage: str) -> float:
    """Minutes after which a trial ends by itself, whatever the limit in dollars allows."""
    from .call_try import MOST_MINUTES

    return min(cloud.LONGEST * cloud.TESTS[stage] / 60, MOST_MINUTES if stage == "call" else 1e6)


def due() -> dict | None:
    return next((r for r in table() if r["state"] not in ("done", "off")), None)


def shown(rows: list[dict]) -> str:
    paid = {"card": "the card; a limit in dollars and your yes", "button": "the card; a limit in rupees and your yes", "fill": "a machine without a card; your yes", "free": "free", "you": "you do it"}
    out = [f"For {cloud.who()}. Nothing was asked at Modal and nothing was started.", ""]
    for n, r in enumerate(rows, 1):
        time_ = f"estimate: {r['minutes']} min; at most: {longest(r['id']):.0f} min, then it ends by itself" if r["kind"] == "card" else f"{r['minutes']} min"
        out += [f"{SIGNS[r['state']]} {n:2}. {r['id']:9} {r['name']}" + (" (can be left out)" if r["later"] else ""), f"           {time_}; {paid[r['kind']]}"]
        out += [f"           needs: {r['needs']}"] if r["needs"] and r["state"] not in ("done", "off") else []
        out += [f"           {'' if r['state'] == 'done' else 'now: '}{r['say']}"] if r["say"] else []
        out += [f"           then you: {r['then']}"] if r["then"] and r["state"] in ("due", "") and r["kind"] != "you" else []
    one = next((r for r in rows if r["state"] not in ("done", "off")), None)
    last = "Everything is done." if one is None else f"It stopped at “{one['name']}”: {one['say']} Nothing dearer begins. Once more: all --again {one['id']}" if one["state"] == "bad" \
        else f"Your turn: {one['say'] or one['then']}" if one["state"] == "you" else f"The next one: python -m trainer gpu all --next   ({one['name']})"
    return "\n".join([*out, "", last, "How good he looks and sounds nobody can promise: in December the judges refused all nine speaking films."])


# --- a person's words ---
def word(what: str, stage: str, why: str = "") -> str:
    if stage not in OF:
        raise cloud.Refused(f"There is no stage “{stage}”: {', '.join(OF)}.")
    s, judged = OF[stage], ("clip", "tongues", "lesson")
    if what == "skip":
        if not s.later:
            raise cloud.Refused(f"“{s.name}” cannot be left out: what comes after it rests on it. Only {', '.join(x.id for x in STAGES if x.later)}.")
        _keep(stage, skip=True)
        return f"“{s.name}” is left out. It comes back with: all --again {stage}"
    if what == "again":
        _keep(stage, skip=None, word=None, why=None, wrong=None, run=None, look=None, there=None, again=_last(stage).get("id"))
        return f"“{s.name}” is open again. It costs again, and its limit is typed again."
    if stage not in judged:
        raise cloud.Refused(f"“{s.name}” is measured, or judged on the page of the trainer. Only {', '.join(judged)} wait for your word here.")
    where, now = LOOKS[stage](_word(stage))
    if stage != "lesson" and where == "due":
        raise cloud.Refused(f"There is nothing of “{s.name}” to judge yet.")
    if what == "good" and where == "bad":
        raise cloud.Refused(f"Its own check said no: {now} Once more: all --again {stage}")
    if what == "good" and (first := next((r for r in table() if r["state"] not in ("done", "off") and r["id"] != stage), None)) and list(OF).index(first["id"]) < list(OF).index(stage):
        raise cloud.Refused(f"First comes “{first['name']}”.")
    _keep(stage, word=what, why=why or None)
    return f"“{s.name}”: {what}." + ("" if what == "good" else f" Nothing dearer begins. Once more: all --again {stage}")


# --- the next stage ---
def forward(say: Callable[[str], None] = print, ask: Callable[[str], str] = input) -> dict:
    """Does the one stage that is due. Only one at a time: cloud.one_at_a_time and the service of the trainer hold that, and a second start is told so."""
    row = due()
    if row is None:
        return {"stage": "", "end": "done", "say": "everything is done"}
    s = OF[row["id"]]
    if row["state"] == "bad":
        raise cloud.Refused(f"It stopped at “{s.name}”: {row['say']} Nothing dearer begins. Once more: python -m trainer gpu all --again {s.id}")
    if row["state"] == "you":
        raise cloud.Refused(f"Your turn, “{s.name}”: {row['say'] or s.then}")
    say(f"{s.name}. " + (f"Estimate, in minutes of the card: {s.minutes}; at most: {longest(s.id):.0f}." if s.kind == "card" else f"{s.minutes} minutes.") + (f" {row['say']}" if row["say"] else ""))
    if s.id == "setup":
        _yes(ask, f"{s.needs}. Load it? Type yes: ")
        say(str(cloud.setup()))
    elif s.id == "models":
        _fill(say, ask)
    elif s.kind == "card":
        _card(s, say, ask)
    else:
        _button(s, say, ask)
    where, now = state(s)
    return {"stage": s.id, "end": where, "say": now}


def _yes(ask: Callable[[str], str], question: str) -> None:
    if ask(question).strip().lower() != "yes":
        raise cloud.Refused("There was no yes. Nothing was started.")


def _number(ask: Callable[[str], str], question: str) -> float:
    said = ask(question).strip()
    try:
        n = float(said)
        if not 0 < n < 100000:
            raise ValueError
        return n
    except ValueError:
        raise cloud.Refused(f"“{said}” is not a limit. Nothing was started.") from None


def _may(job: str, but: str = "") -> None:
    """Everything that `ready` knows, also what Modal says (lists, for nothing). `but`: the line that is typed only afterwards."""
    for wait in (1, 4, 10, 15, 30, 0):  # the card of the stage before may still be ending: that is no fault, and a minute is enough for it
        bad = [x for x in ready.check(job)["lines"] if x["ok"] is False and x["what"] != but]
        if [x["what"] for x in bad] != [ready.NOTHING] or not wait:
            break
        time.sleep(wait)
    if bad:
        raise cloud.Refused("It does not begin yet:\n" + "\n".join(f"  {x['what']}: {x['say']}" for x in bad))


def _fill(say, ask) -> None:
    """Only what is missing. Modal is asked for the names and sizes, which is free."""
    from . import prompt14
    from .modal_place import Away, Line

    wanted, wire = _wanted(), Line()
    try:
        sizes = wire.do("sizes", {"volume": "models", "path": "/"}, 120).get("sizes", {})
        looked = [(m, ready.weights(m, sizes, lambda file: wire.ask("read", {"volume": "models", "file": file}).get("text", ""))) for m in wanted]
    except Away as e:
        raise cloud.Refused(f"Modal does not answer: {keys.hide(str(e))}. Nothing was started.") from None
    finally:
        wire.close()
    if gone := [m for m, line in looked if line.ok is False]:
        for m, line in looked:
            if line.ok is False:
                say(f"  {m}: {line.say}")
        _yes(ask, f"{len(gone)} sets of models are missing. Loading them costs a little, and what is stored costs every day. Load them? Type yes: ")
        end = prompt14.fill(gone, say)
        if (why := why_of(end, "")) or end.get("lost"):
            raise cloud.Refused(f"The loading broke off: {why or end['lost']}. The same command again goes on: what is complete is not loaded again.")
    _keep("models", there=list(wanted))


def _card(s: Stage, say, ask) -> None:
    from . import beside, call_try, class_try, trials

    line, said = _last(s.id), _word(s.id)
    if line.get("open"):  # its program was lost. If it has ended since, what begins now is new and needs a new yes
        cloud.settle("t", s.id)
        line = _last(s.id)
    looked_at = s.id in ("clip", "tongues")
    if looked_at and line and cloud.finished(line) and said.get("again") != line.get("id"):  # paid and finished: only brought home
        return _home(s.id, line["run"], say)
    if not line.get("open"):  # a run that still goes is only followed: it has its limit already
        _may(s.id, ready.LIMIT_OF_A_TRIAL)
        used = sum(e.get("dollars") or 0.0 for e in cloud.ledger()["steps"] if e.get("step") == "t" and e.get("word") == s.id)
        people = tuple(w for w in call_try.WHO if not call_try.consent(w))
        if s.id == "call" and (out := [w for w in call_try.WHO if w not in people]):
            say(f"Left out: {call_try.consent(out[0])}")
        cost = {"call": lambda: call_try.expected(people), "class": class_try.expected, "load": lambda: class_try.expected(cards=2), "beside": beside.expected}.get(s.id, lambda: trials.expected(s.id))()
        hour = cloud.per_hour(cloud.rates(), gpu=True) * cost.get("cards", 1)
        cap = longest(s.id) / 60 * hour / cloud.SHARE
        told = cloud.told(cost, s.id, cap)
        say(f"Estimate: {told['estimate']}.")
        say(f"At most: {told['at_most']}. With a smaller limit it ends earlier." + (f" {used:.2f} dollars went into it this month already, and your limit counts them too." if used else ""))
        most = _number(ask, "Your limit for this stage in dollars, all its tries of this month together: ")
        if most < used + 0.01:
            raise cloud.Refused(f"{used:.2f} dollars are used already, so this limit leaves nothing. Nothing was started.")
        if s.id == "call":
            say("With your yes this goes to Modal first, where it stays: the picture of Eitan, made by AI, and our own copies of the small ears (about 1 GB), if they are not there yet. The software is put together there too. Then the card.")
        if s.id in ("class", "load"):
            say("With your yes the software of this run is put together at Modal first, without a card. When it lies there already, that takes seconds, else perhaps 15 minutes. Then the card, and its time begins.")
        seconds, dollars = cloud.longest("t", s.id, min(most - used, cap), hour)
        _yes(ask, f"At most {dollars:.2f} dollars and {seconds / 60:.0f} minutes, then it ends by itself. Only an estimate: {cost['dollars']:.2f} dollars and {cost['seconds_on_the_card'] / 60:.0f} minutes. The card starts now. Type yes: ")
        ready.limits(["--step", f"t_{s.id}={most:g}"])
    done = {"call": lambda shown: call_try.step(shown, tuple(w for w in call_try.WHO if not call_try.consent(w)), again=bool(said.get("again"))), "clip": trials.clip, "tongues": lambda shown: trials.tongues(None, shown), "class": class_try.step, "load": lambda shown: class_try.step(shown, 2), "beside": beside.step}[s.id](say)
    line = _last(s.id)
    if not looked_at and (now := state(s))[0] == "due":
        raise cloud.Refused(f"“{s.name}” did not come to its end. {now[1]} {why_of(done[-1], '')}".strip().rstrip(".") + ". The card is given back. The same command begins again, inside a limit that you type again.")
    if looked_at:
        if not cloud.finished(line):
            raise cloud.Refused(f"It broke off: {why_of(done[-1])}. The same command again goes on, and what is finished is not paid again.")
        _home(s.id, line["run"], say)


def why_of(entry: dict, otherwise: str = "it was not finished") -> str:
    """In one sentence, why a run did not come to its end."""
    answer = entry.get("answer") or {}
    said = answer.get("result")
    return str(answer.get("problem") or entry.get("lost") or (next((v for job, v in said.items() if not str(v).startswith("done") and not job.endswith(" middle")), "") if isinstance(said, dict) else "") or otherwise).rstrip(".")


def _home(stage: str, run: str, say) -> None:
    from . import trials

    good, why = trials.checked(run, say)
    _keep(stage, run=run, wrong=why if good is False else None, look=why if good is None else None)


# --- the button, through the service of the trainer as its page does it ---
def _service(method: str, path: str, body: dict | None = None, form: dict | None = None) -> dict:
    from urllib.parse import urlencode

    data, kind = (json.dumps(body).encode(), "application/json") if body is not None else (urlencode(form).encode(), "application/x-www-form-urlencoded") if form else (None, "")
    q = urllib.request.Request(f"http://127.0.0.1:{settings().port}{path}", data, {"Content-Type": kind} if kind else {}, method=method)
    try:
        with urllib.request.urlopen(q, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            said = json.loads(e.read())["say"]
        except (ValueError, KeyError, TypeError):
            said = f"The trainer answered {e.code}."
        raise cloud.Refused(said) from None
    except OSError:
        raise cloud.Refused("The trainer is not open. Start it in another window: python -m trainer. Then the same command again.") from None


def _button(s: Stage, say, ask) -> None:
    """The same calls as the page: the limit in rupees goes with the start, and the service holds it as a wall."""
    id = cloud.who()
    a = _service("GET", f"/avatars/{id}")
    if a["state"] not in ("checking", "training"):  # else it is only followed
        if s.id == "train" and (proof := next((p for p in BEFORE_TRAINING if state(OF[p])[0] != "done"), "")):  # the order holds it already; asked again, because this is the dear one
            raise cloud.Refused(f"The training waits for “{OF[proof].name}”.")
        _may("button")
        say(f"Your limit for one run on this PC is ₹{settings().limits.rupees:,.0f}. What is open and what it may take: python -m trainer gpu ready --here."
            + (" It makes what a class needs first: 18 of the 80 movements and the calm face." if s.id == "train" else ""))
        most = _number(ask, "Your limit for this run in rupees: ")
        _yes(ask, f"At most ₹{most:,.0f}. The card starts now, and ends at the limit or after {settings().limits.idle_minutes:g} minutes without work. Type yes: ")
        how = {"place": "modal", "limit_inr": most}
        if a["state"] in ("stopped", "failed"):
            _service("POST", f"/avatars/{id}/go-on", how | {"gpus": 1})
        elif s.id == "pictures":
            _service("POST", f"/avatars/{id}/check", how)
        else:
            if not a.get("short"):
                _service("PATCH", f"/avatars/{id}", form={"short": "true"})
            _service("POST", f"/avatars/{id}/train", how | {"gpus": 1})
    say("It runs in the trainer, and this window only looks on: closing it stops nothing. To stop: “Stop” on its page, or python -m trainer gpu stop-all")
    told, look = None, float(os.environ.get("TRAINER_ALL_LOOK", "5"))
    while (a := _service("GET", f"/avatars/{id}"))["state"] in ("checking", "training"):
        if (now := (a.get("percent"), round((a.get("costs") or [{}])[-1].get("inr") or 0))) != told:
            told = now
            say(f"  {time.strftime('%H:%M')}  {now[0]} %, ₹{now[1]:,} so far")
        time.sleep(look)
    if a["state"] in ("stopped", "failed"):
        raise cloud.Refused(f"It stopped. {(a.get('problem') or {}).get('say', '')} What is finished stays. The same command again goes on, inside a limit that you type again.")


def main(words: list[str], say: Callable[[str], None] = print, ask: Callable[[str], str] = input) -> dict | str:
    what = words[0].removeprefix("--") if words else ""
    if not words:
        return shown(table())
    if words == ["--next"]:
        return forward(say, ask)
    if words == ["--practise"]:
        from ..tests.whole_way import go

        return go(say)
    if what in ("good", "again", "skip") and len(words) == 2 or what == "bad" and len(words) in (2, 3):
        return word(what, *words[1:])
    raise cloud.Refused("all [--next | --practise | --good <stage> | --bad <stage> \"why\" | --again <stage> | --skip <stage>] [--avatar <id>]")
