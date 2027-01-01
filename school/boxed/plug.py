"""Pull the plug (module 9, task 9.5), by program and as often as you like:

    python -m school.boxed.plug                    about three minutes; --seed 2 is another order of cuts, --seconds 60 a shorter class, --result <file> writes the numbers down

The centre and the box are programs of their own on this PC, each with its own database, in a folder that is deleted at the end. Between them runs a small proxy that cuts, slows
down and loses, at moments that nobody knows before. Thirty invented students and their teacher sign in at the box with their passwords and have a lesson with a quiz. In the middle
the box is killed hard and started again. Nothing here leaves this PC, and nobody in it is real.

Then it compares: everything that a student was told "yes" for (a list that this program keeps itself) has to be in the centre once, and both databases have to be the same row by row.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

def _free(first: int) -> int:
    """A port of our own above 9100, on a PC where others try things too."""
    import socket
    for port in range(first, first + 60):
        with socket.socket() as x:
            try:
                x.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("no free port")


CENTRE, PROXY, BOX = _free(9121), _free(9221), _free(9321)
PASSWORD = "Seven quiet lamps 41"  # of the invented people in the folder that is deleted at the end
WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}
# What is different on purpose: when a row arrived, and the device (the centre writes the device of the box, whatever the box says)
OWN = {"changed_at", "came_at"}
SKIP = {"core.session": OWN | {"device_id"}, "core.event": OWN | {"device_id"}}


class Proxy:
    """The line between the box and the centre. `mode` changes while it runs:
    good; cut: nothing passes, and what is open breaks; deaf: the question arrives, the answer does not; slow: 24 kB a second and half a second later; loss: every second connection breaks somewhere."""
    MODES = ("good", "cut", "deaf", "slow", "loss")

    def __init__(self, seed: int) -> None:
        self.mode, self.chance, self.open, self.broken, self.bytes = "good", random.Random(seed), set(), Counter(), 0
        self.loop, ready = asyncio.new_event_loop(), threading.Event()

        async def run() -> None:
            self.server = await asyncio.start_server(self.one, "127.0.0.1", PROXY)
            ready.set()
            await asyncio.Event().wait()
        threading.Thread(target=lambda: self.loop.run_until_complete(run()), daemon=True).start()
        ready.wait(10)

    def set(self, mode: str) -> None:
        self.mode = mode
        if mode == "cut":
            self.loop.call_soon_threadsafe(lambda: [self.end(w, "cut") for w in list(self.open)])

    def end(self, pair: tuple, why: str) -> None:
        if pair in self.open:
            self.open.discard(pair)
            self.broken[why] += 1
            for w in pair:
                w.transport.abort()

    async def one(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self.mode == "cut":
            self.broken["cut"] += 1
            return writer.transport.abort()
        try:
            there, out = await asyncio.open_connection("127.0.0.1", CENTRE)
        except OSError:
            return writer.transport.abort()
        pair = (writer, out)
        self.open.add(pair)
        left = [self.chance.randrange(200, 60_000)] if self.mode == "loss" and self.chance.random() < 0.5 else None
        await asyncio.gather(self.pipe(reader, out, pair, left, False), self.pipe(there, writer, pair, left, True), return_exceptions=True)
        self.open.discard(pair)
        for w in pair:
            w.close()

    async def pipe(self, source: asyncio.StreamReader, to: asyncio.StreamWriter, pair: tuple, left: list[int] | None, answer: bool) -> None:
        while piece := await source.read(4096):
            self.bytes += len(piece)
            if answer and self.mode == "deaf":
                return self.end(pair, "answer lost")
            if left is not None:
                left[0] -= len(piece)
                if left[0] <= 0:
                    return self.end(pair, "lost on the way")
            if self.mode == "slow":
                await asyncio.sleep(0.5 / 8 + len(piece) / 24_000)
            to.write(piece)
            await to.drain()
        if to.can_write_eof():
            to.write_eof()


class Ledger:
    """What the students and the teacher were told "yes" for. It is kept here and nowhere else, so that it can say that something is missing in both places."""

    def __init__(self) -> None:
        self.lock, self.yes, self.no, self.ms, self.off = threading.Lock(), [], Counter(), [], []

    def note(self, what: str, who: str, more: object = None) -> None:
        with self.lock:
            self.yes.append((what, who, more))

    def of(self, what: str) -> list[tuple[str, object]]:
        return [(w, m) for k, w, m in self.yes if k == what]


def say(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S}  {text}", flush=True)


def until(good, seconds: float, what: str):  # noqa: ANN001, ANN201
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if found := good():
                return found
        except OSError:
            pass
        time.sleep(0.25)
    raise TimeoutError(f"{what}: not within {seconds:.0f} seconds")


# ---- the school

def school(students: int) -> dict:
    """In the centre: the practice school of demo.py, its class with so many students, all with a password; a lesson planned for now, and a quiz for the class."""
    from school import db
    from school.modules.learning import bank
    from school.modules.people import guard
    from school.people import by_email
    teacher, kept = by_email("teacher@haifa.example"), guard.hash_password(PASSWORD)
    with db.pool().connection() as c:
        one = lambda sql, *v: c.execute(sql, v).fetchone()
        group = one("select k.id, k.year_id from core.class k where k.name = '8A' and k.in_charge = %s", teacher.id)
        n = one("select count(*) as n from core.class_student where class_id = %s", group["id"])["n"]
        for i in range(n, students):
            who = one("insert into core.person (school_id, kind, given_name, family_name, shown_name) values (%s, 'student', %s, 'Practice', %s) returning id", teacher.school_id, f"Student {i + 1}", f"Student {i + 1}")["id"]
            c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'student')", (who, teacher.school_id))
            c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (group["id"], who, teacher.school_id))
        c.execute("""insert into people.secret (school_id, person_id, password, password_at) select school_id, id, %s, now() from core.person where id = %s or id in (select person_id from core.class_student where class_id = %s)
                     on conflict (person_id) do update set password = excluded.password""", (kept, teacher.id, group["id"]))
        people = [dict(x) for x in c.execute("select p.id::text as id, p.uid, p.shown_name as name from core.person p join core.class_student s on s.person_id = p.id where s.class_id = %s order by p.uid", (group["id"],)).fetchall()]
        lesson = str(one("select id from core.lesson where school_id = %s and state = 'approved' limit 1", teacher.school_id)["id"])
        maths = str(one("select id from core.subject where code = 'maths' and school_id = %s", teacher.school_id)["id"])
        room = str(one("select id from core.device where name = 'Room 12' and school_id = %s", teacher.school_id)["id"])
    with db.school(teacher) as c:
        topics = bank.seed(c, teacher.school_id, maths, teacher.id)
    return {"class": str(group["id"]), "people": people, "teacher": teacher, "lesson": lesson, "room": room, "topics": [str(t) for t in topics.values()]}


def invented(folder: Path) -> int:
    """The folder of an avatar as module 1 leaves it, with pictures, clips and sounds that are only noise: 30 seconds of silence and some hundred thousand bytes at random. No real face, no real voice."""
    import wave

    from school.settings import REPO
    me, chance = folder / "avatars/eitan", random.Random(7)
    (me / "lesson/try-01/lesson-audio").mkdir(parents=True)
    body = json.loads((REPO / "trainer/data/sample_lesson.json").read_text("utf-8"))
    for step in body["steps"]:
        with wave.open(str(me / f"lesson/try-01/lesson-audio/{step['id']}.wav"), "wb") as w:
            w.setparams((1, 2, 8000, 0, "NONE", ""))
            w.writeframes(bytes(2 * 8000))
        step |= {"audio": f"lesson-audio/{step['id']}.wav", "seconds": 1.0}
    (me / "lesson/try-01/lesson.json").write_text(json.dumps(body), "utf-8")
    sizes = {"poses/ready/try-01/pose.png": 90_000, "poses/write2/try-01/pose.png": 90_000, "clips/talk_open/try-01/clip.mp4": 2_600_000, "clips/wait_1/try-01/clip.mp4": 1_100_000}
    for name, size in sizes.items():
        (me / name).parent.mkdir(parents=True)
        (me / name).write_bytes(chance.randbytes(size))
    (me / "photos").mkdir()
    (me / "photos/private.jpg").write_bytes(b"never on a box")
    done = lambda id, file: {"id": id, "file": file, "state": "done", "word": "", "practice": False}
    (me / "avatar.json").write_text(json.dumps({"id": "eitan", "name": "Eitan", "person": "ai", "photos": ["photos/private.jpg"], "poses": [done(n.split("/")[1], n) for n in sizes if n.startswith("poses")],
                                                "movements": [done(n.split("/")[1], n) for n in sizes if n.startswith("clips")],
                                                "others": [done("lesson", "lesson/try-01/lesson.json"), done("voice", "")]}), "utf-8")
    return sum(f.stat().st_size for f in me.rglob("*") if f.is_file())


# ---- the two programs

SERVICE = """import os, sys, threading
threading.Thread(target=lambda: (sys.stdin.buffer.read(), os._exit(0)), daemon=True).start()
import uvicorn
uvicorn.run("school.app:application", factory=True, host="127.0.0.1", port=int(os.environ["SCHOOL_PORT"]), log_level="error")"""


def boxed(folder: Path, *words: str) -> list[str]:
    return [sys.executable, "-m", "school.boxed", "--folder", str(folder), *words]


def start_box(folder: Path, out) -> subprocess.Popen:  # noqa: ANN001
    import httpx
    from school.settings import REPO
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SCHOOL_", "UAVATAR_")) or k in ("UAVATAR_SCHOOL_HOME", "SCHOOL_POSTGRES")}
    box = subprocess.Popen(boxed(folder, "start"), cwd=REPO, env=env, stdout=out, stderr=out, stdin=subprocess.DEVNULL, **WINDOW)

    def up() -> bool:
        if box.poll() is not None:
            raise RuntimeError(f"the box ended by itself: {box.returncode}")
        try:
            return httpx.get(f"http://127.0.0.1:{BOX}/box-here", timeout=2).status_code == 200
        except httpx.HTTPError:
            return False
    try:
        until(up, 300, "the box")
    except BaseException:
        box.kill()
        box.wait()
        until(lambda: not (folder / "running").exists(), 90, "the end of a box that did not start")
        out.flush()
        say(Path(out.name).read_text("utf-8")[-3000:])
        raise
    return box


# ---- the people

class Somebody:
    """One browser at the box: a student or the teacher."""

    def __init__(self, ledger: Ledger, name: str) -> None:
        import httpx
        self.http, self.ledger, self.name = httpx.Client(base_url=f"http://127.0.0.1:{BOX}/school-api", timeout=15), ledger, name

    def call(self, method: str, path: str, body: dict | None = None, fine: tuple[int, ...] = ()) -> dict | list | None:
        """None: the box did not answer (it was killed), or it refused in a way that is right at this moment (`fine`). Everything else that is not a yes is counted."""
        import httpx
        began, self.away = time.perf_counter(), False
        try:
            said = self.http.request(method, path, json=body)
        except httpx.HTTPError as e:
            self.away = True
            with self.ledger.lock:
                self.ledger.off.append((time.monotonic(), type(e).__name__))
            return None
        with self.ledger.lock:
            self.ledger.ms.append((time.perf_counter() - began) * 1000)
            if said.status_code >= 400 and said.status_code not in fine:
                self.ledger.no[f"{method} {path.split('/')[-1]} {said.status_code} {said.text[:120]}"] += 1
        return said.json() if said.status_code < 400 and said.content else {} if said.status_code < 400 else None

    def sign_in(self, login: str) -> dict:
        said = self.call("POST", "/people/sign-in", {"login": login, "password": PASSWORD})
        if said is None:
            raise RuntimeError(f"{self.name} could not sign in: {dict(self.ledger.no)}")
        return said


class Outbox:
    """What a page does with what it could not send (frontend/src/school/modules/box/line.ts): the call goes first; without an answer the piece is kept, with an id and its time, and sent
    until the service names it. An answer to a question of a quiz goes to its own call, always under the same id."""

    def __init__(self, me: Somebody, who: dict, sid: str) -> None:
        self.me, self.who, self.sid, self.kept, self.quiz = me, who, sid, [], []

    def act(self, what: str, path: str, body: dict, said: object) -> None:
        made = datetime.now(UTC)
        if self.me.call("POST", path, body, fine=() if what == "here" else (409, 429)) is not None:
            self.me.ledger.note(what, self.who["id"], (made, said))
        elif self.me.away:
            kind = {"here": "here", "hand": "hand", "asked": "question"}[what]
            self.kept.append(({"id": str(uuid.uuid4()), "to": "classroom", "by": self.who["uid"], "session_id": self.sid, "question": kind, "answer": {"way": "login"} if what == "here" else body,
                               "made_at": made.isoformat(), "waited": True}, what, (made, said)))

    def answer(self, quiz: str, question: str, choice: int) -> None:
        self.quiz.append((quiz, {"id": str(uuid.uuid4()), "question_id": question, "way": "text", "given": {"choice": choice}}))

    def flush(self) -> bool:
        """True: nothing waits any more."""
        for one in list(self.quiz):
            quiz, body = one
            if self.me.call("POST", f"/learning/quizzes/{quiz}/answers", body) is None:
                return False
            self.quiz.remove(one)
            self.me.ledger.note("quiz", self.who["id"], (body["question_id"], body["id"]))
        if self.kept:
            some = self.kept[:20]
            said = self.me.call("POST", "/box/answers", {"device": f"plug-{self.who['uid']}", "waiting": len(self.kept) - len(some), "now": datetime.now(UTC).isoformat(), "items": [x[0] for x in some]})
            if said is None:
                return False
            taken, no = {*said["saved"], *said["had"]}, {x["id"]: x["code"] for x in said["refused"]}
            for x in some:
                if x[0]["id"] in taken:
                    self.me.ledger.note(x[1], self.who["id"], x[2])
                elif x[0]["id"] in no:
                    with self.me.ledger.lock:
                        self.me.ledger.no[f"kept {x[1]} refused: {no[x[0]['id']]}"] += 1
                else:
                    continue
                self.kept.remove(x)
        return not self.kept and not self.quiz


def student(who: dict, sid: str, ledger: Ledger, end: threading.Event, now: dict, seed: str) -> None:
    chance, me = random.Random(seed), Somebody(ledger, who["name"])
    if me.sign_in(who["uid"])["next"] != "done":
        raise RuntimeError("a student needs no second factor")
    out, up, answered = Outbox(me, who, sid), False, set()
    out.act("here", f"/classroom/sessions/{sid}/enter", {}, "")
    while not end.wait(chance.uniform(0.6, 3.0)):
        if not out.flush():
            continue
        if (q := now.get("question")) and q["id"] not in answered:
            answered.add(q["id"])
            out.answer(now["quiz"], q["id"], chance.randrange(2))
            continue
        what = chance.random()
        if what < 0.35:
            up = not up
            out.act("hand", f"/classroom/sessions/{sid}/hand", {"up": up}, up)
        elif what < 0.6:
            text = f"Practice question {uuid.uuid4().hex[:12]}?"
            out.act("asked", f"/classroom/sessions/{sid}/ask", {"way": "text", "text": text}, text)
        else:
            me.call("GET", f"/classroom/sessions/{sid}")
    for _ in range(100):  # the class is over, and the page is still open until everything has arrived
        if out.flush():
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("something still waits in the page")
    me.http.close()


def teach(me: Somebody, sid: str, quiz: str, ledger: Ledger, seconds: int, now: dict, chance: random.Random) -> None:
    """The teacher: starts the lesson, stops and goes on, answers questions, and shows a quiz one question after the other."""
    def do(what: str) -> bool:
        ok = until(lambda: me.call("POST", f"/classroom/sessions/{sid}/do", {"what": what}, fine=(409,)) is not None or what in ("stop", "go_on"), 120, f"the teacher's {what}")
        ledger.note("do", "teacher", what)
        return ok
    began, shown, of = time.monotonic(), 0, 0
    do("start")
    while (at := time.monotonic() - began) < seconds:
        time.sleep(chance.uniform(2, 4))
        if at > seconds * 0.15 and not of:
            if said := me.call("POST", f"/learning/quizzes/{quiz}/do", {"what": "open", "session_id": sid}):
                of, shown = len(said["items"]), 1
                now.update(quiz=quiz, question=said["items"][0])
        elif of and shown < of and at > seconds * (0.15 + 0.6 * shown / of):
            if said := me.call("POST", f"/learning/quizzes/{quiz}/do", {"what": "show", "n": shown + 1}):
                shown += 1
                now["question"] = said["items"][shown - 1]
        elif of and shown == of and at > seconds * 0.85 and now.get("question"):
            if me.call("POST", f"/learning/quizzes/{quiz}/do", {"what": "close"}) is not None:
                now["question"] = None
        else:
            do(chance.choice(("stop", "go_on", "mute", "unmute")))
            for q in (me.call("GET", f"/classroom/sessions/{sid}/questions") or [])[:40]:
                if q["state"] in ("waiting", "not_sure") and chance.random() < 0.4:
                    me.call("POST", f"/classroom/sessions/{sid}/questions/{q['id']}", {"what": "done"}, fine=(409,))


# ---- the comparison

def compare(box, centre, since: datetime) -> tuple[dict, list[str]]:  # noqa: ANN001 - two connections
    """Every table of rows.UP, row by row. What the box has is in the centre, once, and the same; and the centre has nothing of this lesson that the box has not."""
    from school.modules.box import rows as r
    counts, wrong = {}, []
    for u in r.UP:
        skip = SKIP.get(u.table, OWN)
        here = {str(x["id"]): x for x in box.execute(f"select * from {u.table}").fetchall()}
        there = {str(x["id"]): x for x in centre.execute(f"select * from {u.table} where id = any(%s::uuid[])", (list(here),)).fetchall()}
        counts[u.table] = (len(here), len(there))
        for id, row in here.items():
            if id not in there:
                wrong.append(f"{u.table} {id} is not in the centre")
            elif u.table == "core.audit":  # the log of the centre is one chain: its number and its marks are its own
                if (row["what"], row["target"]) != (there[id]["what"], there[id]["target"]):
                    wrong.append(f"{u.table} {id} is another line")
            elif different := [k for k, v in row.items() if k not in skip and v != there[id].get(k)]:
                wrong.append(f"{u.table} {id} is different: {', '.join(f'{k}: {row[k]!r} / {there[id].get(k)!r}' for k in different)}"[:300])
        if u.session == "session_id":
            extra = centre.execute(f"select count(*) as n from {u.table} x where x.session_id in (select session_id from box.held) and not (x.id = any(%s::uuid[]))", (list(here),)).fetchone()["n"]
            if extra:
                wrong.append(f"{u.table}: {extra} rows of this lesson only in the centre")
    return counts, wrong


def files(here: Path, there: Path) -> dict:
    """The lesson as it lies on the box, against the folder of the avatar: every file is the same byte for byte, and no photo came along."""
    have = {f.relative_to(here).as_posix(): f.read_bytes() for f in here.rglob("*") if f.is_file()}
    return {"files": len(have), "different": [n for n, b in have.items() if n != "avatar.json" and b != (there / n).read_bytes()], "private": [n for n in have if "photo" in n or b"photo" in have[n][:4000]]}


def missing(ledger: Ledger, c, sid: str, quiz: str) -> tuple[dict, list[str]]:  # noqa: ANN001
    """Against the list of this program: each yes once in the centre."""
    rows = lambda sql, *v: c.execute(sql, v).fetchall()
    found, wrong = {}, []

    def check(what: str, want: list, have: list) -> None:
        a, b = Counter(want), Counter(have)
        found[what] = (len(want), len(have))
        wrong.extend(f"{what}: {n} missing: {k}" for k, n in (a - b).items())
        wrong.extend(f"{what}: {n} too many: {k}" for k, n in (b - a).items())
    check("here", sorted({w for w, _ in ledger.of("here")}), sorted(str(x["p"]) for x in rows("select person_id as p from classroom.participant where session_id = %s", sid)))
    check("asked", [(w, text) for w, (_, text) in ledger.of("asked")], [(str(x["p"]), x["text"]) for x in rows("select person_id as p, text from classroom.question where session_id = %s", sid)])
    check("quiz", [(w, q, i) for w, (q, i) in ledger.of("quiz")], [(str(x["p"]), str(x["q"]), str(x["id"])) for x in rows("select person_id as p, question_id as q, id from learning.answer where quiz_id = %s", quiz)])
    check("quiz as an event", [(w, q) for w, (q, _) in ledger.of("quiz")], [(str(x["p"]), x["q"]) for x in rows("select person_id as p, data ->> 'question' as q from core.event where session_id = %s and kind = 'answer.given'", sid)])
    last = {w: up for w, (_, up) in sorted(ledger.of("hand"), key=lambda x: x[1][0])}  # by the time of the hand, not of its arrival
    check("hands that are up", sorted(w for w, up in last.items() if up), sorted(str(x["p"]) for x in rows("select person_id as p from classroom.participant where session_id = %s and hand_up", sid)))
    return found, wrong


# ---- all of it

@contextmanager
def centre(folder: Path):  # noqa: ANN201
    os.environ |= {"UAVATAR_SCHOOL_DATA": str(folder), "SCHOOL_PORT": str(CENTRE), "SCHOOL_PAGE": str(CENTRE + 1), "HOME_PRACTICE_SCHOOL": "0",
                   "TRAINER_URL": "http://127.0.0.1:9", "UAVATAR_TRAINER_DATA": str(folder.parent / "trainer")}  # never the real avatars of this PC
    for name in ("SCHOOL_DATABASE", "SCHOOL_DATABASE_OWNER", "SCHOOL_LIVE", "SCHOOL_BOX"):
        os.environ.pop(name, None)
    from school import db, demo
    from school.__main__ import UTF8, database_ends_with_me
    from school.settings import REPO
    import httpx
    last = database_ends_with_me()
    db.migrate()
    demo.build()
    service = subprocess.Popen([sys.executable, "-c", SERVICE], cwd=REPO, env=os.environ | UTF8, stdin=subprocess.PIPE, **WINDOW)
    try:
        http = httpx.Client(base_url=f"http://127.0.0.1:{CENTRE}", timeout=90)

        def up() -> bool:
            if service.poll() is not None:
                raise RuntimeError("the centre ended by itself")
            try:
                return http.get("/health").status_code == 200
            except httpx.HTTPError:
                return False
        until(up, 180, "the centre")
        yield http
    finally:
        service.stdin.close()
        service.wait(20)
        db.close()
        last.stdin.close()
        last.wait(60)


def run(o: argparse.Namespace) -> dict:
    import httpx
    import psycopg
    from psycopg.rows import dict_row

    from school.settings import REPO
    chance, began = random.Random(o.seed), datetime.now(UTC)
    with tempfile.TemporaryDirectory(prefix="uavatar-plug-", ignore_cleanup_errors=True) as t:
        folder, log = Path(t) / "box", open(Path(t) / "box.txt", "w", encoding="utf-8")
        (Path(t) / "pages").mkdir()
        (Path(t) / "pages/school.html").write_text("<!doctype html><title>Practice</title>", "utf-8")
        size = invented(Path(t) / "trainer")
        with centre(Path(t) / "centre") as http:
            from school import db
            s = school(o.students)
            T, A = {"X-Stand-In": "teacher@haifa"}, {"X-Stand-In": "admin@haifa"}

            def ask(headers: dict, method: str, path: str, body: dict | None = None) -> dict:
                said = http.request(method, path, headers=headers, json=body)
                if said.status_code >= 400:
                    raise RuntimeError(f"{method} {path}: {said.status_code} {said.text[:300]}")
                return said.json()
            planned = ask(T, "POST", "/classroom/sessions", {"class_id": s["class"], "lesson_id": s["lesson"]})
            quiz = ask(T, "POST", "/learning/quizzes", {"class_id": s["class"], "title": "Plug (practice)", "place": "class", "language": "en",
                                                        "question_ids": [q["id"] for q in ask(T, "GET", "/learning/questions?state=approved") if q["kind"] == "one" and q["language"] == "en"][:4]})
            made = ask(A, "POST", "/box/boxes", {"name": "Box of the plug test", "class_ids": [s["class"]], "room_id": s["room"]})
            proxy = Proxy(o.seed)
            say(f"the centre runs, with {len(s['people'])} invented students in the class")
            said = subprocess.run(boxed(folder, "join", f"http://127.0.0.1:{PROXY}", made["code"], "--port", str(BOX), "--practice", "--pages", str(Path(t) / "pages")), cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=120, **WINDOW)
            if said.returncode:
                raise RuntimeError(f"join: {said.stdout} {said.stderr}")
            box = start_box(folder, log)
            try:
                look = lambda: httpx.get(f"http://127.0.0.1:{BOX}/box-here", timeout=10).json()
                until(lambda: look()["last"] and look()["room"], 60, "the first sync")
                say("the box runs and has its class")
                proxy.set("cut")
                ledger, now, end = Ledger(), {}, threading.Event()
                teacher = Somebody(ledger, "the teacher")
                step = teacher.sign_in("teacher@haifa.example")
                if step["next"] != "enrol":
                    raise RuntimeError(f"a teacher needs a second factor: {step}")
                from school.modules.people import guard
                secret = base64.b32decode(step["key"].replace(" ", "") + "=" * (-len(step["key"].replace(" ", "")) % 8))
                if teacher.call("POST", "/people/enrol", {"code": guard.code_at(secret, int(time.time() // guard.STEP))}) is None:
                    raise RuntimeError(f"enrol: {dict(ledger.no)}")
                say("the line is cut, and the teacher has signed in at the box")
                failed: list[str] = []

                def one(i: int, who: dict) -> None:
                    try:
                        student(who, planned["id"], ledger, end, now, f"{o.seed}-{i}")
                    except Exception as e:  # noqa: BLE001
                        failed.append(f"{who['name']}: {type(e).__name__} {e}")
                threads = [threading.Thread(target=one, args=(i, who)) for i, who in enumerate(s["people"])]
                lesson = threading.Thread(target=lambda: teach(teacher, planned["id"], quiz["id"], ledger, o.seconds, now, random.Random(o.seed + 1)))
                start = time.monotonic()
                lesson.start()
                time.sleep(1.5)
                for x in threads:
                    x.start()
                kill_at, modes, killed = o.seconds * chance.uniform(0.35, 0.65) if not o.no_kill else 1e9, [("cut", 0.0)], None
                while lesson.is_alive():
                    wait = time.monotonic() + chance.uniform(2, 9)
                    while time.monotonic() < wait and lesson.is_alive():
                        time.sleep(0.2)
                        if killed is None and time.monotonic() - start > kill_at:
                            say("the box is killed hard, in the middle of the class")
                            killed = time.monotonic()
                            box.kill()
                            box.wait()
                            until(lambda: not (folder / "running").exists(), 90, "sealing after the kill")
                            sealed = (folder / "database.sealed").exists() and not (folder / "database").exists()
                            box = start_box(folder, log)
                            killed = {"seconds": round(time.monotonic() - killed, 1), "sealed": sealed}
                            say(f"it runs again after {killed['seconds']} seconds; its disk was sealed meanwhile: {sealed}")
                    mode = chance.choice([m for m in Proxy.MODES if m != proxy.mode])
                    proxy.set(mode)
                    modes.append((mode, round(time.monotonic() - start, 1)))
                    if len(modes) == 4:  # meanwhile somebody works in the office: it has to arrive too
                        with db.pool().connection() as c:
                            c.execute("update core.person set shown_name = 'Renamed meanwhile' where id = %s", (s["people"][0]["id"],))
                end.set()
                for x in threads:
                    x.join(60)
                proxy.set("cut")
                while teacher.call("POST", f"/classroom/sessions/{planned['id']}/do", {"what": "end"}) is None:
                    time.sleep(0.5)
                waits = look()["waiting"]
                say(f"the lesson has ended, and {waits} rows still wait. The line comes back")
                proxy.set("good")
                back = time.monotonic()
                until(lambda: (lambda x: x["waiting"] == 0 and x["line"])(look()), 180, "everything in the centre")
                after = time.monotonic() - back
                (folder / "sync").write_text("", "ascii")
                time.sleep(8)  # one more round: the log of the last one goes up too
                until(lambda: look()["waiting"] == 0, 60, "the last round")
                until(lambda: look()["lessons"] and not look()["lessons_missing"], 120, "the lesson as a package")
                lesson_files = files(folder / "open/avatars/eitan", Path(t) / "trainer/avatars/eitan")
                with psycopg.connect(address_of(folder), row_factory=dict_row) as b, db.pool().connection() as c:
                    counts, wrong = compare(b, c, began)
                    found, lost = missing(ledger, c, planned["id"], quiz["id"])
                    name = b.execute("select shown_name from core.person where id = %s", (s["people"][0]["id"],)).fetchone()["shown_name"]
                    chain = c.execute("select count(*) as n from core.audit a where hash <> core.audit_hash(a)").fetchone()["n"]
                    rounds = c.execute("select way, count(*) as n, coalesce(sum(sent), 0) as sent, coalesce(sum(saved), 0) as saved, coalesce(sum(had), 0) as had, coalesce(sum(refused), 0) as refused from box.sync group by way order by way").fetchall()
                    no = b.execute("select of_table, no, count(*) as n from boxed.sent where no <> '' group by 1, 2").fetchall()
            finally:
                end.set() if "end" in locals() else None
                (folder / "stop").write_text("", "ascii")
                try:
                    box.wait(120)
                except subprocess.TimeoutExpired:
                    box.kill()
                    box.wait()
                log.close()
            until(lambda: not (folder / "running").exists(), 60, "the end of the box")
            shut = (folder / "database.sealed").exists() and not (folder / "database").exists() and not (folder / "open").exists()
        ms = sorted(ledger.ms)
        at = lambda share: round(ms[min(len(ms) - 1, int(len(ms) * share))], 1)
        text = open(Path(t) / "box.txt", encoding="utf-8").read()
        return {"seed": o.seed, "students": len(s["people"]), "seconds": o.seconds, "began": began.isoformat(timespec="seconds"), "modes": modes, "broken": dict(proxy.broken), "proxy_bytes": proxy.bytes,
                "answers_of_the_box": {"n": len(ms), "ms_half": at(0.5), "ms_95": at(0.95), "ms_most": round(ms[-1], 1)}, "not_reached": len(ledger.off), "refused_or_failed": dict(ledger.no), "failed_students": failed,
                "killed": killed, "told_yes": dict(Counter(k for k, _, _ in ledger.yes)), "waited_at_the_end": waits, "in_the_centre_after_seconds": round(after, 1), "lesson": lesson_files | {"bytes_of_the_avatar": size}, "rows_box_centre": counts, "different": wrong,
                "list_centre": found, "lost_or_twice": lost, "change_of_the_office_came_down": name == "Renamed meanwhile", "broken_chain": chain, "rounds": [dict(x) for x in rounds], "refused_rows": [dict(x) for x in no],
                "sealed_at_the_end": shut, "log_of_the_box": text[-3000:] if "Traceback" in text or "ERROR" in text else ""}


def address_of(folder: Path) -> str:
    """The database of the box that runs, for the comparison: its key is opened by this same account of Windows."""
    from . import seal
    settings = dict(x.split(" = ") for x in (folder / "database/postgresql.auto.conf").read_text("ascii").splitlines())
    return f"postgresql://postgres:{seal.Key.read(folder / 'key').part('database').hex()}@127.0.0.1:{settings['port'].strip(chr(39))}/postgres"


def main() -> int:
    from school import prepare
    from school.settings import REPO
    if Path(sys.prefix).resolve() != prepare.folder().resolve() and prepare.ready():
        return subprocess.call([prepare.python(), "-m", "school.boxed.plug", *sys.argv[1:]], cwd=REPO, env=os.environ | {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
    p = argparse.ArgumentParser(prog="python -m school.boxed.plug", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--seconds", type=int, default=120)
    p.add_argument("--students", type=int, default=30)
    p.add_argument("--no-kill", action="store_true")
    p.add_argument("--result", type=Path)
    o = p.parse_args()
    said = run(o)
    text = json.dumps(said, indent=1, ensure_ascii=False, default=str)
    if o.result:
        o.result.write_text(text, "utf-8")
    print(text)
    good = not (said["different"] or said["lost_or_twice"] or said["failed_students"] or said["refused_or_failed"] or said["broken_chain"] or said["refused_rows"] or said["lesson"]["different"] or said["lesson"]["private"])
    print("NOTHING LOST, NOTHING TWICE, THE CLASS WENT ON" if good else "SOMETHING IS WRONG, see above")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
