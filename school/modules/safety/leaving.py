"""The end of a contract (task 14.5): first one file with everything of the school, then its deletion, with two yeses, a waiting time and a proof.

The office of the school:
    GET  /safety/leaving              the file with everything (is there one, until when), and how far the end is
    POST /safety/leaving/file         make the file; the keeper does it (school/keeper.py)
    POST /safety/leaving/file/take    take it away; the own password once more, because it is everything
    POST /safety/leaving              the contract ends: the name of the school typed, and the password. Not before the file is there
    POST /safety/leaving/stop         no, it goes on
UAvatar:
    GET  /safety/leavings             which schools end, and the proofs of those that ended
    POST /safety/leavings/{id}/yes    the second yes, with the word DELETE: from now it waits WAIT days
    POST /safety/leavings/{id}/no     it does not end
    POST /safety/leavings/{id}/now    when the days are over: now and not in the next night (a PC has no night)

Nobody deletes a school alone, nobody can shorten the wait below a week (the database itself refuses it), and the service cannot delete a school at all: only the keeper can.
What stays: the line of the school without anybody in it, its licences and invoices (the law wants them for years), and the proof. The sealed copies still hold the school until the
last one from before is thinned out; the proof says that day, and a copy that comes back before loses the school again at once (backup.py, forget_again).
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import threading
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import backup, db, events, keeper, keys, vault
from school.languages import direction
from school.offers import ask
from school.people import Person, need
from school.problems import Refused
from school.settings import data

from . import datamap, words
from .care import uavatar

router = APIRouter()
WAIT = timedelta(days=30)
FILE_DAYS = 7  # the file with everything lies here so long, sealed; then it is made anew
STAYS = ("core.school", "licences.licence", "licences.invoice", "safety.leaving")
OFFICE = need("school_admin")


class NotYet(keeper.Told):
    """It is not time, or something that has to be there is not: nothing was deleted."""


# ---- the calls of the office

class TheFile(BaseModel):
    state: Literal["none", "making", "ready", "failed"]
    at: datetime | None = None
    until: datetime | None = None
    rows: int = 0
    files: int = 0
    bytes: int = 0


class End(BaseModel):
    id: UUID
    state: Literal["asked", "waiting", "stopped", "done"]
    asked_at: datetime
    asked_name: str
    due_at: datetime | None


class Leaving(BaseModel):
    school: str
    wait_days: int
    file: TheFile
    end: End | None  # only one that runs


class Sure(BaseModel):
    password: str = Field(default="", max_length=200)


class Ends(Sure):
    name: str = Field(max_length=200)


def _task(school: str) -> dict | None:
    """The newest wish for the file of this school. core.task belongs to UAvatar's role, so the school is named here: always the one of the person who asks, never one from a call."""
    with db.platform() as c:
        return c.execute("select id, state, asked_at, ended_at, said from core.task where kind = 'school_file' and about = %s order by asked_at desc limit 1", (school,)).fetchone()


def _place(school: str) -> Path:
    return data() / "exports" / str(UUID(school))


def _file(school: str) -> TheFile:
    t = _task(school)
    if not t:
        return TheFile(state="none")
    if t["state"] in ("asked", "running"):
        return TheFile(state="making", at=t["asked_at"])
    if t["state"] == "failed":
        return TheFile(state="failed", at=t["ended_at"])
    until = t["ended_at"] + timedelta(days=FILE_DAYS)
    if until < datetime.now(UTC) or not (_place(school) / t["said"]["name"]).is_file():
        return TheFile(state="none")
    return TheFile(state="ready", at=t["ended_at"], until=until, rows=t["said"]["rows"], files=t["said"]["files"], bytes=t["said"]["bytes"])


def _state(c: psycopg.Connection, me: Person) -> Leaving:
    end = c.execute("select id, state, asked_at, asked_name, due_at from safety.leaving where state in ('asked', 'waiting')").fetchone()
    return Leaving(school=c.execute("select name from core.school").fetchone()["name"], wait_days=WAIT.days, file=_file(me.school_id), end=end)


@router.get("/leaving")
def leaving(me: Person = OFFICE) -> Leaving:
    with db.school(me) as c:
        return _state(c, me)


@router.post("/leaving/file", status_code=202)
def wish(me: Person = OFFICE) -> Leaving:
    with db.platform() as c:
        sign = c.execute("select at > clock_timestamp() - interval '90 seconds' or exists (select from core.task where state = 'running') as here from core.keeper").fetchone()
        if not (sign and sign["here"]):
            raise Refused(409, "The program that makes the file does not run on this computer.", "Ask UAvatar to start it.", code="no_keeper")
        try:
            with c.transaction():
                c.execute("insert into core.task (kind, about, asked_by) values ('school_file', %s, %s)", (me.school_id, me.name))
        except psycopg.errors.UniqueViolation:
            pass  # it is being made already
    with db.school(me) as c:
        events.audit(c, me, "safety.school_file_asked")
        return _state(c, me)


@router.post("/leaving/file/take", response_class=StreamingResponse, responses={200: {"content": {"application/zip": {}}}})
def take(typed: Sure, request: Request, me: Person = OFFICE) -> StreamingResponse:
    ask("people.sure", me, typed.password, request, stand_in=None)
    if _file(me.school_id).state != "ready":
        raise Refused(404, "The file is not there.", "Make it first.", code="no_school_file")
    path = _place(me.school_id) / _task(me.school_id)["said"]["name"]
    with db.school(me) as c:
        events.audit(c, me, "safety.school_file_taken")
        uid = c.execute("select uid from core.school").fetchone()["uid"]

    def pieces() -> Iterator[bytes]:
        with open(path, "rb") as f:
            yield from vault.unseal(f.read, keys.ring("files"), path.name)

    return StreamingResponse(pieces(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{uid}.zip"', "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.post("/leaving", status_code=201)
def end(typed: Ends, request: Request, me: Person = OFFICE) -> Leaving:
    """The first yes."""
    with db.school(me) as c:
        if typed.name.strip() != c.execute("select trim(name) as name from core.school").fetchone()["name"]:
            raise Refused(422, "This is not the name of the school.", "Type it exactly as it stands here.", code="wrong_school_name", field="name")
    if _file(me.school_id).state != "ready":
        raise Refused(409, "First make the file with everything: after the deletion there is no way back.", code="file_first")
    ask("people.sure", me, typed.password, request, stand_in=None)
    with db.school(me) as c:
        try:
            with c.transaction():
                c.execute("insert into safety.leaving (school_id, asked_name) values (%s, %s)", (me.school_id, me.name))
        except psycopg.errors.UniqueViolation:
            raise Refused(409, "The end is written down already.", code="ends_already") from None
        events.audit(c, me, "safety.end_asked")
        return _state(c, me)


@router.post("/leaving/stop")
def stop(me: Person = OFFICE) -> Leaving:
    with db.school(me) as c:
        if not c.execute("update safety.leaving set state = 'stopped', stopped_at = clock_timestamp(), stopped_name = %s where state in ('asked', 'waiting')", (me.name,)).rowcount:
            raise Refused(404, "Nothing ends here.", code="no_end")
        events.audit(c, me, "safety.end_stopped")
        return _state(c, me)


# ---- the calls of UAvatar

class Ending(End):
    school: str
    school_uid: str
    yes_at: datetime | None
    yes_name: str | None
    stopped_at: datetime | None
    stopped_name: str | None
    done_at: datetime | None
    rows: int
    files: int
    copies_until: datetime | None
    over: bool  # the days are over: it can be deleted
    running: bool
    failed: str


class TheWord(BaseModel):
    word: str = Field(max_length=20)


def _all(c: psycopg.Connection) -> list[Ending]:
    return [Ending(**r) for r in c.execute("""
        select l.id, l.state, l.asked_at, l.asked_name, l.due_at, s.name as school, s.uid as school_uid, l.yes_at, l.yes_name, l.stopped_at, l.stopped_name, l.done_at, l.copies_until,
               coalesce((l.gone ->> 'rows')::int, 0) as rows, coalesce((l.gone ->> 'files')::int, 0) as files, l.state = 'waiting' and l.due_at <= clock_timestamp() as over,
               coalesce(t.state in ('asked', 'running'), false) as running, case when t.state = 'failed' and l.state = 'waiting' then coalesce(t.said ->> 'why', '') else '' end as failed
        from safety.leaving l join core.school s on s.id = l.school_id
        left join lateral (select state, said from core.task where kind = 'school_end' and about = l.id::text order by asked_at desc limit 1) t on true
        order by l.state in ('asked', 'waiting') desc, coalesce(l.done_at, l.stopped_at, l.asked_at) desc limit 100""").fetchall()]


@router.get("/leavings")
def leavings(me: Person = Depends(uavatar)) -> list[Ending]:
    with db.platform() as c:
        return _all(c)


@router.post("/leavings/{id}/{answer}")
def answer(id: UUID, answer: Literal["yes", "no", "now"], typed: TheWord | None = None, me: Person = Depends(uavatar)) -> list[Ending]:
    with db.platform() as c:
        row = c.execute("select l.state, l.due_at <= clock_timestamp() as over, s.name, s.id::text as school from safety.leaving l join core.school s on s.id = l.school_id where l.id = %s for update of l", (id,)).fetchone()
        if not row or row["state"] not in (("asked",) if answer == "yes" else ("waiting",) if answer == "now" else ("asked", "waiting")):
            raise Refused(404, "This end is not open any more.", code="no_end")
        if answer == "yes":
            if (typed.word if typed else "").strip().upper() != "DELETE":
                raise Refused(422, "Write DELETE first.", code="erase_word", field="word")
            c.execute("update safety.leaving set state = 'waiting', yes_at = clock_timestamp(), yes_name = %s, due_at = clock_timestamp() + %s where id = %s", (me.name, WAIT, id))
        elif answer == "no":
            c.execute("update safety.leaving set state = 'stopped', stopped_at = clock_timestamp(), stopped_name = %s where id = %s", (me.name, id))
        else:
            if not row["over"]:
                raise Refused(409, "The days of waiting are not over.", code="not_over")
            try:
                with c.transaction():
                    c.execute("insert into core.task (kind, about, asked_by) values ('school_end', %s, %s)", (str(id), me.name))
            except psycopg.errors.UniqueViolation:
                pass
        events.audit(c, me, {"yes": "safety.end_agreed", "no": "safety.end_stopped", "now": "safety.end_now"}[answer], row["school"], school=row["name"])
        return _all(c)


# ---- from here on only the keeper: with the owner's login

def _places(c: psycopg.Connection) -> list[tuple[str, str]]:
    """Every table that names a school, and the column: by its name, or because it points to core.school. A table that a module adds tomorrow is in it by itself."""
    rows = c.execute("""select n.nspname || '.' || t.relname as t, a.attname as col from pg_attribute a join pg_class t on t.oid = a.attrelid join pg_namespace n on n.oid = t.relnamespace
                        where t.relkind in ('r', 'p') and not t.relispartition and not a.attisdropped and n.nspname !~ '^(pg_|information_schema)' and (a.attname = 'school_id'
                              or exists (select from pg_constraint k where k.contype = 'f' and k.conrelid = t.oid and k.confrelid = 'core.school'::regclass and k.conkey = array[a.attnum]))
                        order by 1, 2""").fetchall()
    return [(r["t"], r["col"]) for r in rows]


def _name(table: str) -> sql.Identifier:
    return sql.Identifier(*table.split(".", 1))


def _counts(c: psycopg.Connection, school: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for table, column in _places(c):
        n = c.execute(sql.SQL("select count(*) as n from {} where {} = %s").format(_name(table), sql.Identifier(column)), (school,)).fetchone()["n"]
        if n:
            out[table] = out.get(table, 0) + n
    return out


def erase(c: psycopg.Connection, school: str) -> dict[str, int]:
    """Every row of this school in every table, in one transaction, and the numbers. What stays: STAYS. A table that another one still needs comes after it; a rule of a module that
    forbids to delete single rows (an approved question) is put aside for this transaction only."""
    with c.transaction():
        counts = {t: n for t, n in _counts(c, school).items() if t not in STAYS and t != "core.tombstone"}
        rules = [(r["t"], r["name"]) for r in c.execute("""select n.nspname || '.' || k.relname as t, t.tgname as name from pg_trigger t join pg_class k on k.oid = t.tgrelid
                 join pg_namespace n on n.oid = k.relnamespace where not t.tgisinternal and t.tgtype & 8 = 8 and t.tgtype & 2 = 2 and t.tgenabled <> 'D'""").fetchall() if r["t"] in counts]
        for table, name in rules:
            c.execute(sql.SQL("alter table {} disable trigger {}").format(_name(table), sql.Identifier(name)))
        todo = [(t, col) for t, col in _places(c) if t in counts]
        while todo:
            later = []
            for table, column in todo:
                try:
                    with c.transaction():
                        c.execute(sql.SQL("delete from {} where {} = %s").format(_name(table), sql.Identifier(column)), (school,))
                except (psycopg.errors.ForeignKeyViolation, psycopg.errors.RestrictViolation):
                    later.append((table, column))
            if len(later) == len(todo):
                raise NotYet(f"These still need each other, so nothing was deleted: {', '.join(t for t, _ in later)}.")
            todo = later
        c.execute("delete from core.tombstone where school_id = %s", (school,))
        for table, name in rules:
            c.execute(sql.SQL("alter table {} enable trigger {}").format(_name(table), sql.Identifier(name)))
        c.execute("update core.school set state = 'closed' where id = %s", (school,))
        if left := {t: n for t, n in _counts(c, school).items() if t not in STAYS}:
            raise NotYet(f"Something is still there, so nothing was deleted: {left}.")
    return counts


def sweep(c: psycopg.Connection, root: Path, older: timedelta = timedelta(days=1)) -> int:
    """Files that no row names any more: of a teacher who was deleted, of a school that left, or from a service that was stopped between the file and its row."""
    border, n = datetime.now(UTC).timestamp() - older.total_seconds(), 0
    named = {("library", str(r["school_id"]), r["file_hash"]) for r in c.execute("select school_id, file_hash from library.item where file_hash <> ''").fetchall()}
    named |= {("library", "uavatar", r["file_hash"]) for r in c.execute("select file_hash from library.ours where file_hash <> ''").fetchall()}
    named |= {("knowledge", "files", r["file_hash"]) for r in c.execute("select file_hash from knowledge.book union select file_hash from knowledge.proposal").fetchall()}
    named |= {("studio", "forms", f"{r['id']}.form") for r in c.execute("select id from studio.avatar union select id from studio.ours").fetchall()}
    for place in vault.PLACES:
        for f in (root / place).rglob("*"):
            if f.is_file() and f.relative_to(root).parts not in named and f.stat().st_mtime < border:
                vault.forget(f)
                n += 1
    return n


def old_files(at: datetime) -> int:
    """The files with everything whose days are over."""
    n = 0
    for f in (data() / "exports").glob("*/*"):
        if f.stat().st_mtime < (at - timedelta(days=FILE_DAYS)).timestamp():
            f.unlink(missing_ok=True)  # sealed: nothing to overwrite
            n += 1
    return n


def finish(id: str) -> dict:
    """The keeper's work "school_end": once the days are over, and only then."""
    with psycopg.connect(db.owner(), row_factory=dict_row, autocommit=True) as c:
        row = c.execute("select l.school_id::text as school, l.state, l.due_at <= clock_timestamp() as over, s.name from safety.leaving l join core.school s on s.id = l.school_id where l.id = %s", (UUID(id),)).fetchone()
        if not row or row["state"] != "waiting" or not row["over"]:
            raise NotYet("This school does not end now, so nothing was deleted.")
        if not backup.place().exists():
            raise NotYet("The place of the copies is not there. An old copy has to know that this school is gone, so nothing was deleted.")
        school = row["school"]
        with db.school_by_id(school) as s:  # first what lies in module 1: photos, voices and models of the people of this school. Without its answer nothing goes
            for maker in s.execute("select distinct maker_id::text as id from studio.avatar").fetchall():
                ask("studio.forget_person", s, maker["id"], stand_in=0)
        files = len([f for f in (data() / "library" / school).glob("*") if f.is_file()])
        with c.transaction():
            counts = erase(c, school)
            gone = {"rows": sum(counts.values()), "tables": counts, "files": files}
            c.execute("update safety.leaving set state = 'done', done_at = clock_timestamp(), gone = %s where id = %s", (Jsonb(gone), id))
        backup.remember_gone("school", school)
        for folder in (data() / "library" / school, data() / "logs" / school, _place(school)):
            for f in folder.glob("*") if folder.is_dir() else ():
                vault.forget(f)
            shutil.rmtree(folder, ignore_errors=True)
        for place in (data(), backup.place()):
            (place / "marks" / f"{school}.jsonl").unlink(missing_ok=True)
        swept = sweep(c, data(), timedelta(0))
        until = backup.last_with(datetime.now(UTC))
        c.execute("update safety.leaving set copies_until = %s, gone = gone || %s where id = %s", (until, Jsonb({"files": files + swept}), id))
        with c.transaction():
            c.execute("insert into core.platform_audit (what, target, detail, n, before_hash, hash) values ('safety.school_erased', %s, %s, 0, '', '')", (school, Jsonb({"school": row["name"], "number": gone["rows"]})))
    return {"rows": gone["rows"], "files": files + swept}


def due() -> list[str]:
    with db.platform() as c:
        return [str(r["id"]) for r in c.execute("select id from safety.leaving where state = 'waiting' and due_at <= clock_timestamp()").fetchall()]


# ---- the file with everything

SAYS = {
    "en": ("Everything of the school", "What", "Lines", "For a program", "For a table program", "Files", "What is not in it: passwords, codes and keys. Nobody can read them back, not even we.", "Photos and voices of avatars lie in the avatar trainer. Ask UAvatar for them.", "Made on"),
    "he": ("כל מה ששייך לבית הספר", "מה", "שורות", "לתוכנה", "לגיליון", "קבצים", "מה לא נמצא כאן: סיסמאות, קודים ומפתחות. אי אפשר לקרוא אותם חזרה, גם לא אנחנו.", "תמונות וקולות של אווטארים נמצאים במאמן האווטארים. בקשו אותם מ-UAvatar.", "הוכן ב־"),
    "ar": ("كل ما يخص المدرسة", "ماذا", "أسطر", "لبرنامج", "لبرنامج جداول", "ملفات", "ما ليس هنا: كلمات المرور والرموز والمفاتيح. لا يمكن لأحد قراءتها، ولا حتى نحن.", "صور الأفاتار وأصواتها موجودة في مدرّب الأفاتار. اطلبوها من UAvatar.", "أُعدّ في"),
}


def _cell(v: Any) -> Any:
    """A table program would run a text that begins like a formula."""
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


class _Counting(io.RawIOBase):
    """An entry of the file, and its hash while it is written."""

    def __init__(self, out: BinaryIO) -> None:
        self.out, self.hash, self.n = out, hashlib.sha256(), 0

    def writable(self) -> bool:
        return True

    def write(self, b: Any) -> int:
        self.hash.update(b)
        self.n += len(b)
        self.out.write(b)
        return len(b)


class _OneWay:
    """A pipe, with nothing but its way forward: Windows says that a pipe can go back, zipfile believes it, and every place in the file would be wrong."""

    def __init__(self, out: BinaryIO) -> None:
        self.write, self.flush = out.write, out.flush


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(". ")[:80] or "file"


def _zip(c: psycopg.Connection, school: str, out: _OneWay) -> dict:
    """Seen with the eyes of the school's own role: what the service of this school may not read (hashes of passwords) is not in it, and no row of another school can be."""
    c.execute("select set_config('role', 'school_app', true), set_config('app.school', %s, true)", (school,))
    who = c.execute("select name, uid, language from core.school").fetchone()
    say, language = SAYS.get(who["language"], SAYS["en"]), who["language"] if who["language"] in SAYS else "en"
    entries: dict[str, dict] = {}
    lines: list[str] = []
    rows = 0
    told = datamap.load()["tables"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        def put(name: str, pieces: Iterator[bytes]) -> None:
            with z.open(name, "w", force_zip64=True) as raw:
                counting = _Counting(raw)
                for piece in pieces:
                    counting.write(piece)
            entries[name] = {"bytes": counting.n, "sha256": counting.hash.hexdigest()}

        for table, column in _places(c):
            if not c.execute("select has_schema_privilege(%s, 'USAGE') and has_table_privilege(%s, 'SELECT') as ok", (table.split(".")[0], table)).fetchone()["ok"]:
                continue
            kinds = told.get(table, {}).get("columns", {})
            hidden = [k for k, kind in kinds.items() if kind == "secret_hash"]
            n = c.execute(sql.SQL("select count(*) as n from {} where {} = %s").format(_name(table), sql.Identifier(column)), (school,)).fetchone()["n"]
            if not n:
                continue
            rows += n

            def read(table: str = table, column: str = column, hidden: list[str] = hidden) -> Iterator[dict]:
                with c.cursor(name="everything") as cur:
                    cur.itersize = 2000
                    cur.execute(sql.SQL("select to_jsonb(x) - %s::text[] as r from {} x where {} = %s").format(_name(table), sql.Identifier(column)), (hidden, school))
                    for row in cur:
                        yield row["r"]

            def as_csv() -> Iterator[bytes]:
                text, first = io.StringIO(newline=""), True
                sheet = csv.writer(text)
                for row in read():
                    if first:
                        yield b"\xef\xbb\xbf"  # so that Hebrew and Arabic open rightly
                        names, first = list(row), False
                        sheet.writerow(names)
                    sheet.writerow([_cell(row[k]) for k in names])
                    if text.tell() > 1 << 20:
                        yield text.getvalue().encode()
                        text.seek(0)
                        text.truncate()
                yield text.getvalue().encode()

            put(f"data/{table}.jsonl", ((json.dumps(r, ensure_ascii=False) + "\n").encode() for r in read()))
            put(f"tables/{table}.csv", as_csv())
            what = told.get(table, {}).get("what", {}).get(language) or table
            lines.append(f"<tr><td>{html.escape(what)}</td><td>{n}</td><td><a href='tables/{table}.csv'>{say[4]}</a></td><td><a href='data/{table}.jsonl'>{say[3]}</a></td></tr>")
        files = [(data() / "library" / school / r["file_hash"], f"files/{r['id']} {_safe(r['name'])}{Path(r['file_name']).suffix[:8]}", r["name"]) for r in
                 c.execute("select id, name, file_name, file_hash from library.item where file_hash <> '' order by name").fetchall()]
        files += [(data() / "studio/forms" / f"{r['id']}.form", f"files/{r['id']} {_safe(r['name'])}.form", r["name"]) for r in c.execute("select id, name from studio.avatar where consent_at is not null order by name").fetchall()]  # only a real person signs
        there, missing = [], []
        for path, name, shown in files:
            if path.is_file():
                put(name, iter([vault.read(path)]))
                there.append(f"<li><a href='{html.escape(name)}'>{html.escape(shown)}</a></li>")
            else:
                missing.append(name)
        page = f"""<!doctype html><html lang="{language}" dir="{direction(language)}"><meta charset="utf-8"><title>{html.escape(who['name'])}</title>
<style>body{{font:16px/1.6 system-ui,sans-serif;max-width:54rem;margin:2rem auto;padding:0 1rem}}td,th{{padding:.3rem .8rem;text-align:start;border-bottom:1px solid #ddd}}</style>
<h1>{say[0]}</h1><p dir="auto">{html.escape(who['name'])} · {who['uid']} · {say[8]} {words.value(language, datetime.now(UTC).date().isoformat())}</p><p>{say[6]}</p><p>{say[7]}</p>
<table><tr><th>{say[1]}<th>{say[2]}<th><th></tr>{''.join(lines)}</table><h2>{say[5]}: {len(there)}</h2><ul>{''.join(there)}</ul></html>"""
        put("index.html", iter([page.encode()]))
        z.writestr("list.json", json.dumps({"school": who["uid"], "made_at": datetime.now(UTC).isoformat(), "rows": rows, "files": len(there), "not_found": missing, "entries": entries}, indent=1))
    return {"rows": rows, "files": len(there)}


def pack(school: str) -> dict:
    """The keeper's work "school_file". It goes from the database through a pipe into the sealed file: in plain it lies nowhere."""
    school = str(UUID(school))
    folder, name = _place(school), f"{datetime.now(UTC):%Y%m%d-%H%M%S}.zip.sealed"
    folder.mkdir(parents=True, exist_ok=True)
    reading, writing = os.pipe()
    said: dict[str, Any] = {}

    def fill() -> None:
        with os.fdopen(writing, "wb") as out:
            try:
                with psycopg.connect(db.owner(), row_factory=dict_row) as c:
                    c.execute("set transaction isolation level repeatable read, read only")
                    said.update(_zip(c, school, _OneWay(out)))
            except Exception as e:  # noqa: BLE001 - told below, in the thread that asked
                said["wrong"] = e

    half = folder / f"{name}.half"
    filling = threading.Thread(target=fill)
    try:
        with os.fdopen(reading, "rb") as come, open(half, "wb") as out:
            filling.start()
            size = vault.seal(come.read, out, keys.ring("files")[0], name)
        filling.join()
        if "wrong" in said:
            raise said["wrong"]
        for old in folder.glob("*.sealed"):
            try:
                old.unlink()
            except PermissionError:
                pass  # somebody is taking it away at this moment: old_files() ends it
        vault.again(lambda: os.replace(half, folder / name))
    finally:
        half.unlink(missing_ok=True)
    return {"name": name, "rows": said["rows"], "files": said["files"], "bytes": size}
