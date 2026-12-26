"""The page "Talk with Eitan" for our admin, step e of prompt 14: the price, what is left of the wall, one button. Only on this PC (127.0.0.1).

    python -m trainer gpu talk [port]

A click starts the live lesson on the card of Modal and the tunnel; the pages of the module open against the service on the card. It ends by itself after
20 minutes, at the wall, or when the page is closed (it is asked every 10 seconds whether it is still open). Afterwards: everything stopped and the proof.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..settings import REPO
from . import cloud, prompt14

TEXTS = {
    "en": {"title": "Talk with Eitan", "price": "Price an hour on the card", "left": "Left of this month's wall", "spent": "Spent this month", "start": "Start",
           "stop": "End now", "open": "Open the lesson", "ends": "Ends by itself after 20 minutes, or when this page is closed.", "off": "Off", "starting": "Starting the card ...",
           "ready": "Eitan is ready", "ended": "Ended. Nothing runs any more.", "no": "Not now"},
    "he": {"title": "לדבר עם איתן", "price": "מחיר לשעה בכרטיס", "left": "נשאר מהגבול של החודש", "spent": "הוצא החודש", "start": "להתחיל", "stop": "לסיים עכשיו",
           "open": "לפתוח את השיעור", "ends": "מסתיים מעצמו אחרי 20 דקות, או כשהדף נסגר.", "off": "כבוי", "starting": "הכרטיס מתחיל ...", "ready": "איתן מוכן",
           "ended": "הסתיים. שום דבר לא רץ יותר.", "no": "לא עכשיו"},
    "ar": {"title": "تحدّث مع إيتان", "price": "السعر في الساعة على البطاقة", "left": "المتبقي من حدّ هذا الشهر", "spent": "ما صُرف هذا الشهر", "start": "ابدأ",
           "stop": "أنهِ الآن", "open": "افتح الدرس", "ends": "ينتهي تلقائيًا بعد 20 دقيقة، أو عند إغلاق هذه الصفحة.", "off": "متوقف", "starting": "البطاقة تبدأ ...",
           "ready": "إيتان جاهز", "ended": "انتهى. لا شيء يعمل الآن.", "no": "ليس الآن"},
}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Talk with Eitan</title>
<style>body{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f6f7f9;color:#14171a}main{max-width:34rem;margin:2rem auto;padding:1.5rem;background:#fff;border-radius:12px;
box-shadow:0 1px 4px #0002}h1{font-size:1.5rem;margin:0 0 1rem}dl{display:grid;grid-template-columns:1fr auto;gap:.4rem 1rem}dd{margin:0;font-weight:600;text-align:end}
button,a.go{font:inherit;padding:.7rem 1.2rem;border-radius:8px;border:0;cursor:pointer;margin:.3rem .3rem 0 0;display:inline-block;text-decoration:none}
#start{background:#0b6bcb;color:#fff}#stop{background:#c62828;color:#fff}a.go{background:#2e7d32;color:#fff}button:disabled{opacity:.45;cursor:default}
#state{margin:1rem 0;font-weight:600}nav button{background:#e8eaed;padding:.3rem .7rem}:focus-visible{outline:3px solid #f9a825;outline-offset:2px}</style></head>
<body><main><nav aria-label="Language"><button data-l="en">English</button><button data-l="he">עברית</button><button data-l="ar">العربية</button></nav>
<h1 data-t="title"></h1><dl><dt data-t="price"></dt><dd id="price"></dd><dt data-t="spent"></dt><dd id="spent"></dd><dt data-t="left"></dt><dd id="left"></dd></dl>
<p data-t="ends"></p><p id="state" role="status" aria-live="polite"></p><button id="start" data-t="start"></button><button id="stop" data-t="stop"></button>
<a id="go" class="go" data-t="open" target="_blank" hidden></a></main><script>
const T=__TEXTS__;let l=localStorage.talkLang||"en",s={};
const put=()=>{document.documentElement.lang=l;document.documentElement.dir=l==="en"?"ltr":"rtl";document.querySelectorAll("[data-t]").forEach(e=>e.textContent=T[l][e.dataset.t]);
 const d=v=>v==null?"…":"$"+Number(v).toFixed(2);price.textContent=d(s.hourly);spent.textContent=d(s.spent);left.textContent=d(s.left);
 state.textContent=s.state?T[l][s.state]||s.state:"";start.disabled=s.state==="starting"||s.state==="ready"||!s.allowed;stop.disabled=!(s.state==="starting"||s.state==="ready");
 go.hidden=!(s.state==="ready"&&s.page);if(s.page)go.href=s.page;if(!s.allowed&&s.state==="off")state.textContent=T[l].no+": "+(s.why||"");};
const K="__TOKEN__",ask=async(m="GET",p="/state")=>{s=await(await fetch(p+"?t="+K,{method:m})).json();put();};
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{l=localStorage.talkLang=b.dataset.l;put();});
start.onclick=()=>ask("POST","/start");stop.onclick=()=>ask("POST","/stop");addEventListener("pagehide",()=>navigator.sendBeacon("/stop?t="+K));
ask();setInterval(()=>ask("POST","/here"),10000);</script></body></html>"""


class Talk:
    """One live lesson at a time."""

    def __init__(self) -> None:
        self.state, self.page, self.why, self.seen, self.lock = "off", "", "", time.monotonic(), threading.Lock()
        self.vite: subprocess.Popen | None = None

    def numbers(self) -> dict:
        try:
            book, r = cloud.ledger(), cloud.rates()
            parts = cloud.bill_parts()
            stored = cloud.stored_dollars(book, r, parts)
            so_far = cloud.spent(book, parts["all"], parts["volumes"])
            allowed = cloud.wall("e", so_far, book, stored)
            why = "" if allowed else ("the judges have not said yet that step c was good" if book.get("judged", {}).get("c") != "good" else "the wall of the month is reached")
            return {"hourly": cloud.per_hour(r, gpu=True), "spent": so_far + stored, "left": max(0.0, cloud.MONTH - so_far - stored), "allowed": allowed > 0.1, "why": why}
        except Exception as e:  # noqa: BLE001 - shown on the page, without any key
            return {"allowed": False, "why": str(e)}

    def show(self) -> dict:
        return self.numbers() | {"state": self.state, "page": self.page}

    def start(self) -> None:
        with self.lock:
            if self.state in ("starting", "ready") or not self.numbers()["allowed"]:
                return
            self.state, self.seen = "starting", time.monotonic()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        def looked(line: str) -> None:
            if line.startswith("Open: the service on the card answers at "):
                port = int(line.split("127.0.0.1:")[1].split(",")[0])
                self.page = self._pages(port)
                self.state = "ready"

        try:
            self._live(looked)
        except Exception as e:  # noqa: BLE001 - said on the page
            self.why = str(e)
        finally:
            self._end_pages()
            self.state = "ended"

    def _live(self, looked) -> None:
        prompt14.live("e", None, looked, minutes=cloud.LIVE_MINUTES, wait=self._wait)

    def _wait(self) -> None:
        """While the page is open and the 20 minutes are not over."""
        end = time.monotonic() + cloud.LIVE_MINUTES * 60
        while self.state in ("starting", "ready") and time.monotonic() < end and time.monotonic() - self.seen < 30:
            time.sleep(1)

    def stop(self) -> None:
        self.state = "ended" if self.state in ("starting", "ready") else self.state
        if (program := cloud.RUNNING.get("live")) and program.stdin:
            program.stdin.close()

    def _pages(self, service: int) -> str:
        """The pages of the module on this PC, against the service on the card."""
        node, front = shutil.which("node"), REPO / "frontend"
        if not node:
            return ""
        port = prompt14.free_port()
        env = os.environ | {"VITE_TRAINER": "1", "TRAINER_PORT": str(service), "TRAINER_PAGE": str(port)}
        self.vite = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(port), "--strictPort", "--logLevel", "silent"],
                                     cwd=front, env=env, stdin=subprocess.PIPE)
        return f"http://127.0.0.1:{port}/#teacher/eitan"

    def _end_pages(self) -> None:
        if self.vite and self.vite.poll() is None:
            self.vite.kill()  # by its own PID: we started it
        self.vite, self.page = None, ""


def allowed(headers, path: str, port: int, token: str) -> bool:
    """Only this page may start the card: the address that was asked for is this PC with this port (no other name: DNS rebinding), a page that sends
    its origin is this one, and the request carries the token that only this page got."""
    import hmac
    from urllib.parse import parse_qs, urlsplit

    here = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if headers.get("Host", "") not in here:
        return False
    origin = headers.get("Origin")
    if origin is not None and origin not in {f"http://{h}" for h in here}:
        return False
    given = parse_qs(urlsplit(path).query).get("t", [""])[0]
    return hmac.compare_digest(given.encode(), token.encode())


def serve(port: int = 8797) -> None:
    import secrets
    from urllib.parse import urlsplit

    talk = Talk()
    token = secrets.token_urlsafe(24)  # new at every start of this page, never written anywhere

    class Answer(BaseHTTPRequestHandler):
        def _send(self, body: bytes, kind: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)

        def _refuse(self) -> None:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return self._refuse()
            if urlsplit(self.path).path == "/state":
                if not allowed(self.headers, self.path, port, token):
                    return self._refuse()
                return self._send(json.dumps(talk.show()).encode(), "application/json")
            self._send(PAGE.replace("__TEXTS__", json.dumps(TEXTS, ensure_ascii=False)).replace("__TOKEN__", token).encode(), "text/html; charset=utf-8")

        def do_POST(self) -> None:
            if not allowed(self.headers, self.path, port, token):
                return self._refuse()
            where = urlsplit(self.path).path
            if where == "/start":
                talk.start()
            elif where == "/stop":
                talk.stop()
            elif where == "/here":
                talk.seen = time.monotonic()
            self._send(json.dumps(talk.show()).encode(), "application/json")

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Answer)
    print(f"Talk with Eitan: http://127.0.0.1:{port}  (Ctrl+C ends it, and with it everything on the card)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        talk.stop()
        server.server_close()
