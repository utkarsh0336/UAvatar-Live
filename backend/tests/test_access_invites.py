"""Invitations: add, log in, cookie, revoke (kills code and issued cookie), expiry. Run: python -m tests.test_access_invites"""
import contextlib
import io
import os
import tempfile
import time

from uav_backend import access as A


def main() -> int:
    d = tempfile.mkdtemp()
    f = os.path.join(d, "invites.json")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        A.invite_cli(f, ["add", "alice", "1"])
        A.invite_cli(f, ["add", "bob", "0.00001"])
    alice, bob = buf.getvalue().split()
    g = A.AccessGate([], "k" * 64, secure_cookie=False, invites_file=f)
    assert g.required, "invites file makes access required"
    inv = g.admit(alice, "c1")
    assert inv and g.admit("wrong-code-123", "c1") is None
    ck = g.issue(inv).split(";")[0]
    assert g.allowed(ck), "cookie of an active invitation works"
    name, _, value = ck.partition("=")
    assert not g.allowed(f"{name}={value.rpartition('.')[0]}.\xe9"), "a cookie with a letter outside ASCII is refused, not an error"
    time.sleep(1.1)
    assert g.admit(bob, "c2") is None, "expired invitation refused"
    with contextlib.redirect_stdout(io.StringIO()):
        A.invite_cli(f, ["revoke", "alice"])
    os.utime(f, (time.time() + 5, time.time() + 5))
    assert not g.allowed(ck) and g.admit(alice, "c1") is None, "revoke kills code and issued cookie"
    print("6 invitation checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
