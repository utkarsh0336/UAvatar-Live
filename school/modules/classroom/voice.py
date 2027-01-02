"""A lesson of the school in the voice of its avatar. The avatar's service speaks it beforehand (trainer/service/lessons.py, `POST /avatars/{id}/lessons/{lesson}`):
every sentence, every line of the board with the times of its strokes, the answers of the lesson, and what he says around an answer.

It is ordered when a class is planned, when one starts, and when a lesson is approved (`ask("classroom.speak", ...)`). The same words are spoken once. Without that
service, or before it is ready, the class goes on with the words alone; when it is ready in the middle of a class, he begins the sentence again, with his voice.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import psycopg

from school.languages import FIRST
from school.offers import ask, there

from . import teacher
from .says import always

log = logging.getLogger("school.classroom")
FORM = 1  # counts up when the lesson is ordered in another form: what was spoken before is ordered again
WAIT = 1800  # seconds: so long a class looks whether its lesson is ready
ORDER, LOOK = 10.0, 0.6  # seconds: so long an order waits for its answer, and a look how far it is
SILENT = {"state": "silent", "key": ""}  # the service is there and gave no answer in time. That is not "I do not know this lesson", and no reason to order it again
REFUSED = (1, 2, 4, 8, 16, 32)  # the pauses after an order that was not taken: a service that starts again is there by then, one that cannot speak lessons is left alone


def words(body: dict) -> list:
    """What he says and writes in a lesson: two lessons with the same words sound the same."""
    steps = [[s.get("id"), s.get("event"), s.get("say") or "", [[p.get("say", ""), p.get("write", "")] for p in s.get("parts") or []]] for s in body.get("steps", [])]
    return [steps, [[q.get("id"), q.get("ready_sentence") or "", q.get("answer", []), q.get("then") or ""] for q in body.get("questions", [])], (body.get("when_not_sure") or {}).get("say", "")]


def key(body: dict, pace: float) -> str:
    said = json.dumps([FORM, words(body), always(body.get("language", "en")), round(pace, 2)], ensure_ascii=False)
    return hashlib.sha256(said.encode()).hexdigest()[:24]


def pace_of(c: psycopg.Connection, trainer_id: str) -> float:
    """So many times as long as he speaks by himself: the speed that was chosen for him in the studio. 0.85 is slow, 1.15 quick."""
    try:
        speed = float(ask("studio.speed", c, trainer_id, stand_in=1.0) or 1.0) if there("studio.speed") else 1.0
    except (TypeError, ValueError):
        speed = 1.0
    return round(1 / min(1.3, max(0.7, speed)), 2)


def form(body: dict) -> dict:
    """The lesson as trainer/contract wants it, without the sounds of another one."""
    steps = [s | {"audio": ""} for s in body.get("steps", [])]
    first = {"step": steps[0]["id"]} if steps else {}
    questions = [{"student": "", "about": "the lesson", "seconds": 3, "at": first} | q | {"question_audio": "", "answer_audio": [], "ready_sentence_audio": "", "then_audio": ""} for q in body.get("questions", [])]
    return body | {"steps": steps, "questions": questions, "practice_voice": ""}


def called(lesson_id: object, body: dict) -> str:
    """The name of a lesson at his service. One lesson in two languages is spoken twice, and a class in the one never waits for the other."""
    language = body.get("language") or FIRST
    return str(lesson_id) if language == FIRST or str(lesson_id).endswith(f"-{language}") else f"{lesson_id}-{language}"


def order(trainer_id: str, lesson_id: str, body: dict, pace: float) -> dict | None:
    """Asks the avatar's service to speak this lesson. Its state. SILENT: no answer, so it may have taken the order. None: the service is not there or cannot read this lesson.
    One order for the same words: a class that waits, another one, and who orders beforehand come one after the other, and who finds it ordered sends nothing."""
    lesson_id, want = called(lesson_id, body), key(body, pace)
    if not teacher.alive():
        return None
    with _alone((trainer_id, lesson_id, want)):
        now = state(trainer_id, lesson_id, ORDER)  # as long as the order itself would wait: nobody stands still for it, and a short look of a busy computer would order twice
        if now is SILENT or now and now.get("key") == want and now["state"] != "failed":
            return now
        try:
            answer = httpx.post(f"{teacher.trainer_url()}/avatars/{trainer_id}/lessons/{lesson_id}", timeout=ORDER,
                                json={"lesson": form(body), "key": want, "also": always(body.get("language", "en")), "pace": pace})
            if answer.status_code == 202:
                return answer.json()
            log.warning("the avatar's service does not speak the lesson %s: %s %s", lesson_id, answer.status_code, answer.text[:200])
        except (httpx.HTTPError, ValueError) as e:
            log.warning("the avatar's service does not speak the lesson %s: %s", lesson_id, type(e).__name__)
            return None if isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout)) else SILENT
    return None


@contextmanager
def _alone(at: tuple) -> Iterator[None]:
    """One after the other for the same order; other orders go on beside it."""
    with _lock:
        lock, n = _ordering.get(at) or (threading.Lock(), 0)
        _ordering[at] = lock, n + 1
    try:
        with lock:
            yield
    finally:
        with _lock:
            lock, n = _ordering.pop(at)
            if n > 1:
                _ordering[at] = lock, n - 1


def state(trainer_id: str, lesson_id: str, patience: float = 0.0) -> dict | None:
    """How far it is: {"state", "done", "of", "voice", "practice", "folder", "key"}. From the service if it answers, else from his folder on this PC. None: it knows no such lesson, or is
    away. SILENT: it is there and did not answer in time."""
    silent = None
    if teacher.alive():
        try:
            answer = httpx.get(f"{teacher.trainer_url()}/avatars/{trainer_id}/lessons/{lesson_id}", timeout=patience or LOOK)
            return answer.json() if answer.status_code == 200 else None
        except (httpx.ConnectError, httpx.ConnectTimeout):
            pass
        except (httpx.HTTPError, ValueError):
            silent = SILENT
    return next(iter(_here(trainer_id, lesson_id)), silent)


def _here(trainer_id: str, lesson_id: str) -> list[dict]:
    """The tries that are finished in his folder on this PC, the newest first."""
    folder: Path = teacher.trainer_data() / "avatars" / trainer_id / "school" / str(lesson_id)
    out = []
    for file in sorted(folder.glob("try-*/state.json"), key=lambda f: f.parent.name, reverse=True):
        try:
            told = json.loads(file.read_text("utf-8"))
            if told["state"] == "done":
                out.append(told)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def ready(trainer_id: str, lesson_id: str, body: dict, pace: float) -> dict | None:
    """The finished try with exactly these words, or None."""
    want, lesson_id = key(body, pace), called(lesson_id, body)
    for told in _here(trainer_id, lesson_id):
        if told.get("key") == want:
            return told
    told = state(trainer_id, lesson_id) if teacher.alive() else None
    return told if told and told["state"] == "done" and told["key"] == want else None


def by_himself(trainer_id: str, body: dict) -> bool:
    """This lesson is the one that module 1 has finished for him, word for word, with his own sounds and films: nothing has to be spoken again."""
    media = teacher.Media(trainer_id)
    return teacher.finished(media, media.look(), body) is not None


def follow(trainer_id: str, lesson_id: str, body: dict, pace: float, done) -> None:  # noqa: ANN001
    """Orders the lesson and calls `done(state)` when it is ready. One thread for a lesson, however many classes wait for it. A service that is started again in the meantime gets
    the order again."""
    lesson_id = called(lesson_id, body)
    at = trainer_id, lesson_id, key(body, pace)
    with _lock:
        if at in _following:
            _following[at].append(done)
            return
        waiting = _following[at] = [done]

    def run() -> None:
        told = None
        try:
            told = _wait(trainer_id, lesson_id, body, pace)
        finally:
            with _lock:
                if _following.get(at) is waiting:
                    del _following[at]
        left = list(waiting) if told else []
        for pause in (1, 5, 0):  # a class that could not be told once (the database was busy) is told again: else it would have only the words until somebody starts it
            left = [one for one in left if not _told(one, told)]
            if not left:
                return
            time.sleep(pause)
    threading.Thread(target=run, daemon=True).start()


def _told(one, told: dict) -> bool:  # noqa: ANN001
    try:
        one(told)
        return True
    except Exception:  # noqa: BLE001 - one class that is gone does not keep the voice from the others
        log.exception("a class did not get the voice of its lesson")
        return False


def _wait(trainer_id: str, lesson_id: str, body: dict, pace: float) -> dict | None:
    end, asked, pauses = time.monotonic() + WAIT, False, iter(REFUSED)
    while time.monotonic() < end:
        if told := ready(trainer_id, lesson_id, body, pace):
            return told
        now = state(trainer_id, lesson_id) if asked else None
        if now is SILENT:
            time.sleep(1)
            continue
        if now is None or now["state"] == "failed" or now["key"] != key(body, pace):
            if now and now["state"] == "failed" and now.get("why") != "broke off":
                return None  # it cannot be spoken; the class has the words
            sent = order(trainer_id, lesson_id, body, pace)
            asked = sent is not None
            if sent is None or sent is SILENT:
                if (pause := next(pauses, None)) is None:
                    return None
                time.sleep(pause)
                continue
            pauses = iter(REFUSED)
        time.sleep(1)
    return None


def beforehand(trainer_id: str, lesson_id: str, body: dict, pace: float) -> bool:
    """Orders the lesson in the background, without a class that waits for it."""
    if not teacher.alive():
        return False

    def run() -> None:
        try:
            if not by_himself(trainer_id, body) and not ready(trainer_id, lesson_id, body, pace):
                order(trainer_id, lesson_id, body, pace)
        except Exception:  # noqa: BLE001 - it is ordered again with the class
            log.exception("the lesson was not ordered")
    threading.Thread(target=run, daemon=True).start()
    return True


def speak(c: psycopg.Connection, lesson_id: str) -> bool:
    """An approved lesson is spoken beforehand, in the voice of the avatar that teaches this grade (module 21 calls it when a lesson is approved). False: no avatar, or his
    service is away; then it happens when a class with this lesson is planned or starts. It returns at once."""
    row = c.execute("""select l.id::text, l.body, a.trainer_id from core.lesson l
                       cross join lateral (select trainer_id from core.avatar where active
                         order by id = (select avatar_id from classroom.manner m where (m.grade = l.grade or m.grade is null) and m.avatar_id is not null order by m.grade nulls last limit 1) desc nulls last, id limit 1) a
                       where l.id = %s and l.state = 'approved'""", (str(lesson_id),)).fetchone()
    if not row or not row["body"] or not row["trainer_id"]:
        return False
    return beforehand(row["trainer_id"], row["id"], row["body"], pace_of(c, row["trainer_id"]))


_following: dict[tuple, list] = {}  # who waits for which lesson
_ordering: dict[tuple, tuple[threading.Lock, int]] = {}  # the orders that are being sent now, and how many want to send each
_lock = threading.Lock()
