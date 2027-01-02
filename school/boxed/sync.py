"""The box and the centre (module 9, task 9.2). First up, then down: what happened here is safe over there before anything here is taken away.

- up: rows that the centre has not named yet, at most 200 in one round. Only what it names as saved (or had already) counts as saved; an answer that got lost on the way is asked for again.
- down: what changed for the classes of this room, and the list of all that belongs here. What is not in the list goes, but only when nothing waits any more.
- clean: lessons that are saved and older than the agreed days go from the disk.
- lessons: the files of the lesson packages, each loaded once, encrypted, in pieces; a broken download goes on where it stopped.

Nothing here decides who wins: every row has one place where it changes (school/modules/box/rows.py).
"""
from __future__ import annotations

import logging
import shutil
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psycopg

from school import db
from school.modules.box import rows as r

from . import seal

log = logging.getLogger("school.boxed")
ROWS, BYTES = 200, 700_000  # of one round up
HERE = Path(__file__).parent


class Away(Exception):
    """The centre did not answer: no line, or it is not there. Nothing is lost; it comes again."""


class Blocked(Exception):
    """The school has blocked this box: everything here goes."""


class NoPlan(Exception):
    """The school has no classes without internet (any more): no new packages. What lies here stays, and everything else goes on: up, down and clean. Its text is the code of the centre."""


class Unknown(Exception):
    """The centre does not know this key (any more): a new code was made for this box. Nothing is deleted for it; the box waits for a person."""


class Centre:
    def __init__(self, url: str, name: str = "", secret: str = "", timeout: float = 20) -> None:
        part = urlsplit(url)
        if part.scheme != "https" and part.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("The line to the centre has to be encrypted: the address begins with https://")
        self.http = httpx.Client(base_url=url.rstrip("/"), timeout=httpx.Timeout(timeout, connect=6), headers={"X-Box-Key": f"{name}.{secret}"} if secret else {})

    def _said(self, answer: httpx.Response) -> dict:
        try:
            said = answer.json() if answer.headers.get("content-type", "").startswith("application/json") else {}
        except ValueError as e:
            raise Away("broken answer") from e
        if answer.status_code == 403 and isinstance(said, dict) and said.get("code") == "box_blocked":
            raise Blocked
        if answer.status_code == 403 and isinstance(said, dict) and said.get("code") in ("not_in_plan", "licence_over"):
            raise NoPlan(said["code"])
        if answer.status_code == 401:
            raise Unknown
        if answer.status_code >= 400:  # also 403 school_stopped: it waits until the school is open again
            raise Away(f"{answer.status_code} {said.get('code', '') if isinstance(said, dict) else ''}".strip())
        return said

    def post(self, path: str, body: dict) -> dict:
        try:
            return self._said(self.http.post(path, json=body))
        except httpx.HTTPError as e:
            raise Away(type(e).__name__) from e

    def get(self, path: str) -> dict:
        try:
            return self._said(self.http.get(path))
        except httpx.HTTPError as e:
            raise Away(type(e).__name__) from e

    def file(self, avatar: str, path: str, begin: int, take: Callable[[bytes], object]) -> None:
        """The rest of a file from this byte on."""
        try:
            with self.http.stream("GET", "/box/centre/file", params={"avatar": avatar, "path": path}, headers={"Range": f"bytes={begin}-"} if begin else {}) as answer:
                if answer.status_code == 416:
                    return  # all of it is here already
                if answer.status_code >= 400:
                    answer.read()
                    self._said(answer)
                if begin and answer.status_code != 206:
                    raise Away("the file came from its beginning")
                for piece in answer.iter_bytes(65536):
                    take(piece)
        except httpx.HTTPError as e:
            raise Away(type(e).__name__) from e


def prepare(name: str, school: str) -> None:
    """The tables that only a box has."""
    with db.pool().connection() as c:
        c.execute((HERE / "box.sql").read_text("utf-8"))
        c.execute("insert into boxed.state (name, school) values (%s, %s) on conflict (one) do update set name = excluded.name, school = excluded.school, line = false", (name, school))


class Sync:
    def __init__(self, centre: Centre, folder: Path, key: seal.Key, disk: str = "unknown", version: str = "") -> None:
        self.centre, self.folder, self.key, self.disk, self.version = centre, folder, key, disk, version
        self.keep_days = 14

    # ---- up

    def waiting(self, c: psycopg.Connection) -> tuple[int, int]:
        """How many rows still wait, and how many the centre refused."""
        n = sum(c.execute(f"select count(*) as n from {u.table} x left join boxed.sent s on s.of_table = %s and s.row_id = x.id where s.changed_at is distinct from x.changed_at", (u.table,)).fetchone()["n"] for u in r.UP)
        return n, c.execute("select count(*) as n from boxed.sent where no <> ''").fetchone()["n"]

    def _word(self, waiting: int, refused: int) -> dict:
        return {"now": datetime.now(UTC).isoformat(), "waiting": waiting, "refused": refused, "disk": self.disk, "version": self.version}

    def up(self) -> int:
        """Everything that waits, round after round. It stops when a round brings nothing forward (all of it has to wait for something). Gives back how many rows were named as saved."""
        named, later = 0, set()
        while True:
            with db.pool().connection() as c:
                all_, refused = self.waiting(c)
                batch, times, left, size = {}, {}, ROWS, 0
                for u in r.UP:
                    for row in r.waiting(c, u, left + len(later)) if left > 0 else []:
                        if (u.table, row["id"]) in later or left <= 0 or (size and size + r.size(row["row"]) > BYTES):
                            continue
                        size, left = size + r.size(row["row"]), left - 1
                        batch.setdefault(u.table, []).append(row["row"])
                        times[u.table, row["id"]] = row["at"]
            if not batch:
                return named
            said = self.centre.post("/box/centre/up", self._word(all_ - len(times), refused) | {"rows": batch})
            with db.pool().connection() as c:
                done = [(t, i, times[t, i], "") for kind in ("saved", "had") for t, found in said[kind].items() for i in found if (t, i) in times]
                no = [(t, i, times[t, i], code) for t, found in said["refused"].items() for i, code in found.items() if (t, i) in times]
                with c.cursor() as many:  # with the time that the row had when it was sent: if it has changed meanwhile, it waits again
                    many.executemany("insert into boxed.sent (of_table, row_id, changed_at, no) values (%s, %s, %s, %s) on conflict (of_table, row_id) do update set changed_at = excluded.changed_at, no = excluded.no", done + no)
            for _, _, _, code in no:
                log.warning("box: a row was refused by the centre: %s", code)
            named += len(done)
            later |= {(t, i) for t, found in said["later"].items() for i in found}
            if not done and not no and not said["later"]:
                return named  # the centre named nothing of it: it comes with the next round

    # ---- down

    def down(self) -> int:
        """Gives back how many rows came or went."""
        with db.pool().connection() as c:
            got = {x["of_table"]: x for x in c.execute("select * from boxed.got").fetchall()}
            n, refused = self.waiting(c)
        at = {}
        for d in r.DOWN:
            g = got.get(d.table)
            # what was written while the last round was read has a time from just before it: a little is asked for twice, until it is old enough
            at[d.table] = (None, None) if not g or not g["at"] else (g["at"], g["after"]) if g["at"] <= g["asked"] - r.AGAIN else (g["asked"] - r.AGAIN, None)
        want, moved, asked, before = {}, 0, None, None
        while True:
            with db.pool().connection() as c:
                have = {d.table: {"at": at[d.table][0] and at[d.table][0].isoformat(), "after": at[d.table][1] and str(at[d.table][1]), "mark": r.ids(c, d)[0], "want": want.get(d.table, [])[:400]} for d in r.DOWN}
            said = self.centre.post("/box/centre/down", self._word(n, refused) | {"have": have})
            asked = asked or datetime.fromisoformat(said["time"])
            self.keep_days = said["keep_days"]
            with db.pool().connection() as c:
                went, came, want = self._store(c, said["tables"])
                c.execute("update boxed.state set room = %s", (said["room"],))
                moved += went + came
                for t, out in said["tables"].items():
                    if out["at"]:
                        at[t] = (datetime.fromisoformat(out["at"]), out["after"])
                        c.execute("""insert into boxed.got (of_table, at, after, asked) values (%s, %s, %s, %s)
                                     on conflict (of_table) do update set at = excluded.at, after = excluded.after, asked = excluded.asked""", (t, *at[t], asked))
            if not said["more"] and (not want or want == before):
                break
            before = want
        with db.pool().connection() as c:
            c.execute("update boxed.got set asked = %s", (asked,))
        return moved

    def _store(self, c: psycopg.Connection, tables: dict) -> tuple[int, int, dict]:
        """In one transaction: first what goes, then what comes. Nothing goes as long as anything here waits to be saved."""
        went, came, want = 0, 0, {}
        free = self.waiting(c)[0] == 0
        for d in reversed(r.DOWN):
            out = tables.get(d.table)
            if not out or out["ids"] is None:
                continue
            here, there = set(r.ids(c, d)[1]), set(out["ids"])
            if missing := there - here - {str(x["id"]) for x in out["rows"] if "id" in x}:
                want[d.table] = sorted(missing)
            for id in sorted(here - there) if free else []:
                try:
                    with c.transaction():
                        went += c.execute(f"delete from {d.table} x where {d.key} = %s::uuid" + (f" and not ({d.own})" if d.own else ""), (id,)).rowcount
                except psycopg.errors.ForeignKeyViolation:
                    pass  # something that was held here still belongs to it; both go together when they are old enough
        c.execute("set local session_replication_role = replica")
        for d in r.DOWN:
            if (out := tables.get(d.table)) and out["rows"]:
                try:
                    with c.transaction():
                        came += r.put(c, d, out["rows"])
                except psycopg.errors.UniqueViolation:  # the old row with the same name is still here and goes with the next round: one by one what fits
                    for row in out["rows"]:
                        try:
                            with c.transaction():
                                came += r.put(c, d, [row])
                        except psycopg.errors.UniqueViolation:
                            log.info("box: a row of %s waits for the next round", d.table)
                if d.table in r.UPS:  # it came from the centre: it need not go back
                    c.execute(f"""insert into boxed.sent (of_table, row_id, changed_at) select %s, x.id, x.changed_at from {d.table} x where x.id = any(%s::uuid[]) {f'and not ({d.own})' if d.own else ''}
                                  on conflict (of_table, row_id) do update set changed_at = excluded.changed_at, no = ''""", (d.table, [x["id"] for x in out["rows"]]))
        c.execute("set local session_replication_role = origin")
        return went, came, want

    # ---- clean

    def clean(self) -> int:
        """Lessons that the centre has, older than the agreed days. What it refused stays until somebody has looked at it."""
        old = datetime.now(UTC) - timedelta(days=self.keep_days)
        with db.pool().connection() as c:
            if self.waiting(c)[0]:
                return 0
            n = c.execute("""delete from core.session s where s.state = 'ended' and s.ended_at < %s and not exists (
                               select from boxed.sent b where b.no <> '' and b.row_id in (select id from core.event where session_id = s.id union all select id from classroom.participant where session_id = s.id
                                 union all select id from classroom.question where session_id = s.id union all select s.id))""", (old,)).rowcount
            n += c.execute("""delete from learning.quiz z where z.place = 'class' and z.state = 'closed' and z.closed_at < %s and not exists (
                                select from boxed.sent b where b.no <> '' and b.row_id in (select id from learning.answer where quiz_id = z.id union all select z.id))""", (old,)).rowcount
            for u in r.UP:
                if u.old:
                    last = f" and x.n < (select max(n) from {u.table})" if u.table == "core.audit" else ""  # the chain of the log goes on behind its last line
                    n += c.execute(f"delete from {u.table} x where x.{u.old} < %s{last} and not exists (select from boxed.sent b where b.of_table = %s and b.row_id = x.id and b.no <> '')", (old, u.table)).rowcount
                c.execute(f"delete from boxed.sent s where s.of_table = %s and not exists (select from {u.table} x where x.id = s.row_id)", (u.table,))
            c.execute("delete from core.tombstone")  # only the centre tells others what is gone
            c.execute("delete from boxed.round where at < now() - interval '30 days'")
            return n

    # ---- lessons

    def open_folder(self) -> Path:
        """Where the files lie open while the box runs: the class reads them there (UAVATAR_TRAINER_DATA). It goes when the box stops."""
        return self.folder / "open"

    def _sealed(self, sha256: str) -> Path:
        return self.folder / "store" / sha256

    def lessons(self) -> int:
        """Loads what is missing. Gives back how many files came."""
        found = self.centre.get("/box/centre/lessons")
        files = {(p["avatar"], f["path"]): f for p in found for f in p["files"]}
        with db.pool().connection() as c:
            c.execute("delete from boxed.file where (avatar, path) <> all(select * from unnest(%s::text[], %s::text[]))" if files else "delete from boxed.file", ([a for a, _ in files], [p for _, p in files]) if files else ())
            for (avatar, path), f in files.items():
                c.execute("""insert into boxed.file (avatar, path, sha256, bytes) values (%s, %s, %s, %s) on conflict (avatar, path)
                             do update set sha256 = excluded.sha256, bytes = excluded.bytes, here = boxed.file.here and boxed.file.sha256 = excluded.sha256""", (avatar, path, f["sha256"], f["bytes"]))
            missing = c.execute("select avatar, path, sha256, bytes from boxed.file where not here order by bytes, path").fetchall()
        n = 0
        try:
            for f in missing:
                self._load(f)
                n += 1
                with db.pool().connection() as c:
                    c.execute("update boxed.file set here = true where avatar = %s and path = %s and sha256 = %s", (f["avatar"], f["path"], f["sha256"]))
        finally:
            with db.pool().connection() as c:
                here = {(x["avatar"], x["path"]) for x in c.execute("select avatar, path from boxed.file where here").fetchall()}
                used = {x["sha256"] for x in c.execute("select sha256 from boxed.file").fetchall()}
                ready = sum(all((p["avatar"], f["path"]) in here for f in p["files"]) for p in found)
                c.execute("update boxed.state set lessons = %s, lessons_missing = %s", (ready, len(found) - ready))
        for file in (self.folder / "store").glob("*"):
            if file.name.split(".")[0] not in used:
                file.unlink()
        for file in (self.open_folder() / "avatars").rglob("*"):
            if file.is_file() and (file.relative_to(self.open_folder() / "avatars").parts[0], file.relative_to(self.open_folder() / "avatars").as_posix().split("/", 1)[1]) not in files:
                file.unlink()
        return n

    def _load(self, f: dict) -> None:
        import hashlib
        done, part = self._sealed(f["sha256"]), self._sealed(f["sha256"] + ".part")
        done.parent.mkdir(parents=True, exist_ok=True)
        if not done.exists():
            out = seal.Writer(part, self.key, f["sha256"], go_on=True)
            try:
                self.centre.file(f["avatar"], f["path"], out.have, out.write)
            except BaseException:
                out.stop()
                raise
            out.finish()
            made = hashlib.sha256()
            for piece in seal.pieces(part, self.key, f["sha256"]):
                made.update(piece)
            if made.hexdigest() != f["sha256"]:
                part.unlink()
                raise Away("a file came broken")  # or it changed in the centre while it was loaded: the next list has its new name
            part.replace(done)
        self.unpack(f)

    def unpack(self, f: dict) -> None:
        file = self.open_folder() / "avatars" / f["avatar"] / f["path"]
        root = (self.open_folder() / "avatars").resolve()
        if root not in file.resolve().parents:
            raise Away("a name that leads out of the folder")
        file.parent.mkdir(parents=True, exist_ok=True)
        part = file.with_name(file.name + ".part")
        with open(part, "wb") as out:
            for piece in seal.pieces(self._sealed(f["sha256"]), self.key, f["sha256"]):
                out.write(piece)
        part.replace(file)

    def unpack_all(self) -> int:
        """At the start of the box: the files of the lessons lie open from now until it stops."""
        shutil.rmtree(self.open_folder(), ignore_errors=True)
        with db.pool().connection() as c:
            files, n = c.execute("select avatar, path, sha256 from boxed.file where here").fetchall(), 0
        for f in files:
            try:
                self.unpack(f)
                n += 1
            except (seal.Broken, OSError):  # changed on the disk, or gone: it is loaded again
                self._sealed(f["sha256"]).unlink(missing_ok=True)
                with db.pool().connection() as c:
                    c.execute("update boxed.file set here = false where avatar = %s and path = %s", (f["avatar"], f["path"]))
        return n

    # ---- one round

    def round(self, down: bool = True, lessons: bool = False) -> bool:
        """Up, then down, then clean. False: the centre did not answer. Everything that happened here is written down here."""
        for way, work in (("up", self.up), ("down", self.down if down else None), ("clean", self.clean if down else None), ("lessons", self.lessons if lessons else None)):
            if work is None:
                continue
            began, n, wrong = time.perf_counter(), 0, ""
            try:
                n = work()
            except NoPlan as e:  # the centre is there and has said no: that is no broken line
                with db.pool().connection() as c:
                    last = c.execute("select wrong from boxed.round where way = %s order by id desc limit 1", (way,)).fetchone()
                if not last or last["wrong"] != str(e):  # once, and not with every look for new lessons
                    self._note(way, 0, began, str(e))
            except Away as e:
                wrong = str(e) or "no line"
            except (Blocked, Unknown) as e:
                self._note(way, 0, began, type(e).__name__.lower())
                raise
            if n or wrong:
                self._note(way, n, began, wrong)
            self.say(line=not wrong)
            if wrong:
                return False
        return True

    def _note(self, way: str, n: int, began: float, wrong: str) -> None:
        with db.pool().connection() as c:
            last = c.execute("select way, wrong, id from boxed.round order by id desc limit 1").fetchone()
            if wrong and last and last["way"] == way and last["wrong"] == wrong:
                return  # the same again: a whole day without line is one line in the log
            c.execute("insert into boxed.round (way, rows, ms, wrong) values (%s, %s, %s, %s)", (way, n, round((time.perf_counter() - began) * 1000), wrong))

    def say(self, line: bool | None = None) -> None:
        """How the box stands, for its pages."""
        with db.pool().connection() as c:
            n, refused = self.waiting(c)
            c.execute("update boxed.state set waiting = %s, refused = %s, disk = %s", (n, refused, self.disk))
            if line is not None:
                c.execute("update boxed.state set line = %s, tried = clock_timestamp(), last = case when %s then clock_timestamp() else last end", (line, line))
