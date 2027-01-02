"""The package of an avatar for the classes: his clips, his voice, his face and his settings, under one version number.

    python -m trainer.package make eitan --note "new voice"   a new version from his workshop (avatars/eitan): only what was chosen, no photo that no class needs, no consent form
    python -m trainer.package send eitan 3 eitan-3.zip        version 3 as one file, for the computer that gives the classes
    python -m trainer.package take eitan-3.zip                there: checks every file and lays it beside the other versions
    python -m trainer.package use eitan 3                     puts version 3 in place. Without a number: the newest
    python -m trainer.package back eitan                      the version that was in place before; once more: the one before that
    python -m trainer.package list eitan                      every version, and which one is in place
    python -m trainer.package check eitan 3                   every file against its checksum. Without a number: what is in place

Half a package is never used. A version is built in a folder of its own and gets its name last. It goes in place the same way: a whole copy, each file compared with its
checksum, and only then the folders change their names. Between these two names there is a moment without an avatar; whoever is killed there leaves `change.json`, and the
next command finishes the change or takes it back. So put a version in place between two lessons.

What belongs to the place and not to the version stays: the lessons of the school that he has spoken there (school/). A workshop, with photos and tries, is never replaced by
mistake: `use --instead` lays it aside whole, and `back` brings it back.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import shutil
import sys
import zipfile
from pathlib import Path

from .contract import Avatar
from .files import alone, gone, keep, move, now, safe, write
from .settings import data

FORM = 1  # of package.json
LIST, PLACES, CHANGE = "package.json", "places.json", "change.json"
PIECE = 1 << 20
ROOM = 1 << 30  # so much of the disk stays free
STAYS = ("school/", "events.jsonl")  # of the place, not of the version
NEVER = ("consent/", "events.jsonl", "school/", LIST)  # not in a package
NAME, ZIP_LIST_MOST = re.compile(r"[a-z0-9-]{1,40}"), 50 << 20


class Wrong(Exception):
    """It was not done, and nothing has changed. The message says why, in one sentence."""


def _name(id: str) -> str:
    if not NAME.fullmatch(id):
        raise Wrong("The name of an avatar has only small letters, digits and hyphens.")
    return id


def home(id: str) -> Path:
    return data() / "packages" / _name(id)


def place(id: str) -> Path:
    return data() / "avatars" / _name(id)


def _read(path: Path) -> dict:
    try:
        said = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def _sum(path: Path) -> dict:
    sha, size = hashlib.sha256(), 0
    with open(path, "rb") as f:
        while piece := f.read(PIECE):
            sha.update(piece)
            size += len(piece)
    return {"size": size, "sha256": sha.hexdigest()}


def _mark(files: dict) -> str:
    """One short word over all checksums: whoever gets the file compares it with what the maker reads on his screen."""
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _whole(files: dict[str, int], where: Path) -> None:
    if sum(files.values()) > shutil.disk_usage(where).free - ROOM:
        raise Wrong("There is not enough room on this disk.")


def told(folder: Path, id: str) -> dict:
    """package.json of this folder, if it can be one: the right form, the right avatar, names that stay inside, and the mark over the list."""
    said = _read(folder / LIST)
    files = said.get("files")
    if said.get("form") != FORM or said.get("avatar") != id or not isinstance(said.get("version"), int) or not isinstance(files, dict) or not files or "avatar.json" not in files:
        raise Wrong("This is not a package of this avatar, or one of another version of this program.")
    if any(not safe(f) or f.startswith(NEVER) or not isinstance(v, dict) or set(v) != {"size", "sha256"} for f, v in files.items()) or len({f.lower() for f in files}) < len(files):
        raise Wrong("There are strange names in this package.")
    if said.get("mark") != _mark(files):
        raise Wrong("The list of this package was changed.")
    return said


def check(folder: Path, id: str, more: bool = False) -> dict:
    """Every file of the list is there and is what it was. `more`: files that are not in the list may be there (in place: the lessons of the school)."""
    said = told(folder, id)
    there = {f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()} - {LIST}
    if lost := sorted(set(said["files"]) - there):
        raise Wrong(f"{len(lost)} files of this package are missing, the first is {lost[0]}.")
    if not more and (strange := sorted(there - set(said["files"]))):
        raise Wrong(f"{len(strange)} files do not belong to this package, the first is {strange[0]}.")
    for name, want in said["files"].items():
        if _sum(folder / name) != want:
            raise Wrong(f"{name} is damaged.")
    return said


# --- a version --------------------------------------------------------------------------------------------------------------------------------------------

def versions(id: str) -> list[int]:
    return sorted(int(f.name[1:]) for f in home(id).glob("v*") if f.is_dir() and re.fullmatch(r"v\d{1,6}", f.name))


def _for_a_class(a: Avatar) -> tuple[Avatar, list[str]]:
    """The avatar as a class needs it, and what is missing. His other voices, the form and the photos of the maker stay in the workshop."""
    a = a.model_copy(deep=True)
    a.voices = [v for v in a.voices if v.id == a.voice]
    shown = {a.face, *(p.file for p in a.pictures)}
    a.photos, a.consent = [p for p in a.photos if p.file in shown], None
    missing = [what for what, there in (("clips", any(m.file for m in a.movements)), ("voice", any(v.file for v in a.voices)), ("face", bool(a.face))) if not there]
    return a, missing


def _goes_along(name: str, a: Avatar) -> bool:
    if name.startswith(NEVER):
        return False
    results = {r.file for r in (*a.pictures, *a.voices, *a.poses, *a.movements, *a.expressions, *a.others) if r.file}
    if name.startswith("photos/"):
        return name == a.face or name in results
    a_try = re.match(r"(.+/try-\d+)/", name)  # everything that the module makes lies in a folder for each try
    return not a_try or any(r.startswith(f"{a_try[1]}/") for r in results)


def make(id: str, note: str = "", unfinished: bool = False) -> dict:
    """The next version, from the workshop."""
    shop = place(id)
    if not (shop / "avatar.json").is_file():
        raise Wrong("This avatar is not on this computer.")
    if (shop / LIST).is_file():
        raise Wrong("Here lies a version that was put in place, and no workshop. Make the next one on the computer where the avatar is made.")
    a = Avatar.model_validate_json((shop / "avatar.json").read_bytes())
    if a.person == "real" and not (a.consent and (shop / a.consent.file).is_file()):
        raise Wrong("This is a real person, and the signed consent form is not there.")
    if a.state != "ready" and not unfinished:
        raise Wrong("This avatar is not finished: you have not said yes to him yet. For practice: --unfinished.")
    agreed = bool(a.consent)
    a, missing = _for_a_class(a)
    if missing:
        raise Wrong(f"This avatar has no {' and no '.join(missing)}.")
    with _alone(id) as kept:
        files = sorted(f.relative_to(shop).as_posix() for f in shop.rglob("*") if f.is_file())
        files = [f for f in files if f != "avatar.json" and _goes_along(f, a)]
        if lost := [r.file for r in (*a.pictures, *a.voices, *a.poses, *a.movements, *a.expressions, *a.others) if r.file and r.file not in files and r.file != a.face]:
            raise Wrong(f"{len(lost)} files of this avatar are missing in his folder, the first is {lost[0]}.")
        _whole({f: (shop / f).stat().st_size for f in files}, kept)
        number = max(versions(id), default=0) + 1
        a.version = number
        new = _new(kept)
        try:
            sums = {"avatar.json": _put(new, "avatar.json", a.model_dump_json(indent=1).encode())}
            for f in files:
                sums[f] = _copy(shop / f, new / f)
            said = {"form": FORM, "avatar": id, "version": number, "made": now(), "note": note[:200], "unfinished": a.state != "ready", "person": a.person, "consent_seen": agreed, "mark": _mark(sums), "files": sums}
            write(new / LIST, said)
            check(new, id)  # from the disk, not from the memory
            move(new, kept / f"v{number}")
        except BaseException:
            gone(new)
            raise
        return said


def _new(kept: Path) -> Path:
    new = kept / f"new-{secrets.token_hex(4)}"
    new.mkdir()
    return new


def _put(folder: Path, name: str, content: bytes) -> dict:
    write(folder / name, content)
    return {"size": len(content), "sha256": hashlib.sha256(content).hexdigest()}


def _copy(old: Path, new: Path) -> dict:
    """Copies and adds up at once what was read."""
    new.parent.mkdir(parents=True, exist_ok=True)
    sha, size = hashlib.sha256(), 0
    with open(old, "rb") as f, open(new, "wb") as out:
        while piece := f.read(PIECE):
            out.write(piece)
            sha.update(piece)
            size += len(piece)
    keep(new)
    return {"size": size, "sha256": sha.hexdigest()}


def _version(id: str, number: int | None) -> Path:
    there = versions(id)
    if not there:
        raise Wrong("There is no package of this avatar on this computer.")
    if (number := there[-1] if number is None else number) not in there:
        raise Wrong(f"There is no version {number}. There are: {', '.join(map(str, there))}.")
    return home(id) / f"v{number}"


def send(id: str, number: int | None, to: Path) -> dict:
    """One version as one file. It is written beside its name and gets it last."""
    folder = _version(id, number)
    said = check(folder, id)
    half = to.with_name(f"{to.name}.{secrets.token_hex(4)}.new")
    try:
        with zipfile.ZipFile(half, "w", zipfile.ZIP_STORED) as z:
            z.write(folder / LIST, LIST)
            for f in said["files"]:
                z.write(folder / f, f)
        keep(half)
        move(half, to)
    finally:
        gone(half)
    return said


def take(file: Path) -> dict:
    """A version from another computer. It gets its place beside the others only when every file is right."""
    try:
        with zipfile.ZipFile(file) as z:
            if z.getinfo(LIST).file_size > ZIP_LIST_MOST:
                raise Wrong("This is not a package.")
            said = json.loads(z.read(LIST))
            id = str(said.get("avatar")) if isinstance(said, dict) else ""
            with _alone(id) as kept:
                new = _new(kept)
                try:
                    (new / LIST).write_bytes(z.read(LIST))
                    said = told(new, id)
                    if sorted(z.namelist()) != sorted([LIST, *said["files"]]):
                        raise Wrong("This package is not complete, or there is more in it than in its list.")
                    _whole({f: v["size"] for f, v in said["files"].items()}, kept)
                    for f, want in said["files"].items():
                        _out(z, f, new / f, want["size"])
                    check(new, id)
                    there = kept / f"v{said['version']}"
                    if there.exists():
                        if told(there, id)["mark"] == said["mark"]:
                            return said  # the same once more
                        raise Wrong(f"Another version {said['version']} is here already.")
                    keep(new / LIST)
                    move(new, there)
                finally:
                    gone(new)
            return said
    except (zipfile.BadZipFile, KeyError, ValueError, OSError, RuntimeError, NotImplementedError) as e:
        raise Wrong("This file is damaged, or it is not a package." if not isinstance(e, FileNotFoundError) else "There is no such file.") from None


def _out(z: zipfile.ZipFile, name: str, to: Path, size: int) -> None:
    """Never more than the list says: a small file that unpacks to a whole disk stops here."""
    to.parent.mkdir(parents=True, exist_ok=True)
    got = 0
    with z.open(name) as f, open(to, "wb") as out:
        while piece := f.read(PIECE):
            if (got := got + len(piece)) > size:
                raise Wrong(f"{name} is damaged.")
            out.write(piece)
    keep(to)


# --- in place ---------------------------------------------------------------------------------------------------------------------------------------------

def in_place(id: str) -> str:
    """"v3", "workshop", or "" when nothing is there."""
    if not (place(id) / "avatar.json").is_file():
        return ""
    said = _read(place(id) / LIST)
    return f"v{said['version']}" if isinstance(said.get("version"), int) else "workshop"


def use(id: str, number: int | None = None, instead: bool = False) -> str:
    """This version is in place afterwards, or the one from before still is."""
    with _alone(id) as kept:
        folder, here = _version(id, number), in_place(id)
        if here == folder.name and _fine(place(id), id):
            return here
        if here == "workshop" and not instead:
            raise Wrong("Here lies the workshop of this avatar, with his photos and tries. A version goes in place on the computer that gives the classes. If you want it here: --instead lays the workshop aside.")
        before = [b for b in _read(kept / PLACES).get("before", []) if isinstance(b, str)]
        return _change(id, kept, folder, here, [*before, here] if here and here != folder.name else before)


def back(id: str) -> str:
    with _alone(id) as kept:
        before = [b for b in _read(kept / PLACES).get("before", []) if isinstance(b, str)]
        while before and not (kept / before[-1]).is_dir():
            before.pop()
        if not before:
            raise Wrong("There is no version from before.")
        return _change(id, kept, kept / before[-1], in_place(id), before[:-1])


def _fine(folder: Path, id: str) -> bool:
    try:
        check(folder, id, more=True)
    except Wrong:
        return False
    return True


def _change(id: str, kept: Path, folder: Path, here: str, before: list[str]) -> str:
    shop = folder.name.startswith("workshop")
    files = {f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()} if shop else {LIST, *check(folder, id)["files"]}
    now_ = place(id)
    stays = {f.relative_to(now_).as_posix() for f in now_.rglob("*") if f.is_file()} if here else set()
    stays = {f for f in stays if f.startswith(STAYS) and f not in files}
    _whole({f: (folder / f).stat().st_size for f in files} | {f: (now_ / f).stat().st_size for f in stays}, kept)
    new = _new(kept)
    try:
        for f in sorted(files):
            _copy(folder / f, new / f)
        for f in sorted(stays):
            _copy(now_ / f, new / f)
        if not shop:
            check(new, id, more=True)
        aside = f"workshop-{secrets.token_hex(4)}" if here == "workshop" else f"old-{secrets.token_hex(4)}"
        before = [aside if b == "workshop" else b for b in before]
        write(kept / CHANGE, {"new": new.name, "old": aside if here else "", "before": before, "used": folder.name})
    except BaseException:
        gone(new)
        raise
    _names(id, kept)
    return in_place(id)


def _names(id: str, kept: Path) -> None:
    """The last step, and the one that a killed program left: what `change.json` says is done, whatever of it was done already."""
    todo, now_ = _read(kept / CHANGE), place(id)
    if not todo:
        return
    new, old = kept / str(todo["new"]), kept / str(todo["old"]) if todo["old"] else None
    if new.is_dir():
        now_.parent.mkdir(parents=True, exist_ok=True)
        if now_.exists():
            if old is None:
                gone(new)
                (kept / CHANGE).unlink()
                raise Wrong("Somebody has put this avatar in place at the same moment. Look at it, and try again.")
            try:
                move(now_, old)
            except OSError:  # a class shows him now, or a page has a file of him open: nothing has changed
                gone(new)
                (kept / CHANGE).unlink()
                raise Wrong("A file of this avatar is in use. Try it again when no lesson runs.") from None
        try:
            move(new, now_)
        except OSError:
            if old and old.is_dir():
                move(old, now_)
            gone(new)
            (kept / CHANGE).unlink()
            raise Wrong("The version could not be put in place. The one from before is there again.") from None
    write(kept / PLACES, {"now": todo["used"], "before": todo["before"][-20:]})
    if old and old.name.startswith("old-"):
        gone(old)
    (kept / CHANGE).unlink(missing_ok=True)


class _alone:
    """One command at a time for one avatar, and first of all what a killed one left behind is put right."""

    def __init__(self, id: str) -> None:
        self.id, self.kept = id, home(id)

    def __enter__(self) -> Path:
        self.kept.mkdir(parents=True, exist_ok=True)
        self.lock = alone(self.kept / "one.lock")
        self.lock.__enter__()
        try:
            _names(self.id, self.kept)
            for half in (*self.kept.glob("new-*"), *self.kept.glob("*.new")):
                gone(half)
        except BaseException:
            self.lock.__exit__(*sys.exc_info())
            raise
        return self.kept

    def __exit__(self, *e: object) -> None:
        self.lock.__exit__(*e)


def mend(id: str) -> str:
    """For a start of a service: a change that was cut off is finished. What is in place now."""
    if (home(id) / CHANGE).is_file():
        with _alone(id):
            pass
    return in_place(id)


# --- the command ------------------------------------------------------------------------------------------------------------------------------------------

def line(said: dict) -> str:
    mb = sum(f["size"] for f in said["files"].values()) / 2**20
    return f"version {said['version']}, {said['made'][:16].replace('T', ' ')} UTC, {len(said['files'])} files, {mb:.0f} MB, mark {said['mark']}" + (", UNFINISHED, for practice" if said["unfinished"] else "") + (f": {said['note']}" if said["note"] else "")


def main(words: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m trainer.package", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    does = p.add_subparsers(dest="what", required=True)
    for what in ("make", "send", "take", "use", "back", "list", "check"):
        one = does.add_parser(what)
        one.add_argument("file" if what == "take" else "avatar")
        if what in ("use", "check", "send"):
            one.add_argument("version", type=int, nargs=None if what == "send" else "?")
        if what == "send":
            one.add_argument("file", type=Path)
        if what == "make":
            one.add_argument("--note", default="")
            one.add_argument("--unfinished", action="store_true")
        if what == "use":
            one.add_argument("--instead", action="store_true")
    o = p.parse_args(words)
    try:
        if o.what == "make":
            print("Made: " + line(make(o.avatar, o.note, o.unfinished)))
        elif o.what == "send":
            print(f"Written to {o.file}: {line(send(o.avatar, o.version, o.file))}")
        elif o.what == "take":
            print(f"Here now, not in place yet: {line(take(Path(o.file)))}")
        elif o.what == "use":
            print(f"In place: {use(o.avatar, o.version, o.instead)}")
        elif o.what == "back":
            print(f"In place again: {back(o.avatar)}")
        elif o.what == "check":
            folder = place(o.avatar) if o.version is None else _version(o.avatar, o.version)
            print("Every file is right: " + line(check(folder, o.avatar, more=o.version is None)))
        else:
            here = mend(o.avatar)
            for n in versions(o.avatar):
                print(("* " if here == f"v{n}" else "  ") + line(told(home(o.avatar) / f"v{n}", o.avatar)))
            print(f"In place: {here or 'nothing'}")
    except Wrong as no:
        print(no)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
