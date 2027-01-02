"""The classroom box: a PC of the school that holds the classes of one room, so that a class begins, goes on and ends without internet.

    python -m school.boxed join https://school.example ABCD-EFGH   makes this PC a box, with the code from the office (it works once, for a day)
    python -m school.boxed start                                   runs it, until `stop`
    python -m school.boxed stop                                    ends it; what lies on the disk is sealed again
    python -m school.boxed seal                                    after a power cut: seals what lay open, without a start. While the box runs it does nothing
    python -m school.boxed look                                    does it run, what still waits, when it last reached the centre
    python -m school.boxed sync                                    the running box goes to the centre now, not in some seconds
    python -m school.boxed remove                                  takes everything of it away from this PC; refused while something still waits (--lose takes it away all the same)

Options of join: --port 8443, --pages <folder with the built pages>, --certificate <pem> and --certificate-key <pem> (so that the devices of the room can reach it; without them only
this PC can), --practice (only with a centre on this same PC). The folder of the box: --folder, or UAVATAR_BOX, or %LOCALAPPDATA%\\UAvatar-school\\box.
"""
from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from school import prepare
from school.settings import REPO

from . import speech
from .place import Place, disk, free, usual

EVERY_UP, EVERY_DOWN, EVERY_LESSONS, LONGEST = 5, 60, 900, 120  # seconds. Without a line: 5, 10, 20 ... 120
VERSION = "2027-01-01"
WORD = os.environ.get("UAVATAR_BOX_WORD") or "python -m school.boxed"  # install.ps1 leaves a box.cmd for it


def say(text: str) -> None:
    print(text, flush=True)


def join(place: Place, url: str, code: str, o: argparse.Namespace) -> int:
    from . import seal, sync
    if (place.folder / "key").exists():
        say(f"This PC is a box already. First: {WORD} remove")
        return 1
    here = urlsplit(url).hostname in ("127.0.0.1", "localhost")
    if o.practice and not here:
        say("--practice is only for a centre on this same PC.")
        return 2
    import hashlib
    import secrets
    secret = secrets.token_urlsafe(32)  # made here. The centre gets and keeps only its hash
    try:
        said = sync.Centre(url).post("/box/centre/join", {"code": code, "key_hash": hashlib.sha256(secret.encode()).hexdigest()})
    except ValueError as e:
        say(str(e))
        return 2
    except sync.Away as e:
        say("This code is not right. It works once and for one day; the office of the school can make a new one." if "wrong_box_code" in str(e) else f"The centre does not answer ({e}). Is the PC on the internet?")
        return 1
    place.folder.mkdir(parents=True, exist_ok=True)
    (place.folder / "blocked").unlink(missing_ok=True)
    key = seal.Key.new(place.folder / "key")
    seal.write(place.folder / "secret", key, "secret", secret.encode())
    place.write({"centre": url, "uid": said["uid"], "name": said["name"], "school": said["school"], "port": o.port, "pages": o.pages or str(REPO / "frontend/dist-school"),
                 "certificate": o.certificate and str(Path(o.certificate).resolve()), "certificate_key": o.certificate_key and str(Path(o.certificate_key).resolve()), "practice": o.practice})
    say(f"This PC is now the box \"{said['name']}\" of {said['school']}. Start it: {WORD} start")
    return 0


def start(place: Place) -> int:
    """Everything in one program: the service, the pages and the sync. A second small one waits for its end, however that comes, and then seals the disk."""
    if (place.folder / "blocked").exists():
        say("The school has blocked this box, and everything on it was deleted. With a new code from the office: " + WORD + " join ...")
        return 3
    if not (place.folder / "key").exists():
        say(f"This PC is not a box yet: {WORD} join ...")
        return 1
    if place.pid():
        say("It runs already.")
        return 1
    if not sealed_by_now(place):
        say("The last end of the box still seals its disk. Try it again in a minute.")
        return 1
    about, key = place.read(), place.key()
    for old in ("stop", "failed", "running", speech.NOTE):
        (place.folder / old).unlink(missing_ok=True)
    place.begins("box", os.getpid())
    closer = subprocess.Popen([sys.executable, "-m", "school.boxed", "--folder", str(place.folder), "_close"], cwd=REPO, stdin=subprocess.PIPE,
                              **({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}))
    code, ear, at = 1, None, 9  # port 9: nobody is there, and the class reads and types
    try:
        place.begins("seal", closer.pid)
        if folder := speech.folder():  # an ear and a voice, only where the stick had them. They load while the database starts
            at = free()
            ear = speech.Kept(lambda: speech.begin(folder, at, place.folder / speech.NOTE, place.folder / "open"))
        from psycopg.conninfo import make_conninfo

        from school.db import SERVICE
        place.open(key)
        owner = place.start_database(key)
        os.environ |= {"SCHOOL_BOX": "1", "SCHOOL_DATABASE_OWNER": owner, "SCHOOL_DATABASE": make_conninfo(owner, user=SERVICE, password=key.part("service").hex()),
                       "UAVATAR_SCHOOL_DATA": str(place.folder), "UAVATAR_TRAINER_DATA": str(place.folder / "open"),
                       "SCHOOL_KEY": base64.b64encode(key.part("school")).decode(), "SCHOOL_FILE_KEY": base64.b64encode(key.part("files")).decode(), "SCHOOL_PORT": str(about["port"]), "SCHOOL_PAGE": str(about["port"]),
                       "TRAINER_URL": f"http://127.0.0.1:{at}", "HOME_PRACTICE_SCHOOL": "0"} | ({} if about["practice"] else {"SCHOOL_LIVE": "1"}) | ({"SCHOOL_BOX_EAR": "1"} if ear else {})
        code = serve(place, about, key)
    except (Exception, SystemExit) as e:
        (place.folder / "failed").write_text(f"{time.strftime('%Y-%m-%d %H:%M')} {why(e, about['port'])}", "utf-8")  # started by Windows, nobody sees a window: `look` tells it
        raise
    finally:
        if ear:
            ear.end()
        closer.stdin.close()
        closer.wait()
    return code


def why(e: BaseException, port: int) -> str:
    """Why the box did not start, without anything out of the database: a message of the database can hold the row of a student, and this file is not sealed."""
    if isinstance(e, SystemExit):  # so uvicorn ends when it does not get its port
        return f"Port {port} is used by another program on this PC."
    last = traceback.extract_tb(e.__traceback__)[-1]
    return f"{type(e).__name__}{f': {e}' if isinstance(e, ImportError | OSError) else ''} ({Path(last.filename).name}, line {last.lineno})"


def serve(place: Place, about: dict, key) -> int:  # noqa: ANN001
    import uvicorn

    from school import db
    from school.app import application

    from . import app, seal, sync
    db.migrate()
    sync.prepare(about["name"], about["school"])
    work = sync.Sync(sync.Centre(about["centre"], about["uid"], seal.read(place.folder / "secret", key, "secret").decode()), place.folder, key, disk(place.folder), VERSION)
    work.unpack_all()

    def stands() -> dict:
        with db.pool().connection() as c:
            return dict(c.execute("select name, room, waiting, refused, last, line, lessons, lessons_missing, disk from boxed.state").fetchone()) | {"box": True, "ok": True} | speech.stands()

    tls = {"ssl_certfile": about["certificate"], "ssl_keyfile": about["certificate_key"]} if about["certificate"] and about["certificate_key"] else {}
    server = uvicorn.Server(uvicorn.Config(app.Box(application(), about["pages"], stands, ear=bool(os.environ.get("SCHOOL_BOX_EAR"))), host="0.0.0.0" if tls else "127.0.0.1", port=about["port"], log_level="warning", proxy_headers=False, **tls))
    end = {"code": 0}

    def sign(name: str) -> bool:
        file = place.folder / name
        if there := file.exists():
            file.unlink(missing_ok=True)
        return there

    def sync_all() -> None:
        wait, next_down, next_lessons = EVERY_UP, 0.0, 0.0
        while not server.should_exit:
            now = time.monotonic()
            try:
                down, lessons = now >= next_down, now >= next_lessons
                good = work.round(down=down, lessons=lessons)
                wait = EVERY_UP if good else min(LONGEST, max(EVERY_UP, wait) * 2)
                if good:
                    next_down = now + EVERY_DOWN if down else next_down
                    next_lessons = now + EVERY_LESSONS if lessons else next_lessons
            except sync.Blocked:
                (place.folder / "blocked").write_text(time.strftime("%Y-%m-%d %H:%M"), "ascii")
                end["code"] = 3
                server.should_exit = True
                return
            except sync.Unknown:
                work.say(line=False)
                say("The centre does not know this box any more: a new code was made for it. Nothing here is deleted. Join again with that code, or ask the office.")
                wait = LONGEST
            except Exception:  # noqa: BLE001 - whatever it is, the class goes on, and the next round tries again
                logging.getLogger("school.boxed").exception("box: a round failed")
                wait = min(LONGEST, max(EVERY_UP, wait) * 2)
            for _ in range(int(wait * 2)):
                if server.should_exit or sign("sync"):
                    break
                time.sleep(0.5)

    def watch() -> None:
        while not server.should_exit:
            if sign("stop"):
                server.should_exit = True
            time.sleep(0.5)

    both = [threading.Thread(target=sync_all), threading.Thread(target=watch, daemon=True)]
    for t in both:
        t.start()
    say(f"The box \"{about['name']}\" runs: {'https' if tls else 'http'}://127.0.0.1:{about['port']}/school.html")
    try:
        server.run()
    finally:
        server.should_exit = True
        both[0].join(timeout=40)
        if end["code"] == 0:
            try:
                work.round(down=False)  # a last time: what the last minute brought
            except Exception:  # noqa: BLE001 - it waits in the sealed database
                pass
        db.close()
    return end["code"]


def _close(place: Place) -> int:
    """Waits until the box ends: its pipe closes, also when it is killed. Then the database is stopped and sealed, or everything is deleted if the school has blocked the box."""
    sys.stdin.buffer.read()
    try:
        place.wipe() if (place.folder / "blocked").exists() else place.close(place.key())
    finally:
        place.ends()
    return 0


def sealed_by_now(place: Place, seconds: float = 180) -> bool:
    """Waits for the small program that seals the disk after an end, also after one that was no stop."""
    end = time.monotonic() + seconds
    while place.works("seal"):
        if time.monotonic() > end:
            return False
        time.sleep(0.2)
    return True


def seal_up(place: Place) -> int:
    """After a power cut. Windows can call it at every sign-in (install.ps1): then nothing readable lies there until somebody starts the box, which may be days later."""
    if place.works():
        say("It runs, or its disk is being sealed now: nothing to do.")
        return 0
    if (place.folder / "blocked").exists():
        place.wipe()
    elif not (place.folder / "key").exists():
        say("This PC is not a box.")
        return 1
    elif place.lies_open():
        place.ends()
        place.begins("seal", os.getpid())
        place.close(place.key())
    place.ends()
    say("Everything on the disk is sealed.")
    return 0


def stop(place: Place) -> int:
    if not place.works():
        if place.running.exists() or place.lies_open():  # a power cut: nobody is there who would seal it
            return seal_up(place)
        say("It does not run.")
        return 0
    (place.folder / "stop").write_text("", "ascii")
    for _ in range(360):
        if not place.running.exists():
            say("The box has stopped, and everything on the disk is sealed.")
            return 0
        time.sleep(0.5)
    say("It has not stopped within three minutes.")
    return 1


def stands(about: dict) -> dict:
    """What the running box says of itself."""
    import ssl
    near = ssl._create_unverified_context() if about["certificate"] else None  # noqa: S323 - this same PC, and its certificate is for another name
    with urlopen(f"{'https' if about['certificate'] else 'http'}://127.0.0.1:{about['port']}/box-here", timeout=10, context=near) as answer:  # noqa: S310
        return json.loads(answer.read())


def look(place: Place) -> int:
    if (place.folder / "blocked").exists():
        say("Blocked by the school: everything on it was deleted.")
        return 3
    if not place.about.exists():
        say("This PC is not a box.")
        return 1
    about = place.read()
    if not place.pid():
        say(f"\"{about['name']}\" of {about['school']}: it does not run. " + ("Its database is sealed." if (place.folder / "database.sealed").exists() else "It has not run yet." if not place.database.exists() else
                                                                            f"It ended without sealing (power cut?): start it once, or: {WORD} seal"))
        if (place.folder / "failed").exists():
            say("The last start did not work: " + (place.folder / "failed").read_text("utf-8"))
        return 1
    s = stands(about)
    say(f"\"{s['name']}\" of {about['school']}, room: {s['room'] or 'not chosen'}. It runs on port {about['port']}.")
    say(f"Line to the centre: {'yes' if s['line'] else 'no'}, last time {s['last'] or 'never'}. Still waiting: {s['waiting']} rows, refused: {s['refused']}.")
    say(f"Lessons that lie here: {s['lessons']}, still loading: {s['lessons_missing']}. Drive encrypted by Windows: {s['disk']}.")
    if "ear" in s:
        note = place.folder / speech.NOTE
        say("Spoken questions: " + ("understood, in English." if s["ear"] == "works" else "the ear is still loading." if s["ear"] == "loading" else note.read_text("utf-8") if note.exists() else "the ear does not answer.")
            + (" The voice for what nobody recorded: the one of this Windows." if s["voice"] else " This Windows has no voice for it: the class reads it."))
    return 0


def remove(place: Place, lose: bool) -> int:
    from .place import gone
    if place.pid():
        try:
            waits = stands(place.read())["waiting"]
        except OSError:
            waits = None
        if waits != 0 and not lose:
            say(f"Something still waits here for the centre ({'unknown' if waits is None else waits} rows). Let it reach the internet first, or add --lose.")
            return 1
        if stop(place):
            return 1
    elif ((place.folder / "database.sealed").exists() or place.database.exists()) and not lose:
        say("It does not run, so nobody knows whether something still waits here. Start it once, or add --lose.")
        return 1
    place.wipe()
    gone(place.folder)
    say("The box is gone from this PC. In the centre the office blocks it or gives it a new code.")
    return 0


def main() -> int:
    if Path(sys.prefix).resolve() != prepare.folder().resolve() and prepare.ready():  # the packages of the school, as `python -m school` does
        return subprocess.call([prepare.python(), "-m", "school.boxed", *sys.argv[1:]], cwd=REPO, env=os.environ | {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
    p = argparse.ArgumentParser(prog="python -m school.boxed", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--folder", type=Path, default=None)
    words = p.add_subparsers(dest="word", required=True)
    j = words.add_parser("join")
    j.add_argument("centre")
    j.add_argument("code")
    j.add_argument("--port", type=int, default=8443)
    j.add_argument("--pages", default="")
    j.add_argument("--certificate", default="")
    j.add_argument("--certificate-key", default="")
    j.add_argument("--practice", action="store_true")
    for word in ("start", "stop", "seal", "look", "sync", "_close"):
        words.add_parser(word)
    words.add_parser("remove").add_argument("--lose", action="store_true")
    o = p.parse_args()
    place = Place((o.folder or usual()).resolve())
    if o.word == "join":
        return join(place, o.centre, o.code, o)
    if o.word == "remove":
        return remove(place, o.lose)
    if o.word == "sync":
        if not place.pid():
            say("It does not run.")
            return 1
        (place.folder / "sync").write_text("", "ascii")
        say("It goes to the centre now.")
        return 0
    return {"start": start, "stop": stop, "seal": seal_up, "look": look, "_close": _close}[o.word](place)


if __name__ == "__main__":
    sys.exit(main())
