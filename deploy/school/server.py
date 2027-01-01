#!/usr/bin/env python3
"""The school on a server: the first start, each update, and the way back. Run as root on the server, in the folder of the repository; it needs Docker and nothing else.

    python3 deploy/school/server.py first --host school.example.com --backup /mnt/second-place [--copies 2]
    python3 deploy/school/server.py update [--version ab12cd3] [--while-classes-run]
    python3 deploy/school/server.py back                the version before, with the data of now
    python3 deploy/school/server.py state
    python3 deploy/school/server.py mend                starts a copy again that Docker finds ill; for a clock of the server, once a minute

An update: a copy of everything first; the tables; the new version beside the old one; a look whether it works; then the server in front sends everybody to the new one, and the old
one stops. If anything before that goes wrong, nobody notices: the old version never stopped. If the look afterwards goes wrong, everybody is sent back to the old one. Each step is
written down in <settings>/record/updates.jsonl, which UMaster reads.

What it does not do by itself: it never brings back old data. New tables stay when the program goes back, so a change of the tables must fit the version before too (new tables and
columns, nothing taken away). If one ever does not, the copy of step 1 comes back by hand: `python -m school restore` (docs/school/security/SERVER.md), and what was written since is lost.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = "/etc/school"
VERSION = re.compile(r"[a-z0-9][a-z0-9.-]{0,39}")
OTHER = {"blue": "green", "green": "blue"}
SPACE = 15  # gigabytes that must be free: an image, a copy of the tables on the way, and some air
HEALTHY = 240  # seconds until a new copy has to answer
AFTER = 30  # seconds for which the new version is looked at while everybody uses it
LEAVE = 20  # seconds in which the pages change over to the new copies before the old ones stop


class Stop(Exception):
    """A step did not work. The sentence is for the person at the server."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Server:
    def __init__(self, settings: Path, run: Callable[..., subprocess.CompletedProcess] = subprocess.run, sleep: Callable[[float], None] = time.sleep) -> None:
        self.settings, self._run, self.sleep = settings, run, sleep
        self.record = settings / "record/updates.jsonl"

    # ---- what is kept

    def versions(self) -> dict[str, str]:
        """{"SCHOOL_BLUE", "SCHOOL_GREEN", "SCHOOL_NOW": a version, "NOW": blue or green}"""
        try:
            return dict(line.split("=", 1) for line in (self.settings / "versions.env").read_text("utf-8").splitlines() if "=" in line)
        except FileNotFoundError:
            return {}

    def keep_versions(self, new: dict[str, str]) -> None:
        self.whole("versions.env", "".join(f"{k}={v}\n" for k, v in sorted(new.items())))

    def whole(self, name: str, text: str, mode: int = 0o644) -> None:
        """Whole or not at all."""
        file = self.settings / name
        file.parent.mkdir(parents=True, exist_ok=True)
        part = file.with_name(file.name + ".part")
        part.unlink(missing_ok=True)
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(part, file)

    def setting(self, name: str) -> str:
        for line in (self.settings / "school.env").read_text("utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip()
        return ""

    def copies(self) -> int:
        return int(self.setting("SCHOOL_COPIES") or 1)

    # ---- Docker

    def docker(self, *words: str, fails: str = "", most: float = 1800, **env: str) -> str:
        try:
            done = self._run(["docker", *words], cwd=HERE.parents[1], env=os.environ | env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=most)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Stop(f"{fails or 'Docker does not answer'}: {type(e).__name__}") from e
        if done.returncode:
            raise Stop(f"{fails or 'Docker said no'}: {' '.join((done.stderr or done.stdout or '').split())[-600:]}")
        return done.stdout

    def compose(self, *words: str, fails: str = "", most: float = 1800, **env: str) -> str:
        files = ["--env-file", str(self.settings / "school.env"), *(["--env-file", str(self.settings / "versions.env")] if (self.settings / "versions.env").is_file() else [])]
        return self.docker("compose", *files, "-f", str(HERE / "compose.yml"), "--profile", "blue", "--profile", "green", "--profile", "tool", *words, fails=fails, most=most, **env)

    def build(self, version: str) -> None:
        self.docker("build", "-f", str(HERE / "Dockerfile"), "-t", f"school:{version}", ".", fails="The new version could not be built", most=3600)

    def start(self, colour: str) -> None:
        """The copies of one colour, and waits until Docker finds all of them well."""
        self.compose("up", "-d", "--no-deps", "--no-build", "--force-recreate", colour, fails=f"The new version ({colour}) did not start")
        until = time.monotonic() + HEALTHY
        while True:
            states = [self.docker("inspect", "-f", "{{.State.Health.Status}}", f"school-{colour}-{n}").strip() for n in range(1, self.copies() + 1)]
            if all(s == "healthy" for s in states):
                return
            if "unhealthy" in states or time.monotonic() > until:
                said = self.compose("logs", "--no-log-prefix", "--tail", "20", colour)
                raise Stop(f"The new version ({colour}) is not well: {' '.join(said.split())[-600:]}")
            self.sleep(3)

    def asks(self, colour: str) -> None:
        """Three questions to each new copy, from inside: is it there, does it know that nobody has signed in, and does a wrong name get its proper no out of the database."""
        for n in range(1, self.copies() + 1):
            said = self.docker("exec", f"school-{colour}-{n}", "python", "-c", ASKS, fails=f"The new version ({colour}) answers wrongly", most=60).strip()
            if said != "200 401 401":
                raise Stop(f"The new version ({colour}) answers wrongly: {said[:200]}")

    def classes(self) -> int:
        """How many lessons run now."""
        said = self.compose("exec", "-T", "database", "sh", "-c", "PGPASSWORD=$(cat /run/secrets/database_password) psql -U school_owner -d school -Atc "
                            "\"select count(*) from core.session where state in ('running', 'paused', 'taken_over') and started_at > now() - interval '6 hours'\"", fails="The database does not answer")
        return int(said.strip())

    # ---- the server in front

    def send_to(self, colour: str, version: str, before: str) -> None:
        """Which copies answer and which pages are shown; then the server in front reads it, and no line breaks."""
        old = (self.settings / "front/now.caddy").read_text("utf-8") if (self.settings / "front/now.caddy").is_file() else ""
        self.whole("front/now.caddy", now_caddy([f"school-{colour}-{n}:8900" for n in range(1, self.copies() + 1)], version, before))
        try:
            self.compose("exec", "-T", "front", "caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile", "--address", "unix//run/caddy/admin.sock",
                         fails="The server in front did not take the change", most=120)
        except Stop:
            if old:  # it still works with what it had; the file says the same again, also after a new start
                self.whole("front/now.caddy", old)
            raise

    def from_outside(self, version: str) -> None:
        """Through the door, as a browser: https with the right certificate, the page of this version, the service behind it."""
        host = self.setting("SCHOOL_HOST")
        for path, want in (("/school.html", b'id="root"'), ("/school-api/health", b"")):
            try:
                with _through_the_door(f"https://{host}{path}") as answer:
                    if answer.status != 200 or want not in answer.read():
                        raise Stop(f"{path} is not what it should be (status {answer.status})")
            except (OSError, urllib.error.URLError) as e:
                raise Stop(f"{path} does not answer through the server in front: {e}") from e

    # ---- the three ways

    def first(self, host: str, backup: str, copies: int, version: str) -> None:
        if self.record.is_file() and '"result": "done"' in self.record.read_text("utf-8"):
            raise Stop("This server had its first start already. Use update.")
        if not re.fullmatch(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", host):
            raise Stop("--host is the name of the server, such as school.example.com")
        if not Path(backup).is_absolute() or not Path(backup).is_dir():
            raise Stop("--backup is the folder of the mounted second place: another machine, not this disk")
        log = Log(self, version, "")
        with log.step("build"):
            self.build(version)
        with log.step("settings"):  # a first start that broke off goes on with the passwords that the database knows already
            if not (self.settings / "school.env").is_file():
                self.make_settings(host, backup, copies, version)
        with log.step("database"):
            self.compose("up", "-d", "--wait", "database", fails="The database did not start")
        with log.step("tables"):
            self.compose("run", "--rm", "tables", fails="The tables were not built", SCHOOL_NEXT=version)
            self.compose("run", "--rm", "lay-pages", fails="The pages were not laid out", SCHOOL_NEXT=version)
        with log.step("start"):
            self.keep_versions({"NOW": "blue", "SCHOOL_BLUE": version, "SCHOOL_GREEN": version, "SCHOOL_NOW": version})
            self.start("blue")
            self.asks("blue")
        with log.step("front"):
            self.whole("front/now.caddy", now_caddy([f"school-blue-{n}:8900" for n in range(1, copies + 1)], version, ""))
            self.compose("up", "-d", "--build", "--wait", "front", "keeper", fails="The server in front did not start")
        with log.step("look"):
            self.look(version, 120)
        log.end("done")

    def make_settings(self, host: str, backup: str, copies: int, version: str) -> None:
        """Passwords that nobody has ever seen, into files that only root reads. The keys are made by the school's own program."""
        self.settings.mkdir(mode=0o700, parents=True, exist_ok=True)
        new = self.settings / "new"
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(mode=0o700)
        try:
            self.docker("run", "--rm", "--network", "none", "--user", "0:0", "-v", f"{new}:/new", f"school:{version}", "python", "-m", "school", "keys", "/new/keys.env", fails="The keys were not made")
            keys = dict(line.split("=", 1) for line in (new / "keys.env").read_text("ascii").splitlines())
        finally:
            shutil.rmtree(new, ignore_errors=True)
        owner, service = secrets.token_hex(32), secrets.token_hex(32)
        at = "host=/var/run/postgresql dbname=school"
        keys["SCHOOL_DATABASE"] = f"{at} user=school_service password={service}"
        mine = {"SCHOOL_DATABASE_OWNER": f"{at} user=school_owner password={owner}", "SCHOOL_BACKUP_KEY": keys.pop("SCHOOL_BACKUP_KEY")}
        as_file = lambda d: "".join(f"{k}={v}\n" for k, v in sorted(d.items()))
        self.whole("service.env", as_file(keys), 0o600)
        self.whole("keeper.env", as_file(keys | mine), 0o600)
        self.whole("database_password", owner, 0o600)
        os.chmod(self.settings / "database_password", 0o400)
        if hasattr(os, "chown"):
            os.chown(self.settings / "database_password", 999, 999)  # the user of the database in its container; nobody else on the server has this number
        self.whole("school.env", as_file({"SCHOOL_HOST": host, "SCHOOL_SETTINGS": str(self.settings), "SCHOOL_BACKUP_PLACE": backup, "SCHOOL_COPIES": str(copies)}))

    def update(self, version: str, while_classes_run: bool) -> None:
        had = self.versions()
        if not had:
            raise Stop(f"Nothing runs here yet ({self.settings}). Use first.")
        old, new, before = had["NOW"], OTHER[had["NOW"]], had["SCHOOL_NOW"]
        if version == before:
            raise Stop(f"{version} is what runs now.")
        if not while_classes_run and (n := self.classes()):
            raise Stop(f"{n} lesson(s) run now. Wait for their end, or say --while-classes-run: the pages come back by themselves, a live face and a spoken answer stop for a moment.")
        if shutil.disk_usage(self.settings).free < SPACE * 2**30:
            raise Stop(f"Less than {SPACE} GB are free on the disk. First make room: docker image prune")
        log = Log(self, version, before)
        with log.step("build"):
            self.build(version)
        with log.step("backup"):
            said = self.compose("exec", "-T", "keeper", "python", "-m", "school", "backup", fails="No copy, no update", most=6 * 3600)
            log.backup = next(iter(re.findall(r"\d{4}-\d\d-\d\dT\d{4,6}Z", said)), "")
        with log.step("tables"):
            self.compose("run", "--rm", "tables", fails="The tables were not changed, and the old version goes on", SCHOOL_NEXT=version)
            self.compose("run", "--rm", "lay-pages", fails="The pages were not laid out", SCHOOL_NEXT=version)
        try:
            with log.step("start"):
                self.keep_versions(had | {f"SCHOOL_{new.upper()}": version})
                self.start(new)
            with log.step("check"):
                self.asks(new)
        except Stop:
            self.end(new)
            self.keep_versions(had)
            raise
        try:
            with log.step("change over"):
                self.send_to(new, version, before)
            with log.step("look"):
                self.look(version, AFTER)
        except Stop:
            if log.at == "look":
                try:
                    self.send_to(old, before, version)
                except Stop as no:  # both still run, and the server in front goes on with the new one: a person has to look
                    log.end("failed")
                    raise Stop(f"The way back did not work either, and both versions still run. {no}") from no
            self.end(new)
            self.keep_versions(had)
            log.end("went_back")
            raise
        self.keep_versions(had | {f"SCHOOL_{new.upper()}": version, "SCHOOL_NOW": version, "NOW": new})
        log.end("done")
        self.after(old)

    def back(self) -> None:
        """The version before, as it stands on this server. The tables stay as they are."""
        had = self.versions()
        if not had or had["SCHOOL_BLUE"] == had["SCHOOL_GREEN"]:
            raise Stop("No version before this one is here.")
        old = OTHER[had["NOW"]]
        version, before = had[f"SCHOOL_{old.upper()}"], had["SCHOOL_NOW"]
        log = Log(self, version, before)
        try:
            with log.step("start"):
                self.start(old)
            with log.step("check"):
                self.asks(old)
            with log.step("change over"):
                self.send_to(old, version, before)
        except Stop:
            self.end(old)
            raise
        self.keep_versions(had | {"SCHOOL_NOW": version, "NOW": old})
        log.end("done")
        self.after(had["NOW"])

    def look(self, version: str, seconds: float) -> None:
        """Again and again for a while: one good answer says little."""
        until, good, last = time.monotonic() + seconds, 0, None
        while True:
            try:
                self.from_outside(version)
                good += 1
                if good >= 3:
                    return
            except Stop as e:
                good, last = 0, e
            if time.monotonic() > until:
                raise last or Stop("The new version did not answer three times in a row")
            self.sleep(2)

    def after(self, old: str) -> None:
        """What is no longer needed. A mistake here does not touch what runs."""
        self.sleep(LEAVE)
        self.end(old)
        try:
            self.compose("up", "-d", "--no-deps", "keeper")
        except Stop as e:
            print(f"The keeper still has the old version: {e}")

    def end(self, colour: str) -> None:
        try:
            self.compose("rm", "--stop", "--force", colour)
        except Stop as e:
            print(f"{colour} did not stop: {e}")

    def mend(self) -> list[str]:
        """Docker starts again what ended, but not what hangs."""
        ill = [n for n in self.docker("ps", "--filter", "health=unhealthy", "--filter", "label=com.docker.compose.project=school", "--format", "{{.Names}}").split() if re.fullmatch(r"school-(blue|green|front)-\d+", n)]
        for name in ill:
            self.docker("restart", "--time", "20", name, fails=f"{name} did not start again")
            with open(self.settings / "record/mended.log", "a", encoding="utf-8") as f:
                f.write(f"{now()} {name} did not answer and was started again\n")
        return ill


class Log:
    """One update in the record: a line for each step, the last one counts. An update that the server itself broke off stays "running", and the next one says so."""

    def __init__(self, server: Server, version: str, before: str) -> None:
        self.server, self.began, self.version, self.before, self.backup, self.at, self.over = server, now(), version, before, "", "", False

    def write(self, result: str) -> None:
        line = {"began": self.began, "ended": None if result == "running" else now(), "before": self.before, "version": self.version, "result": result, "step": self.at if result != "done" else "", "backup": self.backup}
        self.server.record.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        with open(self.server.record, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def step(self, name: str) -> Log:
        self.at = name
        print(f"{datetime.now():%H:%M:%S}  {name}", flush=True)
        self.write("running")
        return self

    def end(self, result: str) -> None:
        self.over = True
        self.write(result)

    def __enter__(self) -> Log:
        return self

    def __exit__(self, kind: type | None, *_: object) -> None:
        # what fails before the change over has touched nobody; "look" and "change over" are the business of update(), which goes back first
        if kind and not self.over and self.at not in ("change over", "look"):
            self.end("failed")


ASKS = """import json, urllib.error, urllib.request
def ask(path, body=None):
    wish = urllib.request.Request("http://127.0.0.1:8900" + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", "Host": __import__("os").environ["SCHOOL_HOST"]})
    try:
        return urllib.request.urlopen(wish, timeout=20).status
    except urllib.error.HTTPError as no:
        return no.code
print(ask("/health"), ask("/me"), ask("/people/sign-in", {"login": "nobody@update.invalid", "password": "nobody"}))"""


def now_caddy(copies: list[str], version: str, before: str) -> str:
    """The changing part of the Caddyfile. The pages of the version before stay reachable: a page that is open since yesterday still loads its old files."""
    older = f"""
		@old {{
			file {{
				root /pages/{before}/site
				try_files {{path}}
			}}
		}}
		handle @old {{
			root * /pages/{before}/site
			file_server
		}}""" if before else ""
    return f"""# Written by server.py. Do not change it by hand: the next update writes it again.
(copies) {{
	to {' '.join(copies)}
}}

(pages) {{
	route {{
		@start path /
		rewrite @start /school.html
		import /pages/{version}/headers.caddy
		header Cache-Control no-cache
		@built path /assets/*
		header @built Cache-Control "public, max-age=31536000, immutable"
		@new {{
			file {{
				root /pages/{version}/site
				try_files {{path}}
			}}
		}}
		handle @new {{
			root * /pages/{version}/site
			file_server
		}}{older}
		respond 404
	}}
}}
"""


def _through_the_door(url: str):  # noqa: ANN202
    """To this very server, whatever the name service says at the moment; the certificate still has to be the right one for the name."""
    import http.client
    import socket

    class Here(http.client.HTTPSConnection):
        def connect(self) -> None:
            self.sock = ssl.create_default_context().wrap_socket(socket.create_connection(("127.0.0.1", 443), self.timeout), server_hostname=self.host)

    class Opens(urllib.request.HTTPSHandler):
        def https_open(self, wish):  # noqa: ANN001, ANN202
            return self.do_open(Here, wish)

    return urllib.request.build_opener(Opens).open(url, timeout=20)


def version_here() -> str:
    """The state of the repository. What is changed by hand on a server has no name, so it cannot be installed."""
    git = lambda *w: subprocess.run(["git", "-C", str(HERE), *w], capture_output=True, text=True).stdout.strip()
    if git("status", "--porcelain"):
        raise Stop("Files were changed by hand in this folder. Only a saved state can be installed.")
    return git("rev-parse", "--short=10", "HEAD")


def main(words: list[str] | None = None, server: Server | None = None) -> int:
    p = argparse.ArgumentParser(prog="server.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("first", "update", "back", "state", "mend"))
    p.add_argument("--settings", type=Path, default=Path(SETTINGS))
    p.add_argument("--host", default="")
    p.add_argument("--backup", default="")
    p.add_argument("--copies", type=int, default=1, choices=(1, 2, 3, 4))
    p.add_argument("--version", default="")
    p.add_argument("--while-classes-run", action="store_true")
    o = p.parse_args(words)
    server = server or Server(o.settings)
    lock = server.settings.parent / f".{server.settings.name}-update.lock"
    try:
        if o.what == "state":
            print(server.compose("ps", "--format", "table {{.Name}}\t{{.Status}}\t{{.Image}}"))
            print("\n".join(server.record.read_text("utf-8").splitlines()[-5:]) if server.record.is_file() else "No update yet.")
            return 0
        if o.what == "mend":
            if not lock.exists():  # never in the middle of an update
                server.mend()
            return 0
        if o.what != "back":
            o.version = o.version or version_here()
            if not VERSION.fullmatch(o.version):
                raise Stop("--version: small letters, digits, points and lines")
        try:
            lock.touch(exist_ok=False)
        except FileExistsError:
            raise Stop(f"Another update runs, or one was broken off: look at `state`, then delete {lock}") from None
        try:
            if o.what == "first":
                server.first(o.host, o.backup, o.copies, o.version)
            elif o.what == "update":
                server.update(o.version, o.while_classes_run)
            else:
                server.back()
        finally:
            lock.unlink(missing_ok=True)
    except Stop as e:
        print(f"Stopped. {e}", file=sys.stderr)
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
