"""A school day with many students, by program (module 15, task 15.3; PDF 13):

    python -m school.load --students 30 --minutes 2        30, 300 or 1000 invented students in classes of 30, with their teachers and the big screens
    python -m school.load --students 300 --copies 2        two copies of the service side by side on one database
    python -m school.load --students 30 --like-a-server    with the settings of a server: the full work for a password
    python -m school.load --students 30 --minutes 20 --face --accidents --then 30
                                                           his live face from a stand-in on every screen; in the middle break a line, the card, the avatar's service, the money and the
                                                           service of the school (accidents.py); and when this class is over, a second one with 30 others comes
    python -m school.load --students 30 --minutes 5 --cuts 24
                                                           24 times at a random moment somebody has no line for up to 12 seconds (cuts.py); then it is counted: nothing lost, nothing twice

It makes a database and a service of its own in a folder that is deleted at the end, on ports above 9400, with practice data only. Everybody signs in with a password, goes into the
lesson, gets the board live, raises the hand, asks, and answers a quiz; the teacher starts, stops and goes on; every page measures its line, as the real one does. At the end stand for
each call the middle, 95 of 100, the slowest and the mistakes, and what the service needed of this PC. `--write <file>` keeps them as JSON and as a table beside it.

It never loads anything but this PC. For a service that runs somewhere else, such as a new server before its first school:

    python -m school.load --to https://school.example.com/school-api --people people.json --other-computer school.example.com

and only with the name of that computer once more behind `--other-computer`, by somebody who may do that. `people.json` is what `python -m school.load.data 300` printed there.

It stops by itself when this PC has less than 1.5 GB of free memory, and with 300 students or more it does not begin below 3 GB.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from . import accidents, cuts

HERE = ("127.0.0.1", "localhost", "::1")
TO_BEGIN, TO_GO_ON = 3.0, 1.5  # gigabytes of free memory
LINES = ("live line opens", "live line broke", "live: from the teacher's button to the screen", "a class did not begin", "loop of this program")
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}  # no window


def wanted(words: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m school.load", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--students", type=int, default=30)
    p.add_argument("--minutes", type=float, default=2.0, help="how long the lesson lasts")
    p.add_argument("--arrive", type=float, default=30.0, help="seconds in which everybody signs in")
    p.add_argument("--copies", type=int, default=1, choices=(1, 2, 3, 4))
    p.add_argument("--like-a-server", action="store_true")
    p.add_argument("--face", action="store_true", help="his live face, from a stand-in, on every screen")
    p.add_argument("--accidents", nargs="*", choices=accidents.ALL, help="what goes wrong in the middle; without a word: all of it")
    p.add_argument("--cuts", type=int, default=0, help="so often the line is cut at a random moment; afterwards everything is counted (cuts.py)")
    p.add_argument("--seed", type=int, default=0, help="the random moments of --cuts once more")
    p.add_argument("--then", type=int, default=0, help="so many students have a lesson after this one, of two minutes at most")
    p.add_argument("--write", type=Path)
    p.add_argument("--to", default="")
    p.add_argument("--people", type=Path)
    p.add_argument("--other-computer", default="")
    o = p.parse_args(words)
    o.accidents = accidents.ALL if o.accidents == [] else tuple(o.accidents or ())
    if (o.accidents or o.face) and (o.to or o.copies > 1 or o.like_a_server):
        p.error("--face and --accidents are for one service of this PC")
    if o.accidents and (not o.face or o.minutes * 60 / (len(o.accidents) + 1) < 12):
        p.error("--accidents needs --face, and at least 12 seconds of the lesson for each")
    if o.cuts and (o.to or o.accidents or o.copies > 1 or o.then or not 1 <= o.cuts <= 500 or o.students > 30 or o.minutes < 1):
        p.error("--cuts: 1 to 500, for one class of at most 30 on this PC that lasts a minute or longer, without --accidents, --then and --copies")
    o.seed = o.seed or secrets.randbelow(10**6) + 1
    if not 0 <= o.then <= 300 or (o.then and o.to):
        p.error("--then: 0 to 300 students, on this PC")
    if not 1 <= o.students <= 3000 or not 0.2 <= o.minutes <= 180 or not 1 <= o.arrive <= 1800:
        p.error("1 to 3000 students, 0.2 to 180 minutes, 1 to 1800 seconds to arrive")
    if o.to:
        where = urlsplit(o.to)
        if where.scheme not in ("http", "https") or not where.hostname:
            p.error("--to is an address such as https://school.example.com")
        if where.hostname not in HERE and o.other_computer != where.hostname:
            p.error(f"{where.hostname} is not this PC. Whoever may load it writes its name once more: --other-computer {where.hostname}")
        if not o.people:
            p.error("--people: the file with the invented people of that service")
    return o


def free() -> float:
    import psutil
    return psutil.virtual_memory().available / 2**30


def _port(first: int) -> int:
    for port in range(first, first + 60):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("no free port")


class Programs:
    """What the run started, each by its name, so that an accident stops exactly this one and nothing else."""

    def __init__(self) -> None:
        self.now: dict[str, subprocess.Popen] = {}

    def start(self, name: str, command: list[str], env: dict[str, str]) -> subprocess.Popen:
        from school.settings import REPO
        self.now[name] = subprocess.Popen(command, cwd=REPO, stdin=subprocess.PIPE, env=env, **QUIET)
        return self.now[name]

    def kill(self, name: str) -> None:
        """At once and with its children: the Python of a Windows environment is only a small starter."""
        import psutil
        one = self.now.pop(name)
        try:
            all_ = [*psutil.Process(one.pid).children(recursive=True), psutil.Process(one.pid)]
        except psutil.Error:
            all_ = []
        for p in all_:
            try:
                p.kill()
            except psutil.Error:
                pass
        one.wait(20)
        one.stdin.close()

    def end(self) -> None:
        for one in self.now.values():
            one.stdin.close()
        for one in self.now.values():
            try:
                one.wait(20)
            except subprocess.TimeoutExpired:
                one.kill()


@contextmanager
def own(o: argparse.Namespace):
    """A database and one or more services of its own. Yields the people, the place, the numbers of the processes, the database, and what accidents can do to all of it."""
    folder = Path(tempfile.gettempdir()) / f"school-load-{secrets.token_hex(5)}"
    folder.mkdir()
    for name in ("SCHOOL_DATABASE", "SCHOOL_DATABASE_OWNER", "SCHOOL_LIVE", "SCHOOL_BOX", "SCHOOL_PROXY", "SCHOOL_LINE", "TRAINER_FACE", "CLASSROOM_FACE"):
        os.environ.pop(name, None)
    avatar = f"http://127.0.0.1:{_port(9700)}" if o.face else "http://127.0.0.1:9"
    os.environ |= {"UAVATAR_SCHOOL_DATA": str(folder), "HOME_PRACTICE_SCHOOL": "0", "SCHOOL_DAILY": "0", "CLASSROOM_TEACHER": "module1" if o.face else "practice", "TRAINER_URL": avatar,
                   "UAVATAR_TRAINER_DATA": str(folder / "trainer")}  # never the real avatars of this PC
    from psycopg.conninfo import make_conninfo

    from school import __main__ as start
    from school import db, keys
    from school.settings import REPO
    last, programs = start.database_ends_with_me(), Programs()
    try:
        db.migrate()
        more = {"LOAD_FULL_WORK": "1"} if o.like_a_server else {}
        made = subprocess.run([sys.executable, "-m", "school.load.data", str(o.students), str(o.then), str(o.minutes if o.face else 0)], cwd=REPO, env=os.environ | start.UTF8 | more, capture_output=True, text=True,
                              encoding="utf-8", **QUIET)
        if made.returncode:
            raise RuntimeError(made.stderr[-3000:])
        people = json.loads(made.stdout.strip().splitlines()[-1])
        env = os.environ | start.UTF8 | {"SCHOOL_DATABASE": make_conninfo(db.owner(), user=db.SERVICE)}
        name = ""
        if o.like_a_server:
            name = "school.load.example"
            keys.make(folder / "keys.env")
            env |= dict(line.split("=", 1) for line in (folder / "keys.env").read_text("ascii").splitlines()) | {"SCHOOL_LIVE": "1", "SCHOOL_HOST": name}
        ports = []

        def service(n: int) -> subprocess.Popen:
            return programs.start(f"service {n}", [sys.executable, "-c", start.SERVICE], env | {"SCHOOL_PORT": str(ports[n]), "MACHINES_WATCH": "0" if n else "1"})

        def face() -> None:
            one = programs.start("avatar", [sys.executable, "-m", "school.load.face", avatar.rpartition(":")[2]], env)
            _wait([one], [int(avatar.rpartition(":")[2])], "", "/avatars/eitan")
        if o.face:
            face()
            _money(db, True)
        for n in range(o.copies):
            ports.append(_port(9401 + 60 * n))
            service(n)
        services = [programs.now[f"service {n}"] for n in range(o.copies)]
        _wait(services, ports, name)
        from .wire import Place
        crew = accidents.Crew(lambda: programs.kill("avatar"), face, lambda on: _card(avatar, on), lambda on: _money(db, on), lambda: programs.kill("service 0"), lambda: _wait([service(0)], ports[:1], name))
        yield people, Place("127.0.0.1", tuple(ports), name=name), lambda: [p.pid for n, p in list(programs.now.items()) if n.startswith("service")], db, crew
    finally:
        programs.end()
        db.close()
        last.stdin.close()
        last.wait(60)
        for _ in range(20):
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                break
            time.sleep(0.5)


def _card(avatar: str, on: bool) -> None:
    import httpx
    httpx.post(f"{avatar}/{'live' if on else 'die'}", timeout=5, trust_env=False).raise_for_status()


def _money(db, on: bool) -> None:  # noqa: ANN001
    """The switch of the operator with one place for a stand-in card, as `PUT /machines/places` sets it. Invented money: one for each second. `on` False: more is spent than the hour allows."""
    with db.pool().connection() as c:
        c.execute("""update machines.place_rule set is_on = true, provider = 'practice', places = 1, idle_seconds = 60, longest_minutes = 120, hour_price = %(price)s, per_hour = %(hour)s,
                     per_day = 1000000, per_month = 1000000""", {"price": 3600 if on else 1, "hour": 100_000 if on else 1})


def _wait(services: list, ports: list[int], name: str, path: str = "/health") -> None:
    import httpx
    until = time.monotonic() + 180
    for s, port in zip(services, ports):
        while True:
            if s.poll() is not None:
                raise RuntimeError("the service ended by itself")
            try:
                if httpx.get(f"http://127.0.0.1:{port}{path}", timeout=3, trust_env=False).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > until:
                raise TimeoutError("the service does not answer")
            time.sleep(0.3)


class Watcher(threading.Thread):
    """What the services and the database need of this PC, once a second; and the end when the memory becomes short."""

    def __init__(self, pids: Callable[[], list[int]], database=None) -> None:  # noqa: ANN001
        super().__init__(daemon=True)
        import psutil
        self.pids, self.psutil, self.database, self.over, self.seen, self.short = pids, psutil, database, threading.Event(), [], False
        self.stop = lambda: None

    def _services(self) -> list:
        # with the children: the Python of a Windows environment is only a small starter, and the marking processes belong to the service too
        try:
            return [q for p in self.pids() for q in (self.psutil.Process(p), *self.psutil.Process(p).children(recursive=True))]
        except self.psutil.Error:
            return []

    def run(self) -> None:
        cpu = lambda all_: sum(sum(p.cpu_times()[:2]) for p in all_)
        services, spent, at = [], 0.0, 0.0
        while not self.over.wait(1.0):
            if free() < TO_GO_ON:
                self.short = True
                self.stop()
                return
            try:
                if not services:  # the first time, and after an accident has killed them
                    services, at = self._services(), time.monotonic()
                    spent = cpu(services)
                    continue
                now, when = cpu(services), time.monotonic()
                row = {"processors": (now - spent) / (when - at), "megabytes": sum(p.memory_info().rss for p in services) / 2**20, "threads": sum(p.num_threads() for p in services),
                       "pc": self.psutil.cpu_percent(), "free": free()}
                spent, at = now, when
                if self.database:
                    with self.database.pool().connection() as c:
                        n = c.execute("""select count(*) filter (where state <> 'idle') as busy, count(*) as open from pg_stat_activity
                                         where usename = %s""", (self.database.SERVICE,)).fetchone()
                        row |= {"lines": n["open"], "busy_lines": n["busy"]}
                self.seen.append(row)
            except self.psutil.Error:
                services = []

    def most(self) -> dict:
        if not self.seen:
            return {}
        out = {k: round(max(r.get(k, 0) for r in self.seen), 1) for k in ("processors", "megabytes", "threads", "pc", "lines", "busy_lines")}
        return out | {"processors_middle": round(sorted(r["processors"] for r in self.seen)[len(self.seen) // 2], 2), "free_least": round(min(r["free"] for r in self.seen), 1)}


async def go(o: argparse.Namespace, people: dict, place, watcher: Watcher | None, crew: accidents.Crew | None = None):  # noqa: ANN001, ANN201
    """The lesson, and after it, if it is wanted, the one of the next class."""
    from . import people as p
    from .numbers import Book
    book, loop = Book(), asyncio.get_running_loop()
    groups, first = [p.Group(g) for g in people["classes"]], -(-o.students // 30)

    # a service that is killed cuts its lines: whoever had one counts it, and the loop itself need not tell it again
    loop.set_exception_handler(lambda l, c: None if (o.accidents or o.cuts) and isinstance(c.get("exception"), ConnectionError) else l.default_exception_handler(c))

    async def days() -> None:
        async def meanwhile(day, teacher, all_) -> None:  # noqa: ANN001
            await accidents.go(o.accidents, crew, day, teacher, all_, book.accidents)
        book.cuts = cuts.Cuts(o.cuts, o.seed) if o.cuts else None
        await p.spend(p.Day(place, book, o.minutes * 60, o.arrive, face=o.face, cuts=book.cuts), groups[:first], meanwhile if o.accidents else book.cuts and book.cuts.go)
        if groups[first:]:
            book.before, book.second = Counter(book.pictures), True
            await p.spend(p.Day(place, book, min(120.0, o.minutes * 60), o.arrive, face=o.face), groups[first:])
    began, work = time.perf_counter(), asyncio.create_task(days())
    if watcher:
        watcher.stop = lambda: loop.call_soon_threadsafe(work.cancel)

    async def own_loop() -> None:
        """How late this program itself is: when it is slow, the numbers of the service are too high."""
        while True:
            began = time.perf_counter()
            await asyncio.sleep(0.1)
            book.note("loop of this program", time.perf_counter() - began - 0.1)
    look = asyncio.create_task(own_loop())
    try:
        await work
    except asyncio.CancelledError:
        pass
    book.lasted = time.perf_counter() - began
    look.cancel()
    return book


def about_this_pc() -> dict:
    import psutil
    return {"system": f"{platform.system()} {platform.release()}", "processor": platform.processor(), "cores": psutil.cpu_count(logical=False), "threads": psutil.cpu_count(),
            "memory_gb": round(psutil.virtual_memory().total / 2**30, 1), "busy_before_percent": psutil.cpu_percent(2.0), "free_before_gb": round(free(), 1)}


def told(o: argparse.Namespace, book, watcher: Watcher | None, pc: dict, began: str) -> dict:  # noqa: ANN001
    rows = book.rows()
    seconds, every = max(1.0, book.lasted), book.all(*LINES)
    return {"at": began, "students": o.students, "classes": -(-o.students // 30), "copies": o.copies, "minutes": o.minutes, "lasted_minutes": round(book.lasted / 60, 1), "arrive": o.arrive, "like_a_server": o.like_a_server, "pc": pc,
            "stopped_for_memory": bool(watcher and watcher.short), **_shown(o, book), "all_calls": every | {"a_second": round(every["n"] / seconds, 1)}, "most": watcher.most() if watcher else {}, "calls": rows}


def _shown(o: argparse.Namespace, book) -> dict:  # noqa: ANN001
    """His face on the screens, and what the accidents did. The megabits are those of the pictures alone, over the time of the run."""
    if not o.face:
        return {}
    after = book.pictures["half"] - book.before["half"] if book.second else 0
    return {"then": o.then, "then_came": book.second, "face": {"large": book.pictures["full"], "small": book.pictures["half"], "small_of_the_second_class": after,
                                     "megabits_a_second": round((book.pictures["full bytes"] + book.pictures["half bytes"]) * 8 / 1e6 / max(1.0, book.lasted), 1)},
            "accidents": [vars(a) | {"good": a.good} for a in book.accidents]}


def as_text(said: dict) -> str:
    from .numbers import table
    pc, all_, most = said["pc"], said["all_calls"], said["most"]
    lines = [f"{said['students']} students in {said['classes']} classes, a lesson of {said['minutes']:g} minutes, everybody signs in within {said['arrive']:g} s, {said['copies']} service(s)"
             + (", settings of a server" if said["like_a_server"] else "") + f". {said['at']}.",
             f"{pc['processor']}, {pc['cores']} cores, {pc['memory_gb']} GB; before the start {pc['busy_before_percent']:.0f} % busy, {pc['free_before_gb']} GB free." if pc else "",
             f"STOPPED after {said['lasted_minutes']:g} minutes: this PC had less than 1.5 GB of free memory." if said["stopped_for_memory"] else "",
             f"All calls: {all_['n']}, {all_['a_second']} a second, middle {all_['middle']:.0f} ms, 95 of 100 within {all_['p95']:.0f} ms, slowest {all_['most']:.0f} ms, {all_['wrong']} mistakes.",
             _about_the_face(said) if "face" in said else "",
             cuts.line(said["cuts"]) if "cuts" in said else "",
             f"The service: {most['processors_middle']} processors in the middle, {most['processors']} at most, {most['megabytes']:.0f} MB, {most['threads']:.0f} threads, {most.get('lines', 0):.0f} lines to the database, "
             f"{most.get('busy_lines', 0):.0f} busy at once. This PC {most['pc']:.0f} % busy at most, {most['free_least']} GB free at least." if most else ""]
    return "\n".join([*filter(None, lines), "", *([accidents.line(accidents.Told(**{k: v for k, v in a.items() if k != "good"})) for a in said.get("accidents", [])] + [""] if said.get("accidents") else []),
                      "Milliseconds:", "", table(said["calls"])])


def _about_the_face(said: dict) -> str:
    f = said["face"]
    return (f"His face, from a stand-in: {f['large']} large and {f['small']} small pictures reached the screens, {f['megabits_a_second']} megabits a second over the whole time."
            + ("" if not said["then"] else f" The second class of {said['then']} students came afterwards and got {f['small_of_the_second_class']} small ones." if said["then_came"]
               else f" The second class of {said['then']} students did not come."))


def main(words: list[str] | None = None) -> int:
    from school import prepare
    o = wanted(words)
    if Path(sys.prefix).resolve() != prepare.folder().resolve() and prepare.ready():
        return subprocess.call([prepare.python(), "-X", "utf8", "-m", "school.load", *(words or sys.argv[1:])], cwd=Path(__file__).resolve().parents[2])
    if free() < (TO_BEGIN if o.students >= 300 else TO_GO_ON + 0.3):
        print(f"Not now: only {free():.1f} GB of memory are free.")
        return 3
    from .people import now
    pc, began = about_this_pc(), now()
    if o.to:
        from .wire import Place
        to = urlsplit(o.to)
        place, people = Place(to.hostname, (to.port or (443 if to.scheme == "https" else 80),), to.scheme == "https", to.netloc, to.path.rstrip("/")), json.loads(o.people.read_text("utf-8").strip().splitlines()[-1])
        said = told(o, asyncio.run(go(o, people, place, None)), None, pc, began)
    else:
        with own(o) as (people, place, pids, db, crew):
            watcher = Watcher(pids, db)
            watcher.start()
            try:
                book = asyncio.run(go(o, people, place, watcher, crew))
            finally:
                watcher.over.set()
                watcher.join(5)
            said = told(o, book, watcher, pc, began) | ({"cuts": book.cuts.judged(db)} if o.cuts else {})
    text = as_text(said)
    print(text)
    if o.write:
        o.write.parent.mkdir(parents=True, exist_ok=True)
        o.write.write_text(json.dumps(said, indent=1), "utf-8")
        o.write.with_suffix(".md").write_text(text + "\n", "utf-8")
    if said["stopped_for_memory"]:  # neither good nor bad: it did not come to its end
        return 2
    if any(not a["good"] for a in said.get("accidents", ())) or len(said.get("accidents", ())) < len(o.accidents) or (o.then and o.face and not said["face"]["small_of_the_second_class"]):
        return 1
    if o.cuts:  # the calls that were cut are the thing itself; any other mistake counts
        return 0 if said["cuts"]["good"] and not any(k not in ("ConnectionResetError", "cut", "broke") for r in said["calls"] for k in r["wrong"]) else 1
    if "service" in o.accidents:  # the calls that were on their way when it was killed break: that is the accident itself
        return 0
    return 1 if any(k not in ("ConnectionResetError",) for r in said["calls"] for k in r["wrong"]) else 0


if __name__ == "__main__":
    sys.exit(main())
