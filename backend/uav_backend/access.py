"""Access control for a hosted deployment.

A visitor types an access code once. The server compares its SHA-256 with ACCESS_CODE_HASHES (it never holds the
plain codes) and, on a match, sets a signed HttpOnly cookie. The call WebSocket and the clip route refuse requests
without a valid cookie. Wrong guesses are rate-limited per client address.

Create a hash on the server, without putting the code in shell history:
    python -m uav_backend.access hash        (reads the code from stdin)

Invitations (ACCESS_INVITES_FILE, private JSON outside the web root; re-read when it changes): one code per invitee,
with expiry; revoking an invitation also invalidates cookies already issued for it. On the server:
    python -m uav_backend.access invite add <label> [days]   prints the new code ONCE (only its hash is stored)
    python -m uav_backend.access invite revoke <label>
    python -m uav_backend.access invite list
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time

COOKIE = "uav_access"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


class AccessGate:
    def __init__(self, code_hashes: list[str], secret: str, ttl_s: int = 12 * 3600, secure_cookie: bool = True,
                 max_failures: int = 5, window_s: int = 600, invites_file: str = ""):
        self.hashes = [h.strip().lower() for h in code_hashes if h.strip()]
        self.invites_file = invites_file
        self._inv: list[dict] = []
        self._inv_mtime = -1.0
        self.required = bool(self.hashes) or bool(invites_file)
        self.key = (secret or secrets.token_hex(32)).encode()
        self.ttl_s = ttl_s
        self.secure_cookie = secure_cookie
        self.max_failures = max_failures
        self.window_s = window_s
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    # --- codes -------------------------------------------------------------------------------------------------------
    def limited(self, client: str) -> bool:
        now = time.time()
        with self._lock:
            recent = [t for t in self._fails.get(client, []) if now - t < self.window_s]
            self._fails[client] = recent
            return len(recent) >= self.max_failures

    def invites(self) -> list[dict]:
        """Current invitations (reloaded when the file changes)."""
        if not self.invites_file:
            return []
        try:
            m = os.path.getmtime(self.invites_file)
        except OSError:
            return []
        if m != self._inv_mtime:
            try:
                self._inv = json.loads(open(self.invites_file, encoding="utf-8").read())
                self._inv_mtime = m
            except (OSError, ValueError):
                pass
        return self._inv

    def _invite_ok(self, inv_id: str) -> bool:
        now = time.time()
        return any(i.get("id") == inv_id and not i.get("revoked") and float(i.get("expires") or 0) > now
                   for i in self.invites())

    def match(self, code: str) -> str | None:
        """'' for a legacy shared code, the invitation id for an invitation code, None for no match."""
        h = hash_code(code)
        if any(hmac.compare_digest(h, x) for x in self.hashes):
            return ""
        for i in self.invites():
            if hmac.compare_digest(h, i.get("hash", "")) and self._invite_ok(i.get("id", "")):
                return i["id"]
        return None

    def admit(self, code: str, client: str) -> str | None:
        """Invitation id ('' for a legacy code) on success, None on a wrong code (counted for rate limiting)."""
        m = self.match(code)
        if m is None:
            with self._lock:
                self._fails.setdefault(client, []).append(time.time())
        return m

    def check_code(self, code: str, client: str) -> bool:
        ok = self.match(code) is not None
        if not ok:
            with self._lock:
                self._fails.setdefault(client, []).append(time.time())
        return ok

    # --- cookies -----------------------------------------------------------------------------------------------------
    def _sign(self, payload: str) -> str:
        return hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()

    def issue(self, invite_id: str = "") -> str:
        nonce = secrets.token_hex(8) + (f"-{invite_id}" if invite_id else "")
        payload = f"{int(time.time()) + self.ttl_s}.{nonce}"
        attrs = f"Path=/; Max-Age={self.ttl_s}; HttpOnly; SameSite=Strict"
        if self.secure_cookie:
            attrs += "; Secure"
        return f"{COOKIE}={payload}.{self._sign(payload)}; {attrs}"

    def clear(self) -> str:
        return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict" + ("; Secure" if self.secure_cookie else "")

    def session_id(self, cookie_header: str | None) -> str | None:
        """The random part of a valid access cookie: identifies one visitor's browser. None if open or invalid."""
        if not self.required:
            return None
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE and self.allowed(part.strip()):
                return value.rpartition(".")[0].split(".", 1)[1]
        return None

    def allowed(self, cookie_header: str | None) -> bool:
        if not self.required:
            return True
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name != COOKIE:
                continue
            payload, _, sig = value.rpartition(".")
            exp = payload.split(".", 1)[0]
            if sig and sig.isascii() and hmac.compare_digest(sig, self._sign(payload)) and exp.isdigit() and int(exp) > time.time():
                nonce = payload.split(".", 1)[1] if "." in payload else ""
                inv = nonce.split("-", 1)[1] if "-" in nonce else ""
                if inv and not self._invite_ok(inv):
                    return False  # invitation revoked or expired: its cookies stop working too
                return True
        return False


def invite_cli(path: str, argv: list[str]) -> int:
    inv = json.loads(open(path, encoding="utf-8").read()) if os.path.isfile(path) else []
    cmd = argv[:1]
    if cmd == ["add"] and len(argv) >= 2:
        label, days = argv[1], float(argv[2]) if len(argv) > 2 else 14
        code = f"nancy-{secrets.token_urlsafe(12)}"
        inv.append({"id": secrets.token_hex(4), "label": label, "hash": hash_code(code),
                    "created": time.time(), "expires": time.time() + days * 86400, "revoked": False})
        print(code)  # shown once; only the hash is kept
    elif cmd == ["revoke"] and len(argv) >= 2:
        n = 0
        for i in inv:
            if i["label"] == argv[1] and not i["revoked"]:
                i["revoked"], n = True, n + 1
        print(f"revoked {n}", file=sys.stderr)
    elif cmd == ["list"]:
        for i in inv:
            state = "revoked" if i["revoked"] else ("expired" if i["expires"] < time.time() else "active")
            print(f"{i['id']} {i['label']:20s} {state:8s} until {time.strftime('%Y-%m-%d %H:%M', time.gmtime(i['expires']))} UTC")
        return 0
    else:
        print("usage: invite add <label> [days] | invite revoke <label> | invite list", file=sys.stderr)
        return 2
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(inv, fh, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["invite"]:
        path = os.environ.get("ACCESS_INVITES_FILE", "")
        if not path:
            print("ACCESS_INVITES_FILE is not set", file=sys.stderr)
            return 2
        return invite_cli(path, argv[1:])
    if argv[:1] != ["hash"]:
        print("usage: python -m uav_backend.access hash   (then type the access code and press Enter)", file=sys.stderr)
        return 2
    code = sys.stdin.readline().strip()
    if len(code) < 12:
        print("Use an access code of at least 12 characters.", file=sys.stderr)
        return 2
    print(hash_code(code))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
