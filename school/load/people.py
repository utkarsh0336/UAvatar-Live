"""What the invented people do: the calls of the real pages, in their order and with their clocks (frontend/src/school: box/line.ts, classroom/Lesson.tsx and live.ts, st/Call.tsx,
st/Home.tsx, te/Live.tsx, classroom/pages.tsx for the big screen). A page that changes its clock makes this file wrong: test_load.py compares the numbers with the sources."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import random
import struct
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .cuts import Cuts
from .data import PASSWORD
from .numbers import Book
from .wire import Browser, Place, Screen

PROBE, HERE, LARGE = 2.5, 7.0, 24_000  # box/line.ts: every page measures the line every 2.5 seconds, each fourth time with 24 kB, and says every 7 seconds that it is here
CAMERA = 60.0  # camera/offers.tsx, while no camera counts


@dataclass
class Day:
    """What all of them share."""

    place: Place
    book: Book
    seconds: float  # of the lesson
    arrive: float  # so long it takes until everybody has signed in
    over: asyncio.Event = field(default_factory=asyncio.Event)
    began: float = 0.0
    face: bool = False  # the screens want his live face: large on the big screen, small on the devices of the students (classroom/clock.ts, wish)
    still: bool = False  # the teacher presses nothing, while an accident is measured (accidents.py)
    cuts: Cuts | None = None  # the line is cut at random moments, and the students keep what did not arrive (cuts.py)

    async def measured(self) -> None:
        """A lesson never ends in the middle of an accident."""
        while self.still:
            await asyncio.sleep(0.2)


@dataclass
class Group:
    """One class and its lesson."""

    facts: dict
    session: str = ""
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    quiz: str = ""
    want: str = ""  # the state that the teacher's last button asked for, and when it was pressed
    pressed: float = 0.0


class Somebody:
    def __init__(self, day: Day, group: Group, login: str, role: str) -> None:
        self.day, self.group, self.login, self.role = day, group, login, role
        self.chance, self.tasks = random.Random(f"{login} {role}"), []
        self.line = Browser(day.place, day.book, self.chance.randrange(1000))
        self.screen: Screen | None = None
        self.last = -1
        self.wants = "none"
        self.line_at = self.face_at = 0.0  # when its line opened last, and when the last picture came
        self.uid = ""
        if day.cuts:
            day.cuts.watches(self)

    async def call(self, what: str, method: str, path: str, body: object = None, fine: tuple[int, ...] = ()) -> object | None:
        return await self.line.call(f"{self.role}: {what}", method, path, body, fine)

    async def sign_in(self) -> bool:
        said = await self.line.call("sign in", "POST", "/people/sign-in", {"login": self.login, "password": PASSWORD})
        if said and said["next"] == "enrol":
            said = await self.line.call("sign in, second step", "POST", "/people/enrol", {"code": code(said["key"])})
        return bool(said) and said["next"] == "done"

    async def frame(self) -> None:
        """Every page: who am I, which pages are mine, what matters today; then the line is watched."""
        self.uid = (await self.call("who am I", "GET", "/me") or {}).get("uid", "")
        await self.call("menu", "GET", "/um/tabs")
        await self.call("start page", "GET", "/home/start")
        self.also(self.watch())

    def also(self, work) -> None:  # noqa: ANN001
        self.tasks.append(asyncio.create_task(work))

    async def watch(self) -> None:
        page, n, here = str(uuid.uuid4()), 0, 0.0
        await asyncio.sleep(self.chance.uniform(0, PROBE))
        while not self.day.over.is_set():
            n += 1
            await self.line.call("line: is it there, 24 kB" if n % 4 == 1 else "line: is it there", "GET", f"/box/ping?size={LARGE if n % 4 == 1 else 0}")
            if time.monotonic() - here >= HERE:
                here = time.monotonic()
                await self.line.call("line: I am here", "POST", "/box/here", {"device": f"d-{page[-12:]}", "page": page, "mode": "online", "practice": "", "waiting": 0, "refused": 0, "open": True})
            await asyncio.sleep(PROBE)

    async def lesson(self, screen: str) -> None:
        """classroom/Lesson.tsx: the state, the script, then the live line, and the state once more when it is open."""
        at = f"/classroom/sessions/{self.group.session}"
        await self.call("lesson: state", "GET", at)
        await self.call("lesson: script", "GET", f"{at}/script")
        await self.call("lesson: quiz now", "GET", f"/learning/lessons/{self.group.session}/now")
        self.also(self.live(screen))
        self.also(self.camera())

    async def camera(self) -> None:
        while not self.day.over.is_set():
            await self.call("lesson: camera sign", "GET", f"/camera/sessions/{self.group.session}")
            await asyncio.sleep(CAMERA)

    async def live(self, screen: str) -> None:
        while not self.day.over.is_set():
            said = await self.call("live: ticket", "POST", "/classroom/ticket", {"session_id": self.group.session, "screen": screen})
            if said and not self.line.off:
                self.wants = {"board": "full", "student": "half"}.get(screen, "none") if self.day.face else "none"
                self.screen = Screen(self.came, self.wants)
                await self.screen.run(self.day.place, f"/classroom/live/{self.group.session}?ticket={said['ticket']}&after={self.last}", self.day.book)
            await asyncio.sleep(0.5)

    def came(self, m: dict, when: float) -> None:
        if m["kind"] == "face":
            return
        if m["kind"] == "picture":
            self.face_at = time.monotonic()
            self.day.book.pictures[self.wants] += 1
            self.day.book.pictures[f"{self.wants} bytes"] += m["bytes"]
            return
        if m["kind"] == "hello":
            self.line_at = time.monotonic()
            self.last = max(self.last, m["data"]["from"])
            self.also(self.call("lesson: state", "GET", f"/classroom/sessions/{self.group.session}"))
        self.last = max(self.last, m["n"])
        if m["kind"] == "state" and self.group.want == m["data"]["state"]:
            self.day.book.note("live: from the teacher's button to the screen", when - self.group.pressed)
        self.heard(m)

    def heard(self, m: dict) -> None: ...

    async def leave(self) -> None:
        if self.screen:
            self.screen.close()
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.line.close()


def code(key: str) -> str:
    """The six digits of a phone app (RFC 6238), from the key that the page shows once."""
    plain = key.replace(" ", "")
    mac = hmac.new(base64.b32decode(plain + "=" * (-len(plain) % 8)), struct.pack(">Q", int(time.time() // 30)), hashlib.sha1).digest()
    at = mac[-1] & 15
    return str((struct.unpack(">I", mac[at:at + 4])[0] & 0x7FFFFFFF) % 10**6).zfill(6)


class Student(Somebody):
    async def run(self) -> None:
        await asyncio.sleep(self.chance.uniform(0, self.day.arrive))
        if not await self.sign_in():
            return
        await self.frame()
        for what, path in (("my lessons", "/classroom/mine"), ("my quizzes", "/learning/quizzes"), ("my things", "/st/things")):
            await self.call(what, "GET", path)
        await self.group.ready.wait()
        await asyncio.sleep(self.chance.uniform(0, 8))
        if not await self.call("goes into the lesson", "POST", f"/classroom/sessions/{self.group.session}/enter"):
            return
        await self.lesson("student")
        up, at = False, f"/classroom/sessions/{self.group.session}"
        if self.day.cuts:
            return await self.keeps(at)
        while not self.day.over.is_set():
            await asyncio.sleep(self.chance.uniform(8, 24))
            if self.chance.random() < 0.75:
                up = not up
                await self.call("hand", "POST", f"{at}/hand", {"up": up}, fine=(409,))
            elif not self.day.still:  # an answer stops the clock for its sentences, and "slower" lets it go slower
                await self.call("asks with a picture", "POST", f"{at}/ask", {"way": "picture", "picture": self.chance.choice(("example", "not_understood", "slower"))}, fine=(409, 429))

    async def keeps(self, at: str) -> None:
        """The same with a line that is cut at random moments: each hand and each question can be found again in the database."""
        kept, up, n = self.day.cuts.device(self), False, 0
        self.also(kept.send())
        while not self.day.over.is_set():
            await asyncio.sleep(self.chance.uniform(6, 18))
            if self.day.still:
                continue
            if self.chance.random() < 0.75:
                up = not up if await kept.does("hand", {"up": not up}, f"{at}/hand") else up
            else:
                n += 1
                await kept.does("question", {"way": "text", "text": f"What is {n} plus {self.chance.randrange(10, 99)}?"}, f"{at}/ask")

    def heard(self, m: dict) -> None:
        if m["kind"] == "quiz" and m["data"].get("question"):
            self.also(self.answers(m["data"]["question"]))

    async def answers(self, question: dict) -> None:
        await asyncio.sleep(self.chance.uniform(1.5, 12))
        choices = (question.get("body") or {}).get("choices") or (question.get("body") or {}).get("options")
        given = {"choice": self.chance.randrange(len(choices))} if choices else {"text": str(self.chance.randrange(1, 20))}
        path, body = f"/learning/quizzes/{self.group.quiz}/answers", {"id": str(uuid.uuid4()), "question_id": question["id"], "way": "text", "given": given}
        if self.day.cuts and self.login in self.day.cuts.kept:
            return await self.day.cuts.kept[self.login].answers_quiz(path, body)
        await self.call("answers in the quiz", "POST", path, body, fine=(409, 422))


class Teacher(Somebody):
    """The teacher's tablet. It loads the list of the class again with every hand and everybody who comes, as the page does."""

    async def run(self) -> None:
        if not await self.sign_in():
            self.day.book.note("a class did not begin", 0, "sign in")
            return
        await self.frame()
        await self.call("today", "GET", "/classroom/today")
        await self.call("days ahead", "GET", "/classroom/ahead")
        made = await self.call("plans a lesson", "POST", "/classroom/sessions", {"class_id": self.group.facts["class"], "lesson_id": self.group.facts["lesson"]})
        if not made:
            self.day.book.note("a class did not begin", 0, "plan")
            return
        self.group.session = made["id"]
        await self.lesson("console")
        self.big = Board(self.day, self.group, self.login, "board")
        self.big.line.cookies |= self.line.cookies  # a second window of the same browser
        await self.big.run()
        await asyncio.sleep(max(0.0, self.day.began + self.day.arrive - time.monotonic()))
        await self.press("start", "running")
        self.group.ready.set()
        self.also(self.teaches())

    async def second(self) -> float | None:
        """The second of the lesson now, as the service tells it: of three answers the quickest, because the first one after a new start takes seconds, and nobody knows when in them it
        looked at the clock. Asked again until it answers: it may have been killed a moment ago."""
        answers: list[tuple[float, float, dict]] = []
        for _ in range(40):
            began = time.monotonic()
            if said := await self.line.call("the second of the lesson", "GET", f"/classroom/sessions/{self.group.session}"):
                answers.append((time.monotonic() - began, began, said["clock"]))
                if len(answers) == 3:
                    break
            await asyncio.sleep(0.1 if said else 0.5)
        if not answers:
            return None
        took, began, clock = min(answers, key=lambda a: a[0])
        self.waits, self.rate = clock["wait"], clock["rate"] or 1.0
        return clock["t"] + (time.monotonic() - began - took / 2) * self.rate * clock["playing"]

    async def runs(self) -> None:
        """The lesson runs, no button of the teacher is on its way, and no answer holds the clock."""
        await asyncio.sleep(0.5)
        while self.pressing:
            await asyncio.sleep(0.1)
        await self.press("go_on", "running")
        for _ in range(60):
            await asyncio.sleep(0.5)
            if await self.second() is not None and not self.waits:
                return

    pressing, waits, rate = False, 0.0, 1.0  # waits: seconds that an answer still holds the clock. rate: of the clock, below 1 after a student has asked for "slower"

    async def press(self, what: str, want: str) -> None:
        self.group.want, self.group.pressed = want, time.perf_counter()
        await self.call("a button of the lesson", "POST", f"/classroom/sessions/{self.group.session}/do", {"what": what}, fine=(409,))

    async def teaches(self) -> None:
        end = self.day.began + self.day.arrive + self.day.seconds
        await asyncio.sleep(15)
        quiz = await self.call("makes a quiz", "POST", "/learning/quizzes", {"class_id": self.group.facts["class"], "title": "Load", "place": "class", "topics": self.group.facts["topics"][:20], "count": 20, "session_id": self.group.session})
        if quiz:
            self.group.quiz = quiz["id"]
            await self.call("a button of the quiz", "POST", f"/learning/quizzes/{quiz['id']}/do", {"what": "open", "session_id": self.group.session})
        n, left = 1, (quiz or {}).get("questions", 0)
        left = left if isinstance(left, int) else len(left)
        while time.monotonic() < end - 22:
            await asyncio.sleep(self.chance.uniform(5, 9))
            if self.day.still:
                continue
            self.pressing = True
            await self.press("stop", "paused")
            await asyncio.sleep(self.chance.uniform(2, 4))
            await self.press("go_on", "running")
            self.pressing = False
            if n < left:
                n += 1
                await self.call("a button of the quiz", "POST", f"/learning/quizzes/{self.group.quiz}/do", {"what": "show", "n": n})
        await asyncio.sleep(max(0.0, end - time.monotonic()))
        await self.day.measured()
        await self.press("end", "ended")
        await asyncio.sleep(3)

    def heard(self, m: dict) -> None:
        at = f"/classroom/sessions/{self.group.session}"
        if m["kind"] in ("joined", "hand", "hands", "question", "answered"):
            self.also(self.call("list of the class", "GET", f"{at}/people"))
        if m["kind"] == "question":
            self.also(self.call("questions of the class", "GET", f"{at}/questions"))
        if m["kind"] == "quiz":
            self.also(self.call("quizzes", "GET", "/learning/quizzes"))


class Board(Somebody):
    """The big screen."""

    async def run(self) -> None:
        self.also(self.watch())
        await self.lesson("board")
        await self.call("QR", "GET", f"/classroom/sessions/{self.group.session}/qr?address=http://127.0.0.1/school.html")


async def spend(day: Day, groups: list[Group], meanwhile: Callable | None = None) -> None:
    """The whole day: arrive, have a lesson, leave. `meanwhile(day, teacher, people)`: what happens to the first class in the middle of it (accidents.py)."""
    day.began = time.monotonic()
    teachers = [Teacher(day, g, g.facts["teacher"], "teacher") for g in groups]
    students = [Student(day, g, s, "student") for g in groups for s in g.facts["students"]]
    everybody = [asyncio.create_task(p.run()) for p in (*teachers, *students)]
    if meanwhile:
        first = groups[0]
        everybody.append(asyncio.create_task(meanwhile(day, teachers[0], lambda: [p for p in (*teachers, *students, *(t.big for t in teachers if hasattr(t, "big"))) if p.group is first])))
    try:
        await asyncio.sleep(day.arrive + day.seconds)
        await day.measured()
        await asyncio.sleep(4)
    finally:
        day.over.set()
        for t in everybody:
            t.cancel()
        failed = [r for r in await asyncio.gather(*everybody, return_exceptions=True) if isinstance(r, Exception)]
        await asyncio.gather(*(p.leave() for p in (*teachers, *students, *(t.big for t in teachers if hasattr(t, "big")))), return_exceptions=True)
    if failed:
        raise failed[0]


def now() -> str:
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")
