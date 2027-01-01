"""A school day with many students, by program (module 15, task 15.3; PDF 13):

    python -m school.load --students 30 --minutes 2        30, 300 or 1000 invented students in classes of 30, with their teachers and the big screens
    python -m school.load --students 300 --copies 2        two copies of the service side by side on one database
    python -m school.load --students 30 --like-a-server    with the settings of a server: the full work for a password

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
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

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
    p.add_argument("--write", type=Path)
    p.add_argument("--to", default="")
    p.add_argument("--people", type=Path)
    p.add_argument("--other-computer", default="")
    o = p.parse_args(words)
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


@contextmanager
def own(o: argparse.Namespace):
    """A database and one or more services of its own. Yields the people, the place, and the numbers of the processes."""
    folder = Path(tempfile.gettempdir()) / f"school-load-{secrets.token_hex(5)}"
    folder.mkdir()
    for name in ("SCHOOL_DATABASE", "SCHOOL_DATABASE_OWNER", "SCHOOL_LIVE", "SCHOOL_BOX", "SCHOOL_PROXY"):
        os.environ.pop(name, None)
    os.environ |= {"UAVATAR_SCHOOL_DATA": str(folder), "HOME_PRACTICE_SCHOOL": "0", "SCHOOL_DAILY": "0", "CLASSROOM_TEACHER": "practice", "TRAINER_URL": "http://127.0.0.1:9",
                   "UAVATAR_TRAINER_DATA": str(folder / "trainer")}  # never the real avatars of this PC
    from psycopg.conninfo import make_conninfo

    from school import __main__ as start
    from school import db, keys
    from school.settings import REPO
    last, services = start.database_ends_with_me(), []
    try:
        db.migrate()
        more = {"LOAD_FULL_WORK": "1"} if o.like_a_server else {}
        made = subprocess.run([sys.executable, "-m", "school.load.data", str(o.students)], cwd=REPO, env=os.environ | start.UTF8 | more, capture_output=True, text=True, encoding="utf-8", **QUIET)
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
        for n in range(o.copies):
            ports.append(_port(9401 + 60 * n))
            services.append(subprocess.Popen([sys.executable, "-c", start.SERVICE], cwd=REPO, stdin=subprocess.PIPE, env=env | {"SCHOOL_PORT": str(ports[-1]), "MACHINES_WATCH": "0" if n else "1"}, **QUIET))
        _wait(services, ports, name)
        from .wire import Place
        yield people, Place("127.0.0.1", tuple(ports), name=name), [s.pid for s in services], db
    finally:
        for s in services:
            s.stdin.close()
        for s in services:
            try:
                s.wait(20)
            except subprocess.TimeoutExpired:
                s.kill()
        db.close()
        last.stdin.close()
        last.wait(60)
        for _ in range(20):
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                break
            time.sleep(0.5)


def _wait(services: list, ports: list[int], name: str) -> None:
    import httpx
    until = time.monotonic() + 180
    for s, port in zip(services, ports):
        while True:
            if s.poll() is not None:
                raise RuntimeError("the service ended by itself")
            try:
                if httpx.get(f"http://127.0.0.1:{port}/health", timeout=3).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > until:
                raise TimeoutError("the service does not answer")
            time.sleep(0.3)


class Watcher(threading.Thread):
    """What the services and the database need of this PC, once a second; and the end when the memory becomes short."""

    def __init__(self, pids: list[int], database=None) -> None:  # noqa: ANN001
        super().__init__(daemon=True)
        import psutil
        # with the children: the Python of a Windows environment is only a small starter, and the marking processes belong to the service too
        self.services = [q for p in pids for q in (psutil.Process(p), *psutil.Process(p).children(recursive=True))]
        self.psutil, self.database, self.over, self.seen, self.short = psutil, database, threading.Event(), [], False
        self.stop = lambda: None

    def run(self) -> None:
        cpu = lambda all_: sum(sum(p.cpu_times()[:2]) for p in all_)
        spent, at = cpu(self.services), time.monotonic()
        while not self.over.wait(1.0):
            if free() < TO_GO_ON:
                self.short = True
                self.stop()
                return
            try:
                now, when = cpu(self.services), time.monotonic()
                row = {"processors": (now - spent) / (when - at), "megabytes": sum(p.memory_info().rss for p in self.services) / 2**20, "threads": sum(p.num_threads() for p in self.services),
                       "pc": self.psutil.cpu_percent(), "free": free()}
                spent, at = now, when
                if self.database:
                    with self.database.pool().connection() as c:
                        n = c.execute("""select count(*) filter (where state <> 'idle') as busy, count(*) as open from pg_stat_activity
                                         where usename = %s""", (self.database.SERVICE,)).fetchone()
                        row |= {"lines": n["open"], "busy_lines": n["busy"]}
                self.seen.append(row)
            except self.psutil.Error:
                return

    def most(self) -> dict:
        if not self.seen:
            return {}
        out = {k: round(max(r.get(k, 0) for r in self.seen), 1) for k in ("processors", "megabytes", "threads", "pc", "lines", "busy_lines")}
        return out | {"processors_middle": round(sorted(r["processors"] for r in self.seen)[len(self.seen) // 2], 2), "free_least": round(min(r["free"] for r in self.seen), 1)}


async def go(o: argparse.Namespace, people: dict, place, watcher: Watcher | None):  # noqa: ANN001, ANN201
    from . import people as p
    from .numbers import Book
    book = Book()
    day, loop = p.Day(place, book, o.minutes * 60, o.arrive), asyncio.get_running_loop()
    work = asyncio.create_task(p.spend(day, [p.Group(g) for g in people["classes"]]))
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
    look.cancel()
    return book


def about_this_pc() -> dict:
    import psutil
    return {"system": f"{platform.system()} {platform.release()}", "processor": platform.processor(), "cores": psutil.cpu_count(logical=False), "threads": psutil.cpu_count(),
            "memory_gb": round(psutil.virtual_memory().total / 2**30, 1), "busy_before_percent": psutil.cpu_percent(2.0), "free_before_gb": round(free(), 1)}


def told(o: argparse.Namespace, book, watcher: Watcher | None, pc: dict, began: str) -> dict:  # noqa: ANN001
    rows = book.rows()
    seconds = o.arrive + o.minutes * 60
    every = book.all(*LINES)
    return {"at": began, "students": o.students, "classes": -(-o.students // 30), "copies": o.copies, "minutes": o.minutes, "arrive": o.arrive, "like_a_server": o.like_a_server, "pc": pc,
            "stopped_for_memory": bool(watcher and watcher.short), "all_calls": every | {"a_second": round(every["n"] / seconds, 1)}, "most": watcher.most() if watcher else {}, "calls": rows}


def as_text(said: dict) -> str:
    from .numbers import table
    pc, all_, most = said["pc"], said["all_calls"], said["most"]
    lines = [f"{said['students']} students in {said['classes']} classes, a lesson of {said['minutes']:g} minutes, everybody signs in within {said['arrive']:g} s, {said['copies']} service(s)"
             + (", settings of a server" if said["like_a_server"] else "") + f". {said['at']}.",
             f"{pc['processor']}, {pc['cores']} cores, {pc['memory_gb']} GB; before the start {pc['busy_before_percent']:.0f} % busy, {pc['free_before_gb']} GB free." if pc else "",
             "STOPPED: this PC had less than 1.5 GB of free memory." if said["stopped_for_memory"] else "",
             f"All calls: {all_['n']}, {all_['a_second']} a second, middle {all_['middle']:.0f} ms, 95 of 100 within {all_['p95']:.0f} ms, slowest {all_['most']:.0f} ms, {all_['wrong']} mistakes.",
             f"The service: {most['processors_middle']} processors in the middle, {most['processors']} at most, {most['megabytes']:.0f} MB, {most['threads']:.0f} threads, {most.get('lines', 0):.0f} lines to the database, "
             f"{most.get('busy_lines', 0):.0f} busy at once. This PC {most['pc']:.0f} % busy at most, {most['free_least']} GB free at least." if most else ""]
    return "\n".join([*filter(None, lines), "", "Milliseconds:", "", table(said["calls"])])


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
        with own(o) as (people, place, pids, db):
            watcher = Watcher(pids, db)
            watcher.start()
            try:
                book = asyncio.run(go(o, people, place, watcher))
            finally:
                watcher.over.set()
                watcher.join(5)
            said = told(o, book, watcher, pc, began)
    text = as_text(said)
    print(text)
    if o.write:
        o.write.parent.mkdir(parents=True, exist_ok=True)
        o.write.write_text(json.dumps(said, indent=1), "utf-8")
        o.write.with_suffix(".md").write_text(text + "\n", "utf-8")
    return 2 if said["stopped_for_memory"] else 1 if any(k not in ("ConnectionResetError",) for r in said["calls"] for k in r["wrong"]) else 0


if __name__ == "__main__":
    sys.exit(main())
