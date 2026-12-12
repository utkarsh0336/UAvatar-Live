"""Access control for a hosted deployment.

A visitor types an access code once. The server compares its SHA-256 with ACCESS_CODE_HASHES (it never holds the
plain codes) and, on a match, sets a signed HttpOnly cookie. The call WebSocket and the clip route refuse requests
without a valid cookie. Wrong guesses are rate-limited per client address.

Create a hash on the server, without putting the code in shell history:
    python -m uav_backend.access hash        (reads the code from stdin)
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sys
import threading
import time

COOKIE = "uav_access"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


class AccessGate:
    def __init__(self, code_hashes: list[str], secret: str, ttl_s: int = 12 * 3600, secure_cookie: bool = True,
                 max_failures: int = 5, window_s: int = 600):
        self.hashes = [h.strip().lower() for h in code_hashes if h.strip()]
        self.required = bool(self.hashes)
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

    def check_code(self, code: str, client: str) -> bool:
        h = hash_code(code)
        ok = any(hmac.compare_digest(h, x) for x in self.hashes)
        if not ok:
            with self._lock:
                self._fails.setdefault(client, []).append(time.time())
        return ok

    # --- cookies -----------------------------------------------------------------------------------------------------
    def _sign(self, payload: str) -> str:
        return hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()

    def issue(self) -> str:
        payload = f"{int(time.time()) + self.ttl_s}.{secrets.token_hex(8)}"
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
            if sig and hmac.compare_digest(sig, self._sign(payload)) and exp.isdigit() and int(exp) > time.time():
                return True
        return False


def main(argv: list[str]) -> int:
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
