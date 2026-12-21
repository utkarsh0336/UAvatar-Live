"""Loopback-only, read-only progress screen. No dataset, names, prompts or credentials."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path

ROOT = Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"/"cpu-finetune"
PAGE = b"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nancy | Local training</title><style>
body{background:#0d1018;color:#edf0f8;font:16px system-ui;margin:0}main{max-width:760px;margin:10vh auto;padding:24px}h1{font-size:34px;margin:.25em 0}.tag{color:#85e8bc;letter-spacing:.12em;font-size:12px;text-transform:uppercase}.card{background:#191e2c;border:1px solid #34405a;border-radius:18px;padding:22px;margin:16px 0}.muted{color:#aab4ca}progress{width:100%;accent-color:#9ac1ff}pre{white-space:pre-wrap;line-height:1.55}.row{display:flex;gap:16px;flex-wrap:wrap}
</style><main><div class="tag">Phase 2 / loopback / CPU only</div><h1>Nancy Sales training</h1><p class="muted">Private on this laptop. No RunPod, raw source text or microphone data.</p><section class="card"><h2 id="title">Preparing</h2><p id="note"></p><progress id="bar" max="1" value="0"></progress><pre id="details"></pre></section><p class="muted">This page reads the training process's local status every two seconds. It does not start jobs.</p></main><script>
const e=id=>document.getElementById(id);
async function refresh(){try{const r=await fetch('/progress.json',{cache:'no-store'});const s=await r.json();e('title').textContent=s.stage;e('note').textContent=s.note;e('bar').max=Math.max(1,s.total||1);e('bar').value=s.step||0;e('details').textContent=(s.total?s.step+' / '+s.total+' steps\\n':'')+(s.loss!=null?'Recent training loss: '+s.loss+'\\n':'')+(s.evaluation||'');}catch{}}
refresh();setInterval(refresh,2000);
</script>"""
FIELDS={"stage","note","total","step","loss","evaluation"}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_GET(self):
        if self.path == "/":
            data,typ=PAGE,"text/html; charset=utf-8"
        elif self.path=="/progress.json":
            try:
                s=json.loads((ROOT/"progress.json").read_text(encoding="utf8"))
                s={k:v for k,v in s.items() if k in FIELDS}
            except (ValueError,OSError):
                s={"stage":"Preparing the CPU environment","note":"Downloading public base weights and installing isolated dependencies."}
            data,typ=json.dumps(s).encode(),"application/json"
        else:
            self.send_error(404); return
        self.send_response(200)
        self.send_header("Content-Type",typ)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",5176),Handler).serve_forever()
