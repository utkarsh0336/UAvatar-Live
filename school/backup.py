"""The copies: every night and on demand, sealed, in a second place; and the way back, which is tried again and again (task 14.2, PDF 9.1 and 13).

    python -m school backup                      a copy now
    python -m school backup list                 which copies are there, and when the last one was tried
    python -m school backup prove [<copy>]       brings a copy back into an empty place beside everything, compares it, and throws that place away again
    python -m school restore [<copy>] <folder>   brings it back for good, into a folder that is empty or not there: then UAVATAR_SCHOOL_DATA=<folder> python -m school
    python -m school restore [<copy>] --into-database    a server: into the empty database of SCHOOL_DATABASE_OWNER, the files into its data folder

<copy> is the name of a copy, such as 2027-01-01T0200Z; without it, the newest good one.

The second place is the folder that SCHOOL_BACKUP names: another disk, a network drive, a mounted storage. Without it a PC keeps its copies beside its data, and every page says
that this is no second place. In it lie:

    copies/<name>/database      what pg_dump says, sealed while it comes: it never lies anywhere in plain
    copies/<name>/list          sealed: every table with its number of rows at that moment, every file, the keys of this PC
    copies/<name>/copy.json     in plain, written last: when, how long, how large. A copy without it is not finished and does not count
    files/<..>/<...>            the files that people brought, each only once, however many copies hold it
    gone                        sealed: which people and schools were deleted since. An old copy that comes back loses them again at once

Kept are the copies of the last 7 days and one of each week before, for 35 days: after that what was deleted is gone from the copies too. The newest good one always stays.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from . import db, keys, vault
from .offers import ask
from .settings import backup_place, data, postgres

DAYS, EACH_DAY = 35, 7  # how long a copy stays at most; so many days with one copy each, before that one of each week
NAME = re.compile(r"\d{4}-\d\d-\d\dT\d{4,6}Z")
NOT_COPIED = ("public.migration",)  # counted, but it may grow when a newer program brings an old copy back


class NoCopy(RuntimeError):
    """What stands in the way, in one sentence for a person."""


# ---- the second place

def place() -> Path:
    return backup_place()[0]


def other_disk() -> bool:
    """Whether the second place is really another disk than the data. A folder beside it dies with it."""
    here, there = data(), place()
    first = lambda p: next(x for x in (p, *p.parents) if x.exists())
    return first(here).stat().st_dev != first(there).stat().st_dev


def copies(good: bool = True) -> list[dict]:
    """The finished copies, the newest first."""
    found = []
    for folder in sorted((place() / "copies").glob("*"), reverse=True):
        if NAME.fullmatch(folder.name):
            try:
                found.append({"name": folder.name, **json.loads((folder / "copy.json").read_text("utf-8"))})
            except (OSError, ValueError):
                if not good:
                    found.append({"name": folder.name})
    return found


def _programs(name: str) -> str:
    program = postgres() / (f"{name}.exe" if os.name == "nt" else name)
    if not program.is_file():
        raise NoCopy(f"{name} is missing in {program.parent}. It belongs to PostgreSQL 16; SCHOOL_POSTGRES names its folder.")
    return str(program)


def _reach(where: str) -> dict[str, str]:
    """The address for pg_dump and pg_restore as settings of their own process: a password in the command line could be read by everybody on the computer."""
    said, names = conninfo_to_dict(where), {"host": "PGHOST", "port": "PGPORT", "user": "PGUSER", "password": "PGPASSWORD", "dbname": "PGDATABASE", "sslmode": "PGSSLMODE", "sslrootcert": "PGSSLROOTCERT"}
    return {k: v for k, v in os.environ.items() if not k.startswith("PG")} | {names[k]: str(v) for k, v in said.items() if k in names and v}


@contextmanager
def _running(program: str, *args: str, where: str, **pipes: Any):
    """One of PostgreSQL's own programs; what it complains about comes out as a NoCopy."""
    with tempfile.TemporaryFile() as says:
        quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        p = subprocess.Popen([_programs(program), *args], env=_reach(where), stderr=says, **({"stdin": subprocess.DEVNULL} | pipes), **quiet)
        try:
            yield p
        except BaseException:
            p.kill()
            p.wait()
            raise
        if p.wait():
            says.seek(0)
            raise NoCopy(f"{program}: {says.read().decode('utf-8', errors='replace').strip()[-600:] or p.returncode}")


def tables(c: psycopg.Connection) -> dict[str, int]:
    """Every table with its rows, as this connection sees them."""
    names = [r["t"] for r in c.execute("""select n.nspname || '.' || k.relname as t from pg_class k join pg_namespace n on n.oid = k.relnamespace
                                          where k.relkind = 'r' and n.nspname not in ('pg_catalog', 'information_schema') and n.nspname not like 'pg\\_%' order by 1""").fetchall()]
    return {t: c.execute(f"select count(*) as n from {t}").fetchone()["n"] for t in names}  # noqa: S608 - names from the catalogue


# ---- a copy

def make(now: datetime | None = None) -> dict:
    """One copy. It counts only when everything is on the disk; a copy that broke off leaves nothing."""
    began, now = time.monotonic(), now or datetime.now(UTC)
    key, root = keys.ring("copies")[0], place()
    folder = root / "copies" / now.strftime("%Y-%m-%dT%H%MZ")
    if folder.exists():
        folder = folder.with_name(now.strftime("%Y-%m-%dT%H%M%SZ"))
    half = folder.with_name(folder.name + ".half")
    for left in (root / "copies").glob("*.half"):
        shutil.rmtree(left, ignore_errors=True)
    half.mkdir(parents=True)
    try:
        before = next(iter(_lists()), {})
        kept: dict[str, dict] = {f["path"]: f for f in before.get("files", [])}
        found = {f["path"]: f for f in _files(kept, key)}  # before the database: a file that is deleted while it is read is in the copy all the same
        with psycopg.connect(db.owner(), row_factory=dict_row) as c:
            c.execute("set transaction isolation level repeatable read, read only")
            snapshot = c.execute("select pg_export_snapshot() as s").fetchone()["s"]  # the numbers and the copy are of the same moment
            rows = tables(c)
            roles = [r["rolname"] for r in c.execute("select rolname from pg_roles where rolname like 'school\\_%' and not rolcanlogin order by 1").fetchall()]
            logins = [r["rolname"] for r in c.execute("""select distinct m.rolname from pg_auth_members a join pg_roles r on r.oid = a.roleid join pg_roles m on m.oid = a.member
                                                         where r.rolname like 'school\\_%' and m.rolcanlogin and not (m.rolsuper or m.rolbypassrls or m.rolcreaterole)""").fetchall()]
            with _running("pg_dump", "--format=custom", "--no-owner", f"--snapshot={snapshot}", where=db.owner(), stdout=subprocess.PIPE) as p:
                size = _sealed(half / "database", p.stdout.read, key, folder.name)
        found |= {f["path"]: f for f in _files(found, key)}  # and after it: what came meanwhile
        said = {"made_at": now.isoformat(), "tables": rows, "roles": roles, "logins": logins, "files": list(found.values()), "keys": _own_keys()}
        _sealed(half / "list", io.BytesIO(json.dumps(said).encode()).read, key, folder.name)
        facts = {"made_at": now.isoformat(), "seconds": round(time.monotonic() - began, 1), "rows": sum(rows.values()), "database": size, "files": len(found), "files_bytes": sum(f["size"] for f in found.values()),
                 "marks": {n: _hash(half / n) for n in ("database", "list")}, "key": keys.ident(key).hex()}
        _whole(half / "copy.json", json.dumps(facts, indent=1).encode())
        vault.again(lambda: os.replace(half, folder))
    except BaseException:
        shutil.rmtree(half, ignore_errors=True)
        raise
    thin_out(now)
    return {"name": folder.name, **facts}


def _sealed(path: Path, read, key: bytes, about: str) -> int:
    with open(path, "wb") as out:
        n = vault.seal(read, out, key, f"{about}/{path.name}")
        out.flush()
        os.fsync(out.fileno())
    return n


def _whole(path: Path, content: bytes) -> None:
    half = path.with_name(path.name + ".part")
    with open(half, "wb") as out:
        out.write(content)
        out.flush()
        os.fsync(out.fileno())
    vault.again(lambda: os.replace(half, path))


def _hash(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _blob(root: Path, name: str) -> Path:
    return root / "files" / name[:2] / name


def _files(known: dict[str, dict], key: bytes) -> list[dict]:
    """The files that people brought, as they are once opened, each sealed with the key of the copies. One that an older copy holds already is not written again."""
    out, root = [], place()
    for path in vault.files((*vault.PLACES, "logs", "marks")):
        name = path.relative_to(data()).as_posix()
        try:
            s = path.stat()
            old = known.get(name)
            if old and (old["bytes"], old["changed"]) == (s.st_size, s.st_mtime_ns) and _blob(root, old["blob"]).is_file():
                out.append(old)
                continue
            content = vault.read(path, old=True)  # a copy has to be whole, also with a file that is not sealed yet
        except FileNotFoundError:
            continue
        blob = hmac.digest(keys.part(key, b"names"), name.encode() + b"\0" + hashlib.sha256(content).digest(), "sha256").hex()  # the name tells nobody which book it is
        target = _blob(root, blob)
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            half = target.with_suffix(".part")
            _sealed_as(half, content, key, blob)
            vault.again(lambda half=half, target=target: os.replace(half, target))
        out.append({"path": name, "blob": blob, "bytes": s.st_size, "changed": s.st_mtime_ns, "size": len(content)})
    return out


def _sealed_as(path: Path, content: bytes, key: bytes, about: str) -> None:
    with open(path, "wb") as out:
        vault.seal(io.BytesIO(content).read, out, key, about)
        out.flush()
        os.fsync(out.fileno())


def _own_keys() -> dict[str, str]:
    """The keys without which a copy is worth little: of the files and of the phone codes. The key of the copies itself is never in a copy."""
    found = {}
    for path in [*keys.folder().glob("*.key"), data() / "people.key"]:
        if path.is_file() and path.stem != "copies":
            found[path.relative_to(data()).as_posix()] = path.read_text("ascii")
    for setting in (keys.SIGN_IN, keys.NAMES["files"], keys.NAMES["marks"]):
        if given := os.environ.get(setting):
            found[setting] = given
    return found


def _lists():
    """What lies in each finished copy, the newest first, as far as its key is here."""
    for c in copies():
        try:
            yield _list(c["name"])
        except (OSError, ValueError):
            continue


def _list(name: str) -> dict:
    with open(place() / "copies" / name / "list", "rb") as f:
        return json.loads(b"".join(vault.unseal(f.read, keys.ring("copies"), f"{name}/list")))


# ---- what goes

def thin_out(now: datetime | None = None) -> list[str]:
    """Which copies are over their time, and the files that no copy holds any more. The newest good copy always stays, however old it is."""
    now, root, stay, gone = now or datetime.now(UTC), place(), set(), []
    seen: set[str] = set()
    for c in copies():
        made = datetime.fromisoformat(c["made_at"])
        age = (now.date() - made.date()).days
        slot = made.date().isoformat() if age < EACH_DAY else "week " + "{}-{}".format(*made.isocalendar()[:2])
        if not stay or age < DAYS and (slot not in seen or age < 1):  # all of today stay
            stay.add(c["name"])
        seen.add(slot)
    for folder in (root / "copies").glob("*"):
        if NAME.fullmatch(folder.name) and folder.name not in stay:
            shutil.rmtree(folder)
            gone.append(folder.name)
    try:
        used = {f["blob"] for name in stay for f in _list(name)["files"]}
    except (OSError, ValueError):
        return gone  # the key of one of them is not here: then no file goes
    for blob in (root / "files").glob("*/*"):
        if blob.name not in used:
            blob.unlink()
    return gone


def last_with(moment: datetime) -> datetime | None:
    """When the last copy from before this moment will be gone: until then something deleted at that moment still lies in a copy. None: there is none any more."""
    made = [datetime.fromisoformat(c["made_at"]) for c in copies()]
    return max(m for m in made if m <= moment) + timedelta(days=DAYS) if any(m <= moment for m in made) else None


# ---- who was deleted since: a copy must not bring them back

def remember_gone(kind: str, id: str, at: datetime | None = None) -> None:
    """kind: person or school. Only the id, which says nothing to anybody else."""
    path, key = place() / "gone", keys.ring("copies")[0]
    rows = [r for r in gone() if datetime.fromisoformat(r["at"]) > datetime.now(UTC) - timedelta(days=2 * DAYS)]
    rows.append({"kind": kind, "id": str(id), "at": (at or datetime.now(UTC)).isoformat()})
    path.parent.mkdir(parents=True, exist_ok=True)
    out = io.BytesIO()
    vault.seal(io.BytesIO(json.dumps(rows).encode()).read, out, key, "gone")
    _whole(path, out.getvalue())


def gone() -> list[dict]:
    path = place() / "gone"
    if not path.is_file():
        return []
    with open(path, "rb") as f:
        return json.loads(b"".join(vault.unseal(f.read, keys.ring("copies"), "gone")))


# ---- the way back

def newest() -> str:
    found = copies()
    if not found:
        raise NoCopy(f"There is no finished copy in {place()}.")
    return found[0]["name"]


@contextmanager
def _engine(folder: Path, stop: bool = True):
    """A database of its own in an empty folder, beside the one that runs."""
    import pixeltable_pgserver.utils
    pixeltable_pgserver.utils.POSTGRES_VERSIONS[16] = postgres()
    server = pixeltable_pgserver.get_server(db.opened(folder), cleanup_mode="stop")
    try:
        yield server.get_uri()
    finally:
        if stop:
            server.cleanup()


def _bring_back(pieces: Iterator[bytes], address: str, target: Path) -> None:
    """What pg_dump said, opened again, into the empty database at this address."""
    how = ("pg_restore", "--no-owner", "--exit-on-error", "--single-transaction", "--dbname=" + str(conninfo_to_dict(address)["dbname"]))
    if os.name == "nt":
        # pg_restore 16.15 of Windows cannot read from a pipe ("unsupported version in file header", 2 January 2027), only from a file. So for these seconds it lies in a file
        # without a name of ours beside the database that comes back, which holds the same in plain. Windows deletes it when it is closed, also if this program is killed.
        with tempfile.TemporaryFile(dir=target) as plain:
            for piece in pieces:
                plain.write(piece)
            plain.seek(0)
            with _running(*how, where=address, stdin=plain):
                pass
        return
    with _running(*how, where=address, stdin=subprocess.PIPE) as p:
        try:
            for piece in pieces:
                p.stdin.write(piece)
            p.stdin.close()
        except BrokenPipeError:
            pass  # it ended by itself: its own words say why


def restore(name: str, target: Path, where: str = "", for_good: bool = False) -> dict:
    """Brings a copy back into `target`, which has to be empty or not there: the files, the keys of this PC and the database (or, with `where`, into that empty database).
    It compares every table with the list of the copy, takes out who was deleted since, and says how long it took."""
    began = time.monotonic()
    folder = place() / "copies" / name
    if not NAME.fullmatch(name) or not (folder / "copy.json").is_file():
        raise NoCopy(f"There is no finished copy {name}.")
    facts = json.loads((folder / "copy.json").read_text("utf-8"))
    for part, mark in facts["marks"].items():
        if _hash(folder / part) != mark:
            raise NoCopy(f"The copy {name} was changed or is damaged ({part}).")
    if not where and target.exists() and any(target.iterdir()):
        raise NoCopy(f"{target} is not empty. A copy never goes over something that is there.")
    target.mkdir(parents=True, exist_ok=True)
    said = _list(name)
    for path, text in said["keys"].items():
        _bring_key(target, path, text)
    ring = keys.ring("copies")
    for f in said["files"]:
        with open(_blob(place(), f["blob"]), "rb") as sealed:
            content = b"".join(vault.unseal(sealed.read, ring, f["blob"]))
        _with_keys_of(target, said["keys"], target / f["path"], content)
    with _place_for(target, where) as address:
        with psycopg.connect(address, autocommit=True, row_factory=dict_row) as c:
            if c.execute("select to_regnamespace('core') is not null as there").fetchone()["there"]:
                raise NoCopy("The database is not empty. A copy never goes over something that is there.")
            there = {r["rolname"] for r in c.execute("select rolname from pg_roles").fetchall()}
            for role, can in [*((r, "nologin") for r in said["roles"]), *((r, "login noinherit") for r in said["logins"])]:  # a login comes back without its password: migrate() sets it again
                if role not in there:
                    c.execute(sql.SQL("create role {} " + can).format(sql.Identifier(role)))
        with open(folder / "database", "rb") as sealed:
            _bring_back(vault.unseal(sealed.read, ring, f"{name}/database"), address, target)
        db.migrate(address)
        with psycopg.connect(address, row_factory=dict_row) as c:
            now = tables(c)
            wrong = {t: (n, now.get(t)) for t, n in said["tables"].items() if now.get(t) != n and t not in NOT_COPIED}
            if wrong:
                raise NoCopy(f"These tables are not as they were: {wrong}")
            back = time.monotonic() - began
            walls = ask("safety.wrong_walls", c, stand_in=[]) + ask("safety.broken_logs", c, stand_in=[])
            again = ask("safety.forget_again", c, [r for r in gone() if r["at"] > said["made_at"]], target, stand_in=0)
            if for_good:  # the signed marks of the logs say from now on that a copy came back, and where
                ask("safety.log_came_back", c, target, stand_in=None)
            c.execute("analyze")
    if walls:
        raise NoCopy("The copy is back, but not everything is as it has to be: " + "; ".join(walls[:5]))
    return {"name": name, "made_at": said["made_at"], "seconds": round(time.monotonic() - began, 1), "until_back": round(back, 1), "rows": sum(said["tables"].values()), "tables": len(said["tables"]),
            "files": len(said["files"]), "deleted_again": again}


@contextmanager
def _place_for(target: Path, where: str):
    if where:
        yield where
    else:
        with _engine(target / "database") as address:
            yield address


def _bring_key(target: Path, path: str, text: str) -> None:
    """A key of a PC goes back to its place. One that came from the key store of a server lies in keys/from-the-copy, until somebody has put it back there."""
    file = target / path if path.endswith(".key") else target / "keys/from-the-copy" / path
    if target.resolve() not in file.resolve().parents:
        raise NoCopy("The list of this copy is strange.")
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as f:
        f.write(text)


def _with_keys_of(target: Path, kept: dict[str, str], path: Path, content: bytes) -> None:
    """Sealed for its new place with the key that will be there."""
    if target.resolve() not in path.resolve().parents:
        raise NoCopy("The list of this copy is strange.")
    text = kept.get("keys/files.key") or kept.get(keys.NAMES["files"])
    key = keys._read(text, "the key of the files")[0] if text else keys.ring("files")[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    _sealed_as(path, content, key, path.name)


def prove(name: str = "") -> dict:
    """A copy is only worth what comes back from it. Brought back into an empty place, compared, and thrown away; what came out is written down beside the copies."""
    name, folder = name or newest(), Path(tempfile.mkdtemp(prefix="school-proof-"))
    try:
        said = restore(name, folder / "back")
    finally:
        for _ in range(20):  # Windows lets go of the files of the database a moment after it has ended
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                break
            time.sleep(0.5)
    _whole(place() / "proof.json", json.dumps(said | {"proven_at": datetime.now(UTC).isoformat()}, indent=1).encode())
    return said


def proof() -> dict | None:
    try:
        return json.loads((place() / "proof.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


_one = threading.Lock()


def command(args: list[str]) -> int:
    what = args[0] if args else ""
    try:
        if what == "list":
            for c in copies(good=False):
                print(f"{c['name']}  " + (f"{c['rows']} rows, {c['files']} files, {(c['database'] + c['files_bytes']) / 2**20:.1f} MB, made in {c['seconds']} s" if "rows" in c else "not finished: it does not count"))
            p = proof()
            print(f"Tried last: {p['proven_at'][:16]}, copy {p['name']}, back after {p['until_back']} s" if p else "No copy was ever tried.")
        elif what == "prove":
            said = prove(args[1] if args[1:] else "")
            print(f"{said['name']} came back whole: {said['rows']} rows in {said['tables']} tables and {said['files']} files after {said['until_back']} s, all checked after {said['seconds']} s.")
        elif not what:
            said = make()
            print(f"{said['name']}: {said['rows']} rows, {said['files']} files, {(said['database'] + said['files_bytes']) / 2**20:.1f} MB, in {said['seconds']} s" + ("" if other_disk() else ". It lies on the same disk as the data: name a second place with SCHOOL_BACKUP."))
        else:
            print(__doc__)
            return 2
    except (NoCopy, keys.NoKey, vault.Locked) as e:
        print(f"No: {e}")
        return 1
    return 0


def command_restore(args: list[str]) -> int:
    name = args.pop(0) if args and NAME.fullmatch(args[0]) else ""
    if len(args) != 1:
        print(__doc__)
        return 2
    try:
        database = args[0] == "--into-database"
        said = restore(name or newest(), data() if database else Path(args[0]).resolve(), db.owner() if database else "", for_good=True)
    except (NoCopy, keys.NoKey, vault.Locked) as e:
        print(f"No: {e}")
        return 1
    print(f"{said['name']} is back: {said['rows']} rows in {said['tables']} tables, {said['files']} files, after {said['until_back']} s. {said['deleted_again']} people or schools that were deleted since are gone again.")
    return 0
