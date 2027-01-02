"""The line is cut at random moments (task 2.7): `python -m school.load --students 30 --minutes 5 --cuts 24`.

Who loses the line: mostly one student, sometimes five at once, the teacher, the big screen, or the whole school. For half a second to twelve seconds: the live line and every call on its way
break without a word, and nothing opens meanwhile. The students go on as the real page does (box/line.ts, inClass): the call of the class first, and when no answer came the same thing is kept
on the device and sent in rounds to /box/answers, until the service says that it has it. The service may have taken the first call all the same: then it must not count twice.

At the end everything is counted in the database of this run:
    messages   every screen got every message that was for it exactly once, from the first number it saw to the last
    done       every hand, question and quiz answer of a student is there exactly once (what the service refused with a word is no loss: the student was told)
    clock      the second of the lesson as each screen reckons it from its own messages is the service's second, within STROKE
    back       from the moment at which the line could open until the screen had it again, at most WITHIN seconds
"""
from __future__ import annotations

import asyncio
import random
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .accidents import STROKE, WITHIN

WHO = (("one", 50), ("five", 20), ("teacher", 10), ("board", 10), ("all", 10))
LONG = (0.5, 12.0)  # seconds without a line
ROUND = 2.5  # box/line.ts looks so often whether the line is there again
GONE = object()  # no answer came
SEES = {"student": ("all", "students"), "teacher": ("all", "teacher"), "board": ("all", "board")}  # classroom/live.py, FOR


@dataclass
class Cut:
    who: str
    screens: int
    minute: float
    seconds: float
    back: float = -1.0  # seconds until the last of these screens had its live line again; -1: it did not come back


@dataclass
class Seen:
    """What one screen got."""

    me: object
    role: str
    first: int = -1
    numbers: list[int] = field(default_factory=list)
    clock: dict = field(default_factory=dict)
    at: float = 0.0
    wrong_by: float = 0.0

    def reckons(self) -> float:
        """classroom/clock.ts, clockNow."""
        gone, c = time.monotonic() - self.at, self.clock
        return c["t"] + max(0.0, gone - c["wait"]) * (c["rate"] or 1.0) * bool(c["playing"])


class Kept:
    """The device of one student: what he did and the service has not yet confirmed."""

    def __init__(self, cuts: Cuts, me) -> None:  # noqa: ANN001
        self.cuts, self.me, self.waits, self.refused, self.hands, self.questions, self.answers, self.later = cuts, me, [], [], 0, [], [], 0

    @property
    def uid(self) -> str:
        return self.me.uid

    async def does(self, what: str, said: dict, path: str) -> bool:
        """One thing in the class. False: the service said no."""
        made = datetime.now(UTC).isoformat()
        got = await self.me.line.call(f"student: {what}", "POST", path, said, (409, 422, 429), GONE)
        if got is GONE:
            self.waits.append({"id": str(uuid.uuid4()), "to": "classroom", "by": self.uid, "session_id": self.me.group.session, "question": what, "answer": said, "made_at": made, "waited": True})
            self.later += 1
        elif got is None:
            return False
        self.count(what, said)
        return True

    def count(self, what: str, said: dict, by: int = 1) -> None:
        if what == "hand":
            self.hands += by * bool(said["up"])
        elif what == "question":
            (self.questions.append if by > 0 else self.questions.remove)(said["text"])

    async def answers_quiz(self, path: str, body: dict) -> None:
        """The quiz takes the piece itself, by its id (outbox.ts, `own`): again until it has said something."""
        while (got := await self.me.line.call("student: answers in the quiz", "POST", path, body, (409, 422), GONE)) is GONE:
            self.later += 1
            await asyncio.sleep(ROUND)
        if got is not None:
            self.answers.append(body["id"])

    async def send(self) -> None:
        while True:
            await asyncio.sleep(ROUND)
            if not self.waits or self.me.line.off:
                continue
            batch = self.waits[:50]
            got = await self.me.line.call("student: what was kept", "POST", "/box/answers", {"device": f"d-{self.uid[-12:]}", "mode": "online", "waiting": len(self.waits) - len(batch), "now": datetime.now(UTC).isoformat(), "items": batch}, (), GONE)
            if got is GONE or got is None:
                continue
            no = {r["id"]: r.get("code", "") for r in got["refused"]}
            for piece in [b for b in batch if b["id"] in no]:
                self.refused.append(no[piece["id"]])
                self.count(piece["question"], piece["answer"], -1)
            over = {*got["saved"], *got["had"], *no}
            self.waits = [w for w in self.waits if w["id"] not in over]


class Cuts:
    def __init__(self, n: int, seed: int) -> None:
        self.n, self.chance, self.seed, self.cuts, self.seen, self.kept, self.session, self.left = n, random.Random(seed), seed, [], {}, {}, "", 0

    def watches(self, one) -> None:  # noqa: ANN001
        """Writes down what this screen gets, without changing what it does with it."""
        seen, came = self.seen.setdefault(one.login + one.role, Seen(one, one.role)), one.came

        def wrote(m: dict, when: float) -> None:
            if m["kind"] == "hello":
                seen.first = m["data"]["from"] if seen.first < 0 else seen.first
            elif m["n"]:
                seen.numbers.append(m["n"])
                if clock := m["data"] if m["kind"] == "clock" else m["data"].get("clock") if m["kind"] == "state" else None:
                    seen.clock, seen.at = clock, time.monotonic() - m.get("age", 0)
            came(m, when)
        one.came = wrote

    def device(self, me) -> Kept:  # noqa: ANN001
        kept = self.kept[me.login] = Kept(self, me)
        return kept

    async def _cut(self, kind: str, whom: list, began: float) -> None:
        long = self.chance.uniform(*LONG)
        cut = Cut(kind, len(whom), round((time.monotonic() - began) / 60, 2), round(long, 1))
        self.cuts.append(cut)
        for p in whom:
            p.line.cut(long)
            if p.screen:
                p.screen.cut()
        cut_at, until = time.monotonic(), {id(p): p.line.until for p in whom}
        end = cut_at + long
        await asyncio.sleep(long)
        while time.monotonic() - end < 2 * WITHIN:
            # cut again meanwhile: then it is that cut's to come back
            if all(p.line_at > cut_at or p.line.until > until[id(p)] for p in whom):
                cut.back = round(max([0.0, *(p.line_at - end for p in whom if p.line.until == until[id(p)])]), 2)
                return
            await asyncio.sleep(0.05)

    async def go(self, day, teacher, people) -> None:  # noqa: ANN001
        """`people()`: everybody of the class who has a page open."""
        start, end = day.began + day.arrive + 10, day.began + day.arrive + day.seconds - 25
        running = []
        for moment in sorted(self.chance.uniform(start, end) for _ in range(self.n)):
            await asyncio.sleep(max(0.0, moment - time.monotonic()))
            all_ = [p for p in people() if p.screen]
            students, kind = [p for p in all_ if p.role == "student"], self.chance.choices([w for w, _ in WHO], [n for _, n in WHO])[0]
            whom = {"one": lambda: self.chance.sample(students, 1), "five": lambda: self.chance.sample(students, min(5, len(students))), "all": lambda: all_}.get(kind, lambda: [p for p in all_ if p.role == kind])()
            running.append(asyncio.create_task(self._cut(kind, whom, day.began)))
        await asyncio.gather(*running)
        day.still = True  # the last seconds: what was kept arrives, and the clocks are compared while no button is pressed
        try:
            until = time.monotonic() + WITHIN
            while any(k.waits for k in self.kept.values()) and time.monotonic() < until:
                await asyncio.sleep(0.2)
            self.left = sum(len(k.waits) for k in self.kept.values())
            await teacher.runs()
            await asyncio.sleep(1)
            now = await teacher.second()
            asked = time.monotonic()
            for seen in self.seen.values():
                seen.wrong_by = round(seen.reckons() - (now + (time.monotonic() - asked) * teacher.rate), 2) if seen.clock and now is not None else 99.0
            self.session = teacher.group.session
        finally:
            day.still = False

    def judged(self, db) -> dict:  # noqa: ANN001
        """Counted in the database, after the class is over."""
        with db.pool().connection() as c:
            read = lambda sql, *v: c.execute(sql, (self.session, *v)).fetchall()  # noqa: E731
            sent = read("select n, to_whom from classroom.message where session_id = %s order by n")
            hands = {str(r["person_id"]): r["n"] for r in read("select person_id, count(*) as n from core.event where session_id = %s and kind = 'hand.raised' group by 1")}
            asked = [(str(r["person_id"]), r["text"]) for r in read("select person_id, text from classroom.question where session_id = %s and text <> ''")]
            answered = [str(r["id"]) for r in c.execute("select id from learning.answer where session_id = %s", (self.session,)).fetchall()]
            who = {r["uid"]: str(r["id"]) for r in c.execute("select id, uid from core.person").fetchall()}
            state = read("select state from core.session where id = %s")[0]["state"]
        lost = twice = 0
        for seen in self.seen.values():
            if seen.first < 0:
                lost += 1
                continue
            mine = {r["n"] for r in sent if r["to_whom"] in (*SEES[seen.role], who.get(seen.me.uid)) and r["n"] > seen.first}
            lost += len(mine - set(seen.numbers))
            twice += len(seen.numbers) - len(set(seen.numbers))
        k, db_id = list(self.kept.values()), lambda x: who.get(x.uid, "")  # noqa: E731
        did = {"hands": sum(x.hands for x in k), "questions": sum(len(x.questions) for x in k), "quiz_answers": sum(len(x.answers) for x in k)}
        told = {"hands": sum(hands.values()), "questions": len(asked), "quiz_answers": len(answered)}
        wants = [(db_id(x), q) for x in k for q in x.questions]
        backs = sorted(c.back for c in self.cuts)
        out = {"seed": self.seed, "cuts": len(self.cuts), "screens_cut": sum(c.screens for c in self.cuts), "of": {w: sum(c.who == w for c in self.cuts) for w, _ in WHO}, "screens": len(self.seen),
               "messages": sum(len(s.numbers) for s in self.seen.values()), "messages_lost": lost, "messages_twice": twice, "did": did, "in_the_database": told,
               "done_lost": len([w for w in wants if w not in asked]) + sum(max(0, x.hands - hands.get(db_id(x), 0)) for x in k) + len({i for x in k for i in x.answers} - set(answered)) + self.left,
               "done_twice": len(asked) - len(set(asked)) + sum(max(0, hands.get(db_id(x), 0) - x.hands) for x in k), "kept_on_a_device": sum(x.later for x in k), "refused_later": sorted(r for x in k for r in x.refused),
               "back_middle": backs[len(backs) // 2] if backs else 0, "back_most": max(backs, default=0), "not_back": sum(b < 0 for b in backs), "clock_wrong_by": max((abs(s.wrong_by) for s in self.seen.values()), default=99), "ended": state == "ended"}
        return out | {"good": good(out, self.n), "each": [vars(c) for c in self.cuts]}


def good(said: dict, wanted: int) -> bool:
    return (said["cuts"] >= wanted and not any(said[k] for k in ("messages_lost", "messages_twice", "done_lost", "done_twice", "not_back")) and said["back_most"] <= WITHIN
            and said["clock_wrong_by"] <= STROKE and said["ended"])


def line(said: dict) -> str:
    d, t = said["did"], said["in_the_database"]
    return (f"{'GOOD' if said['good'] else 'NOT GOOD'}: {said['cuts']} cuts at random moments ({', '.join(f'{n} {w}' for w, n in said['of'].items() if n)}; {said['screens_cut']} lines of {said['screens']} screens; seed {said['seed']}). "
            f"Messages on the screens: {said['messages']}, {said['messages_lost']} lost, {said['messages_twice']} twice. Done by students: {d['hands']} hands, {d['questions']} questions, {d['quiz_answers']} quiz answers; "
            f"in the database {t['hands']}, {t['questions']}, {t['quiz_answers']}; {said['done_lost']} lost, {said['done_twice']} twice ({said['kept_on_a_device']} waited on a device, refused afterwards: {len(said['refused_later'])}). "
            f"The live line was there again after {said['back_middle']} s in the middle, {said['back_most']} s at most; {said['not_back']} did not come back. "
            f"The clock of a screen was wrong by {said['clock_wrong_by']} s at most. The class {'went on to its end' if said['ended'] else 'DID NOT END'}.")
