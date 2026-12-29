"""Hosted-mode checks: access gate, cookie, rate limit, static serving, health redaction, WebSocket refusal.

Runs without models: the App gets tiny stand-ins for STT/TTS/LLM.
    python -m tests.test_hosted
"""
from __future__ import annotations

import http.client
import json
import tempfile
import threading
import time
from pathlib import Path

from uav_backend.access import AccessGate, hash_code
from uav_backend.config import Settings
from uav_backend.server import App, serve
from uav_backend.video_replies import BoundedRenderer, ClipStore, RenderJob, RenderResult

PASSED = 0


def check(cond: bool, what: str) -> None:
    global PASSED
    if not cond:
        raise AssertionError(what)
    PASSED += 1
    print("ok", what)


class Stub:
    pass


def test_gate() -> None:
    code = "correct-horse-battery"
    g = AccessGate([hash_code(code)], "s" * 40, ttl_s=60, max_failures=3)
    check(g.required, "gate is required when hashes are set")
    check(not g.allowed(None) and not g.allowed("other=1"), "no cookie -> refused")
    check(g.check_code(code, "1.2.3.4"), "right code accepted")
    cookie = g.issue()
    check("HttpOnly" in cookie and "Secure" in cookie and "SameSite=Strict" in cookie, "cookie flags")
    value = cookie.split(";", 1)[0]
    check(g.allowed(f"a=b; {value}"), "signed cookie accepted")
    check(not g.allowed(value[:-1] + ("0" if value[-1] != "0" else "1")), "tampered signature refused")
    payload = value.split("=", 1)[1].rsplit(".", 1)[0]
    exp, rnd = payload.split(".")
    forged = f"{int(exp) + 999}.{rnd}"
    check(not g.allowed(f"uav_access={forged}.{value.rsplit('.', 1)[1]}"), "changed expiry refused")
    other = AccessGate([hash_code(code)], "t" * 40)
    check(not other.allowed(value), "cookie from another secret refused")
    for _ in range(3):
        g.check_code("wrong", "9.9.9.9")
    check(g.limited("9.9.9.9") and not g.limited("1.2.3.4"), "rate limit per client after 3 failures")
    expired = AccessGate([hash_code(code)], "s" * 40, ttl_s=-1)
    check(not expired.allowed(expired.issue().split(";", 1)[0]), "expired cookie refused")
    check(AccessGate([], "").allowed(None), "no hashes -> open (local mode)")


def test_clipstore_and_bound() -> None:
    cs = ClipStore()
    p = Path("x.mp4")
    t = cs.add(p, owner="alice")
    check(cs.get(t, "alice") == p and cs.get(t, "bob") is None and cs.get(t, None) is None, "clip only for its owner")
    cs.drop(t)
    check(cs.get(t, "alice") is None, "dropped clip token stops working")
    check(cs.get(cs.add(p), None) == p, "unowned clip (local mode) still served")

    class Slow:
        name, label, is_fixture = "slow", "Slow", True

        def __init__(self):
            self.calls = 0
            self.release = threading.Event()

        def render(self, job):
            self.calls += 1
            self.release.wait(5)
            return RenderResult(ok=True)

    inner = Slow()
    b = BoundedRenderer(inner, max_active=1, max_waiting=1)
    jobs = [RenderJob(job_id=f"j{i}", turn_id=i, job_dir=Path("."), text="t") for i in range(3)]
    out: dict[int, RenderResult] = {}
    ths = [threading.Thread(target=lambda i=i: out.__setitem__(i, b.render(jobs[i]))) for i in range(2)]
    ths[0].start()
    time.sleep(0.2)
    ths[1].start()
    time.sleep(0.3)
    third = b.render(jobs[2])
    check(not third.ok and third.error.startswith("busy"), "third job from any caller refused: queue bounded")
    jobs[1].cancel.set()
    time.sleep(0.8)
    check(1 in out and out[1].cancelled_before_start, "cancelled waiting job leaves without rendering")
    inner.release.set()
    ths[0].join(5)
    check(out[0].ok and inner.calls == 1, "only one job reached the renderer")


def _req(port: int, method: str, path: str, body: dict | None = None, headers: dict | None = None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"} if data else {}
    h.update(headers or {})
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = (r.status, dict(r.getheaders()), r.read())
    c.close()
    return out


def test_server() -> None:
    code = "nancy-preview-code-01"
    with tempfile.TemporaryDirectory() as td:
        static = Path(td, "dist")
        (static / "assets").mkdir(parents=True)
        (static / "index.html").write_text("<!doctype html><title>UAvatar-Live</title>", encoding="utf-8")
        (static / "assets" / "app-abc.js").write_text("console.log(1)", encoding="utf-8")
        (static / "local-media" / "sofia").mkdir(parents=True)
        (static / "local-media" / "sofia" / "iris-26.bin").write_bytes(b"face")
        media = Path(td, "media")
        media.mkdir()
        (media / "nancy-portrait.png").write_bytes(b"\x89PNG fake")
        Path(td, "secret.txt").write_text("nope", encoding="utf-8")
        s = Settings(llm_provider="fixture", deploy_mode="hosted", host="127.0.0.1", port=0,
                     public_origins="https://nancy.example.com", access_code_hashes=hash_code(code),
                     session_secret="x" * 48, static_dir=str(static), media_dir=str(media), trust_proxy=True)
        app = App(s, stt=Stub(), tts=Stub(), llm=Stub())
        srv = serve(s, app)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            st, _, body = _req(port, "GET", "/api/health")
            check(st == 200 and set(json.loads(body)) == {"ok", "active_calls"}, "hosted health hides configuration")
            st, _, body = _req(port, "GET", "/api/access")
            a = json.loads(body)
            check(a == {"required": True, "ok": False, "video_replies": False, "live_video": False, "calls_available": True}, "access info: required, no video, no live video, call free")
            ws_headers = {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": "dGhlIHNhbXBsZQ==",
                          "Sec-WebSocket-Version": "13", "Origin": "https://nancy.example.com"}
            st, _, _ = _req(port, "GET", "/ws", headers=ws_headers)
            check(st == 401, "WebSocket without cookie -> 401")
            st, _, _ = _req(port, "GET", "/api/clip/abc.mp4")
            check(st == 401, "clip without cookie -> 401")
            st, _, _ = _req(port, "POST", "/api/access", {"code": "x"}, {"Origin": "https://evil.example"})
            check(st == 403, "access POST from a foreign origin -> 403")
            st, hdr, _ = _req(port, "POST", "/api/access", {"code": "wrong"}, {"X-Forwarded-For": "5.5.5.5"})
            check(st == 401 and "Set-Cookie" not in hdr, "wrong code -> 401, no cookie")
            st, hdr, _ = _req(port, "POST", "/api/access", {"code": code}, {"Origin": "https://nancy.example.com"})
            cookie = hdr.get("Set-Cookie", "").split(";", 1)[0]
            check(st == 200 and cookie.startswith("uav_access="), "right code -> cookie")
            st, _, body = _req(port, "GET", "/api/access", headers={"Cookie": cookie})
            check(json.loads(body)["ok"] is True, "cookie recognised")
            app.active = 1  # a call is running: the next one is refused after the access check
            st, _, _ = _req(port, "GET", "/ws", headers={**ws_headers, "Cookie": cookie})
            check(st == 409, "second concurrent call -> 409")
            app.active = 0
            ws_bad_origin = {**ws_headers, "Cookie": cookie, "Origin": "http://127.0.0.1:5173"}
            st, _, _ = _req(port, "GET", "/ws", headers=ws_bad_origin)
            check(st == 403, "hosted mode drops the localhost dev origins")
            for _ in range(5):
                _req(port, "POST", "/api/access", {"code": "nope"}, {"X-Forwarded-For": "7.7.7.7"})
            st, _, _ = _req(port, "POST", "/api/access", {"code": code}, {"X-Forwarded-For": "7.7.7.7"})
            check(st == 429, "5 wrong codes -> 429 even for the right code")
            st, hdr, body = _req(port, "GET", "/")
            check(st == 200 and b"UAvatar-Live" in body and hdr.get("X-Frame-Options") == "DENY", "index + headers")
            st, _, body = _req(port, "GET", "/some/route")
            check(st == 200 and b"UAvatar-Live" in body, "SPA fallback")
            st, hdr, _ = _req(port, "GET", "/assets/app-abc.js")
            check(st == 200 and "immutable" in hdr.get("Cache-Control", ""), "hashed asset cached")
            st, _, body = _req(port, "GET", "/local-media/sofia/iris-26.bin")
            check(st == 200 and body == b"face", "Sofia's face comes from the built website, not from MEDIA_DIR")
            st, _, _ = _req(port, "GET", "/assets/missing.js")
            check(st == 404, "missing asset -> 404, not index")
            st, hdr, body = _req(port, "HEAD", "/")
            check(st == 200 and body == b"" and int(hdr.get("Content-Length", "0")) > 0, "HEAD answers without a body")
            st, _, body = _req(port, "GET", "/api/access")
            check(json.loads(body)["calls_available"] is True, "calls_available reported")
            sid = app.gate.session_id(cookie)
            clip = Path(td, "c.mp4")
            clip.write_bytes(b"\x00" * 100)
            tok = app.clips.add(clip, owner=sid)
            st, _, _ = _req(port, "GET", f"/api/clip/{tok}.mp4", headers={"Cookie": cookie})
            check(st == 200 and sid, "owner gets its clip")
            st2, hdr2, _ = _req(port, "POST", "/api/access", {"code": code}, {"Origin": "https://nancy.example.com"})
            other = hdr2.get("Set-Cookie", "").split(";", 1)[0]
            st, _, _ = _req(port, "GET", f"/api/clip/{tok}.mp4", headers={"Cookie": other})
            check(st == 404, "another visitor with a valid code cannot fetch someone else's clip")
            st, _, body = _req(port, "GET", "/local-media/nancy-portrait.png")
            check(st == 200 and body.startswith(b"\x89PNG"), "portrait served from MEDIA_DIR")
            for bad in ("/../secret.txt", "/%2e%2e/secret.txt", "/local-media/../secret.txt"):
                st, _, body = _req(port, "GET", bad)
                check(b"nope" not in body, f"no traversal: {bad}")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    t0 = time.time()
    test_gate()
    test_clipstore_and_bound()
    test_server()
    print(f"done: {PASSED} checks passed in {time.time() - t0:.1f}s")
