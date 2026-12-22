"""Owner-approved FlashTalk smoke on ONE RunPod pod: create (rate-checked), upload, run setup_flashtalk_smoke.sh,
copy out/ back, delete and confirm 404. Every run needs explicit owner approval of GPU, rate, minutes and cap.
The API key is read from a git-ignored env file (UAV_RUNPOD_ENV_FILE) and never printed.

  UAV_FT_INPUTS=<dir with nancy_416x720.png + sales_reply_16k.wav> UAV_FT_GPUS=1 UAV_FT_MAX_MIN=50 \
  UAV_FT_MAX_RATE=5.5 python run_flashtalk_pod.py

Used for Run A (2026-12-22). Lessons built in: SSH endpoint comes from `ssh.direct`; a run attaches to a live pod in
its ledger instead of creating a second one; any *_FAIL deletes the pod rather than idling at the hourly rate.
"""
import json, os, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

import json, os, sys, urllib.error, urllib.request
from pathlib import Path
ENV = Path(os.environ.get("UAV_RUNPOD_ENV_FILE", "backend/.env.sales-local"))
def key():
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("RUNPOD_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("no key")
def gql(q):
    r = urllib.request.Request("https://api.runpod.io/graphql", data=json.dumps({"query": q}).encode(),
        headers={"Authorization": f"Bearer {key()}", "Content-Type": "application/json", "User-Agent": "uav-ops"})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())
def rest(method, path, body=None):
    r = urllib.request.Request("https://api.runpod.io/v2" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {key()}", "Content-Type": "application/json", "User-Agent": "uav-ops"})
    try:
        raw = urllib.request.urlopen(r, timeout=60).read()
        return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "detail": e.read()[:400].decode(errors="replace")}

POD_DIR = Path(__file__).resolve().parent
HERE = Path(os.environ.get("UAV_FT_WORK", "ft_run"))
HERE.mkdir(exist_ok=True)
INPUTS = Path(os.environ["UAV_FT_INPUTS"])
OUT = HERE / "out"
LEDGER = HERE / "ledger.json"
MAX_RATE = float(os.environ.get("UAV_FT_MAX_RATE", "5.5"))
MAX_MIN = int(os.environ.get("UAV_FT_MAX_MIN", "50"))
GPUS = int(os.environ.get("UAV_FT_GPUS", "1"))
SMOKE_MIN = max(10, MAX_MIN - 10)
CHOICES = [("NVIDIA H100 80GB HBM3", "SECURE"), ("NVIDIA H200", "SECURE")] + ([("NVIDIA H100 NVL", "SECURE")] if GPUS == 1 else [])  # NVL: no full NVLink mesh for 8
IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204"
KEY = HERE / "id_runa"
T0 = time.time()
GUARD = ("cat > /root/guard.sh <<'EOF'\n#!/bin/sh\nwhile [ $(date +%s) -lt ${UAV_SELF_DELETE_AT:-0} ]; do sleep 10; done\n"
         "for i in $(seq 1 60); do curl -s -o /dev/null -X DELETE -H \"Authorization: Bearer $RUNPOD_API_KEY\" "
         "https://api.runpod.io/v2/pods/$RUNPOD_POD_ID; sleep 20; done\nEOF\n"
         "U=$(tr '\\0' '\\n' < /proc/1/environ | grep ^UAV_SELF_DELETE_AT=); export $U; "
         "(nohup sh /root/guard.sh > /root/guard.log 2>&1 < /dev/null &); echo GUARD_OK")


def log(m):
    print(f"[{time.strftime('%H:%M:%S')} +{int(time.time() - T0)}s] {m}", flush=True)


def ledger(**kv):
    d = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    d.update(kv)
    LEDGER.write_text(json.dumps(d, indent=1))


def ssh_opts(ip, port):
    return ["-i", str(KEY), "-p", str(port), "-o", "StrictHostKeyChecking=no", "-o", f"UserKnownHostsFile={HERE / 'kh'}",
            "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15", "-o", "BatchMode=yes"]


def ssh(ip, port, cmd, timeout=120):
    return subprocess.run(["ssh", *ssh_opts(ip, port), f"root@{ip}", cmd], capture_output=True, text=True, timeout=timeout)


def endpoint(info):
    d = (info.get("ssh") or {}).get("direct") or {}
    if d.get("host") and d.get("port"):
        return d["host"], int(d["port"])
    ip, pm = info.get("publicIp"), info.get("portMappings") or {}
    port = pm.get("22") or pm.get(22)
    return (ip, int(port)) if ip and port else None


def delete_and_confirm(pid):
    for i in range(20):
        r = rest("DELETE", f"/pods/{pid}")
        g = rest("GET", f"/pods/{pid}")
        if isinstance(g, dict) and g.get("http_error") == 404 or g is None:
            log(f"pod {pid} deleted, GET -> 404 confirmed")
            return True
        log(f"delete attempt {i}: {json.dumps(r)[:120]} / still {json.dumps(g)[:120]}")
        time.sleep(10)
    return False


def main():
    OUT.mkdir(exist_ok=True)
    if not KEY.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(KEY), "-C", "uav-runa"], check=True)
    pub = (KEY.with_suffix(".pub")).read_text().strip()
    deadline = time.time() + MAX_MIN * 60
    stop_at = datetime.fromtimestamp(deadline, timezone.utc).isoformat().replace("+00:00", "Z")
    pod = None
    prev = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    if prev.get("pod_id") and not prev.get("ended"):  # attach to the approved pod already running
        pod = {"id": prev["pod_id"], "costPerHr": prev["price_per_hr"]}
        deadline = prev["created"] + MAX_MIN * 60
        log(f"attaching to existing pod {pod['id']}, {int((deadline - time.time()) / 60)} min left")
    for gpu, cloud in ([] if pod else CHOICES):
        spec = {"name": "uav-runa-flashtalk", "cloud": cloud, "image": IMAGE,
                "gpu": {"id": gpu, "count": GPUS, "minCudaVersion": "12.8"}, "disk": 150, "ports": ["22/tcp"],
                "env": {"PUBLIC_KEY": pub, "UAV_SELF_DELETE_AT": str(int(deadline))}, "stopAt": stop_at}
        r = rest("POST", "/pods", spec)
        if isinstance(r, dict) and r.get("id"):
            pod = r
            log(f"created {r['id']} on {gpu} {cloud}")
            break
        log(f"{gpu} {cloud}: not created: {json.dumps(r)[:260]}")
    if not pod:
        log("NO_POD: no stock for any approved GPU; nothing was billed")
        return 3
    pid = pod["id"]
    price = float(pod.get("costPerHr") or pod.get("cost") or 0)
    if not prev.get("pod_id"):
        ledger(pod_id=pid, gpu=pod.get("gpu") or gpu, price_per_hr=price, created=time.time(), stop_at=stop_at)
    log(f"price ${price}/h")
    if price <= 0 or price > MAX_RATE:
        log(f"RATE_REJECTED (${price}/h > ${MAX_RATE}/h or unknown): deleting")
        delete_and_confirm(pid)
        ledger(ended=time.time(), reason="rate rejected")
        return 4
    rc, ep = 9, None
    try:
        while time.time() < T0 + 6 * 60:
            info = rest("GET", f"/pods/{pid}") or {}
            ep = endpoint(info)
            if ep:
                r = ssh(*ep, "echo up", 30) if ep else None
                if r and r.returncode == 0:
                    break
            time.sleep(10)
        else:
            log("SSH_TIMEOUT: pod never became reachable in 12 min")
            return 5
        log(f"ssh ready {ep}")
        g = ssh(*ep, GUARD, 60)
        log(f"guard: {g.stdout.strip()} {g.stderr.strip()[:100]}")
        ssh(*ep, "mkdir -p /root/uav-ft", 30)
        files = [INPUTS / "nancy_416x720.png", INPUTS / "sales_reply_16k.wav", POD_DIR / "flashtalk_engine.py",
                 POD_DIR / "ft_smoke.py", POD_DIR / "setup_flashtalk_smoke.sh"]
        up = subprocess.run(["scp", *[o.replace("-p", "-P") if o == "-p" else o for o in ssh_opts(*ep)],
                             *map(str, files), f"root@{ep[0]}:/root/uav-ft/"], capture_output=True, text=True, timeout=300)
        if up.returncode:
            log(f"UPLOAD_FAIL {up.stderr[:300]}")
            return 6
        ssh(*ep, f"cd /root/uav-ft && (GPUS={GPUS} FT_EXTRA_FRAME_NUMS='{os.environ.get("UAV_FT_EXTRA_FRAME_NUMS", "")}' FT_EXTRA_BEFORE_MIN={os.environ.get("UAV_FT_EXTRA_BEFORE_MIN", "12")} SMOKE_MAX_MIN={max(10, min(SMOKE_MIN, int((deadline - time.time()) / 60) - 8))} nohup bash setup_flashtalk_smoke.sh "
                 "> run.log 2>&1 < /dev/null &) ; echo started", 30)
        log("smoke started")
        last = ""
        while time.time() < deadline - 6 * 60:
            time.sleep(30)
            r = ssh(*ep, "cd /root/uav-ft; tail -n 3 out/setup.log 2>/dev/null; tail -n 1 run.log 2>/dev/null | cut -c1-200", 30)
            s = r.stdout.strip()
            if s != last:
                log("pod: " + s.replace("\n", " | ")[:400])
                last = s
            if "SMOKE_DONE" in s or "SMOKE_FAIL" in s or "_FAIL" in s or "SMOKE_TIMEOUT" in s:
                break
        dl = subprocess.run(["scp", "-r", *[o.replace("-p", "-P") if o == "-p" else o for o in ssh_opts(*ep)],
                             f"root@{ep[0]}:/root/uav-ft/out", f"root@{ep[0]}:/root/uav-ft/run.log",
                             f"root@{ep[0]}:/root/uav-ft/logs", str(OUT)], capture_output=True, text=True, timeout=600)
        log(f"download rc={dl.returncode} {dl.stderr[:200]}")
        rc = 0 if (OUT / "out" / "timing.json").exists() else 7
    finally:
        ok = delete_and_confirm(pid)
        end = time.time()
        info = json.loads(LEDGER.read_text())
        cost = info["price_per_hr"] * (end - info["created"]) / 3600
        ledger(ended=end, delete_confirmed=ok, est_cost_usd=round(cost, 3), minutes=round((end - info["created"]) / 60, 1))
        log(f"END rc={rc} delete_confirmed={ok} minutes={(end - info['created']) / 60:.1f} est_cost=${cost:.2f}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
