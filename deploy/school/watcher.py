#!/usr/bin/env python3
"""The watchman: looks at the school from outside, like a browser, and says when something is wrong. It needs only Python, no package, and never the database or a login.

    python3 watcher.py watch.json              one look, for a clock (cron, a systemd timer); ends with 1 while something is wrong
    python3 watcher.py watch.json --every 60   looks again and again

It looks best from another machine than the server: then it also says that the server is gone. What lies on a disk (space, the copies) it can only see where that disk is, so the
second place of the copies is a good home for it. `watch.json`; what is not named is not looked at:

    {"host": "school.example.com",            /health of the service, the page, http that must lead to https, the days of the certificate
     "disks": ["/"],                          free space
     "copies": "/mnt/second-place",           the age of the last copy, and of the last proof that a copy comes back
     "tell": "/var/lib/school-watch",         state.json: how everything is now; changes.log: a line for each change
     "mail": {"to": [...], "from": "...", "server": "...", "port": 587, "user": "...", "password_file": "..."}}     only if the operator wants mails

A thing is wrong after `LOOKS` looks in a row, so that one lost answer wakes nobody up; space, certificate and copies at once. A mail goes out when something becomes wrong, each day while it
stays so, and when it is well again. No mail holds the name of a person or anything of a school.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import smtplib
import ssl
import sys
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

LOOKS = 3
SLOW = 5.0  # seconds
DISK, DISK_NEARLY_FULL = 0.15, 0.05  # free share
DAYS, DAYS_NOW = 20, 7  # of the certificate: Caddy renews it 30 days before its end
COPY, PROOF = timedelta(hours=27), timedelta(days=9)  # a copy each night, a proof each week
AGAIN = timedelta(days=1)
WAIT = 15  # seconds for one answer


def _get(host: str, path: str, tls: ssl.SSLContext | None, port: int = 0) -> tuple[int, bytes, dict[str, str], dict]:
    line = http.client.HTTPSConnection(host, port or 443, timeout=WAIT, context=tls) if tls else http.client.HTTPConnection(host, port or 80, timeout=WAIT)
    try:
        line.request("GET", path, headers={"User-Agent": "school-watch"})
        certificate = line.sock.getpeercert() if tls and line.sock else {}
        answer = line.getresponse()
        return answer.status, answer.read(2**20), {k.lower(): v for k, v in answer.getheaders()}, certificate
    finally:
        line.close()


def website(host: str, tls: ssl.SSLContext, ports: tuple[int, int] = (443, 80)) -> dict[str, str]:
    """What is wrong, by its name; "" is well."""
    found = {}
    for name, path, want in (("service", "/school-api/health", b""), ("pages", "/", b'id="root"')):
        began = time.monotonic()
        try:
            status, content, _, certificate = _get(host, path, tls, ports[0])
            took = time.monotonic() - began
            found[name] = f"answers with {status}" if status != 200 else "answers with something else" if want not in content else f"answers only after {took:.0f} seconds" if took > SLOW else ""
            ends = ssl.cert_time_to_seconds(certificate["notAfter"])
            days = (ends - time.time()) / 86400
            found["certificate"] = f"ends in {days:.0f} days" if days < DAYS else ""
        except ssl.SSLCertVerificationError as e:
            found["certificate"] = f"is not valid: {e.verify_message}"
            found[name] = "cannot be reached safely"
        except (OSError, http.client.HTTPException) as e:
            found[name] = f"does not answer ({type(e).__name__})"
    try:
        status, _, headers, _ = _get(host, "/", None, ports[1])
        found["only https"] = "" if status in (301, 302, 307, 308) and headers.get("location", "").startswith(f"https://{host}") else f"somebody who comes with http gets {status} and is not sent to https"
    except (OSError, http.client.HTTPException):
        found["only https"] = ""  # nobody answers there: also nobody comes in without https
    return found


def disks(paths: list[str]) -> dict[str, str]:
    found = {}
    for path in paths:
        try:
            use = shutil.disk_usage(path)
            found[f"disk {path}"] = f"only {use.free / 2**30:.1f} GB are free ({use.free / use.total:.0%})" if use.free / use.total < DISK else ""
        except OSError as e:
            found[f"disk {path}"] = f"is not there ({type(e).__name__})"
    return found


def copies(place: str, now: datetime) -> dict[str, str]:
    """Reads only the small files beside the sealed copies (school/backup.py): when they were made, and when one came back."""
    def newest(files: list[Path], word: str) -> datetime | None:
        found = []
        for file in files:
            try:
                found.append(datetime.fromisoformat(json.loads(file.read_text("utf-8"))[word]))
            except (OSError, ValueError, KeyError):
                continue
        return max(found, default=None)
    made, proven = newest(list(Path(place).glob("copies/*/copy.json")), "made_at"), newest([Path(place) / "proof.json"], "proven_at")
    old = lambda at, most, never: never if at is None else f"is {(now - at).total_seconds() / 3600:.0f} hours old" if now - at > most else ""
    return {"last copy": old(made, COPY, "was never made, or its place is not there"), "proof of a copy": old(proven, PROOF, "was never made")}


def urgent(name: str, text: str) -> bool:
    return not (name == "certificate" and "ends in" in text and int(text.split()[2]) >= DAYS_NOW or "only after" in text or name == "proof of a copy"
                or name.startswith("disk") and "%" in text and int(text.rsplit("(", 1)[1].rstrip("%)")) >= DISK_NEARLY_FULL * 100)


def look(settings: dict, before: dict, now: datetime, tls: ssl.SSLContext | None = None, ports: tuple[int, int] = (443, 80)) -> tuple[dict, list[str]]:
    """The state now, out of what was seen and the state before; and the changes, in words."""
    seen = {}
    if settings.get("host"):
        seen |= website(settings["host"], tls or ssl.create_default_context(), ports)
    seen |= disks(settings.get("disks", []))
    if settings.get("copies"):
        seen |= copies(settings["copies"], now)
    things, changes = {}, []
    for name, text in seen.items():
        had = before.get("things", {}).get(name, {"wrong": False, "since": now.isoformat(), "bad": 0})
        bad = had["bad"] + 1 if text else 0
        wrong = bool(text) and (had["wrong"] or bad >= (LOOKS if name in ("service", "pages", "only https") else 1))
        things[name] = {"wrong": wrong, "text": text, "since": had["since"] if wrong == had["wrong"] else now.isoformat(), "bad": bad, "urgent": wrong and urgent(name, text)}
        if wrong != had["wrong"]:
            changes.append(f"{name}: {text}" if wrong else f"{name}: well again, it was wrong since {had['since'][:16].replace('T', ' ')}")
    return {"at": now.isoformat(), "things": things, "told_at": before.get("told_at", ""), "not_told": before.get("not_told", [])}, changes


def tell(settings: dict, state: dict, changes: list[str], now: datetime) -> None:
    """Into the files always; as a mail when the operator gave an address and a server. What could not be sent is sent with the next one."""
    folder = Path(settings["tell"])
    folder.mkdir(parents=True, exist_ok=True)
    if changes:
        with open(folder / "changes.log", "a", encoding="utf-8") as f:
            f.writelines(f"{now.isoformat(timespec='seconds')} {c}\n" for c in changes)
    mail = settings.get("mail") or {}
    if mail.get("to") and mail.get("server"):
        still = [f"{n}: {t['text']} (since {t['since'][:16].replace('T', ' ')})" for n, t in state["things"].items() if t["wrong"]]
        waiting = state["not_told"] + changes
        if waiting or still and now - datetime.fromisoformat(state["told_at"] or "2000-01-01T00:00:00+00:00") > AGAIN:
            try:
                _send(mail, settings.get("host", "the school"), waiting, still, any(t["urgent"] for t in state["things"].values()))
                state["told_at"], state["not_told"], state["mail"] = now.isoformat(), [], ""
            except (OSError, smtplib.SMTPException) as e:
                state["not_told"], state["mail"] = waiting[-50:], f"The mail could not be sent ({type(e).__name__})"
    part = folder / "state.json.part"
    part.write_text(json.dumps(state, indent=1), "utf-8")
    os.replace(part, folder / "state.json")


def _send(mail: dict, host: str, changes: list[str], still: list[str], now_: bool) -> None:
    said = EmailMessage()
    said["Subject"] = f"{host}: {'please look now' if now_ else 'something is wrong' if still else 'all is well again'}"
    said["From"], said["To"] = mail.get("from") or mail["to"][0], ", ".join(mail["to"])
    said.set_content("\n".join([*(["New:", *(f"- {c}" for c in changes), ""] if changes else []), *(["Wrong now:", *(f"- {s}" for s in still), ""] if still else ["Everything that is looked at is well.", ""]),
                                "What to do: docs/school/papers/SERVER.md, part \"When something is wrong\"."]))
    with smtplib.SMTP(mail["server"], int(mail.get("port", 587)), timeout=WAIT) as line:
        line.ehlo()
        if line.has_extn("starttls"):
            line.starttls(context=ssl.create_default_context())
            line.ehlo()
        elif mail.get("password_file"):
            raise smtplib.SMTPException("no encryption: the password is not sent")
        if mail.get("password_file"):
            line.login(mail.get("user", ""), Path(mail["password_file"]).read_text("utf-8").strip())
        line.send_message(said)


def once(settings: dict, **how: object) -> bool:
    now, file = datetime.now(timezone.utc), Path(settings["tell"]) / "state.json"
    try:
        before = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        before = {}
    state, changes = look(settings, before, now, **how)
    tell(settings, state, changes, now)
    for c in changes:
        print(c, flush=True)
    return not any(t["wrong"] for t in state["things"].values())


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("settings", type=Path)
    p.add_argument("--every", type=float, default=0)
    o = p.parse_args()
    while True:
        well = once(json.loads(o.settings.read_text("utf-8")))
        if not o.every:
            return 0 if well else 1
        time.sleep(max(10.0, o.every))


if __name__ == "__main__":
    sys.exit(main())
