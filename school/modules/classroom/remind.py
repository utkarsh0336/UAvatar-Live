"""The AI teacher says one short, friendly sentence in the running class: "Let us all look at the board, please." (agreed with module 10, which sees when it is time).

    ask("classroom.remind", c, session_id, "Let us all look at the board, please.", stand_in=None)   -> True: he will say it, False: not now

He never speaks into his own sentence: it comes when the sentence that he says now is over, before the next one. Never while somebody speaks or an answer is given, never two
at once, and never more often than every QUIET seconds. A name only where he may say it: `name` is put before the sentence, and the caller asks first

    ask("classroom.may_name", c, session_id, person_id, stand_in=False)
    ask("classroom.explains", c, session_id, stand_in=False)   -> he teaches right now: a class that thinks about his question, or waits, is not inattentive
"""
from __future__ import annotations

import logging
import threading
import time

import psycopg

from school import db

from . import live, voice

log = logging.getLogger("school.classroom")
QUIET = 20.0  # seconds between two reminders
MOST = 160  # letters
_last: dict[str, float] = {}
_lock = threading.Lock()


def remind(c: psycopg.Connection, session_id: object, text: str, name: str = "") -> bool:
    from . import api
    sid, text = str(session_id), " ".join(str(text).split())[:MOST]
    row = c.execute(f"{api.READ} where s.id = %s", (sid,)).fetchone()
    if not text or not row or row["state"] != "running" or row["muted"] or api.clock(row).wait > 0:
        return False
    with _lock:
        if time.monotonic() - _last.get(sid, -QUIET) < QUIET:
            return False
        _last[sid] = time.monotonic()
        for old in [k for k, t in _last.items() if time.monotonic() - t > 7200]:
            del _last[old]
    pace = voice.pace_of(c, row["trainer_id"])
    said = called(name.strip(), text, api.the_script(row)["language"])
    threading.Thread(target=_say, args=(str(row["school_id"]), sid, said, pace), daemon=True).start()
    return True


def called(name: str, text: str, language: str) -> str:
    """The name before the sentence, with the comma of the language."""
    if not name:
        return text
    return f"{name}، {text}" if language == "ar" else f"{name}, {text[:1].lower()}{text[1:]}" if language == "en" else f"{name}, {text}"


def _say(school: str, sid: str, text: str, pace: float) -> None:
    """After the sentence that he says now. The voice is made meanwhile."""
    from . import api
    try:
        with db.school_by_id(school) as c:
            row = c.execute(f"{api.READ} where s.id = %s", (sid,)).fetchone()
        parts = api.spoken_live(row, [{"text": text, "audio": ""}], pace)
        end = time.monotonic() + 25
        while time.monotonic() < end:
            with db.school_by_id(school) as c:
                row = c.execute(f"{api.READ} where s.id = %s", (sid,)).fetchone()
                if not row or row["state"] != "running" or row["muted"]:
                    return  # stopped meanwhile: an old reminder is worse than none
                now = api.clock(row)
                left, following = gap(api.the_script(row)["steps"], now.t)
                if now.wait == 0 and left <= 0.25:
                    api.deliver(c, row, f"reminder-{int(time.time())}", {"parts": parts, "sure": True, "by": "reminder"}, "", at=following)
                    break
            time.sleep(min(1.0, max(0.1, now.wait or left / row["rate"])))
        live.ring(sid)
    except Exception:  # noqa: BLE001 - a reminder that is not said does no harm
        log.exception("a reminder was not said")


def explains(c: psycopg.Connection, session_id: object) -> bool:
    """Does he teach right now? Not in a pause, not while the human teacher leads, not without his voice, not while a question is asked or answered, not in a quiz, and not while the class thinks about his question."""
    from . import api
    row = c.execute(f"{api.READ} where s.id = %s", (str(session_id),)).fetchone()
    if not row or row["state"] != "running" or row["muted"]:
        return False
    quiz = c.execute("select data -> 'question' as question from classroom.message where session_id = %s and kind = 'quiz' and to_whom = 'students' order by n desc limit 1", (str(session_id),)).fetchone()
    if quiz and quiz["question"]:
        return False
    now, steps = api.clock(row), api.the_script(row)["steps"]
    step = next((s for s in reversed(steps) if s["start"] <= now.t), None)
    thinks = bool(step) and step["event"] == "ask.class" and now.t > step["start"] + step["seconds"]
    return now.playing and now.wait == 0 and not thinks


def may_name(c: psycopg.Connection, session_id: object, person_id: object) -> bool:
    """May he say the name of this student in this class? Only of one who has signed in, or whom the teacher has named."""
    row = c.execute("select named from classroom.participant where session_id = %s and person_id = %s", (str(session_id), str(person_id))).fetchone()
    return bool(row and row["named"])


def gap(steps: list[dict], t: float) -> tuple[float, float | None]:
    """How long he still speaks now, and where the lesson goes on after it. In the pause after a sentence, also while the class thinks about his question: no time at all."""
    i = next((i for i in range(len(steps) - 1, -1, -1) if steps[i]["start"] <= t), None)
    if i is None:
        return 0.0, None
    left = steps[i]["start"] + steps[i]["seconds"] - t
    return (left, max(t, steps[i]["start"] + steps[i]["seconds"])) if left > 0 else (0.0, t)
