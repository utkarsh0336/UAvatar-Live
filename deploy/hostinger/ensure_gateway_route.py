"""Add the uavatar-live.ubossai.com route to the shared UBoss gateway Caddy (ubossai-gateway-1), only if missing.

Why this gateway: the ucxo-edge proxy on :80/:443 terminates TLS only for *.ucxo.ai and passes every other name
(all *.ubossai.com hosts) through, undecrypted, to ubossai-gateway-1. Gloviaa and Avtar add their routes here the
same way. Append-only: other site blocks are never edited. The current config is backed up first, the new one must
pass `caddy validate`, and then `caddy reload` is graceful (no dropped connections). If anything fails, nothing
changes. Run on the VPS as root:  python3 /srv/uavatar-live/ensure_gateway_route.py
Note: the gateway keeps this file in its container layer, so recreating that container drops the route; run again.
"""
import fcntl
import json
import subprocess
import time
from pathlib import Path

C, HOST, UPSTREAM = "ubossai-gateway-1", "uavatar-live.ubossai.com", "172.16.1.1:8795"
BLOCK = f"""
{HOST} {{
 tls {{
  issuer acme {{
   dir https://acme-v02.api.letsencrypt.org/directory
  }}
 }}
 request_body {{
  max_size 1MB
 }}
 header {{
  Strict-Transport-Security "max-age=31536000"
  -Server
 }}
 reverse_proxy {UPSTREAM} {{
  flush_interval -1
 }}
}}
"""
BASE = Path("/srv/uavatar-live/gateway")


def run(*a: str) -> str:
    return subprocess.check_output(a, text=True)


def hosts(v) -> set:
    s = set()
    if isinstance(v, dict):
        if isinstance(v.get("host"), list):
            s.update(v["host"])
        for x in v.values():
            s |= hosts(x)
    elif isinstance(v, list):
        for x in v:
            s |= hosts(x)
    return s


BASE.mkdir(parents=True, exist_ok=True)
lock = open(BASE / ".lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
cfg = run("docker", "exec", C, "cat", "/etc/caddy/Caddyfile")
present = hosts(json.loads(run("docker", "exec", C, "caddy", "adapt", "--config", "/etc/caddy/Caddyfile",
                               "--adapter", "caddyfile")))
if HOST in present:
    print("UAvatar-Live route present; no change.")
    raise SystemExit(0)
stamp = time.strftime("%Y%m%d-%H%M%S")
backup = BASE / f"Caddyfile.backup-{stamp}"
backup.write_text(cfg)
print(f"backup: {backup} ({len(cfg)} bytes); hosts before: {sorted(present)}")
new = BASE / "Caddyfile.new"
new.write_text(cfg.rstrip("\n") + "\n" + BLOCK)
run("docker", "cp", str(new), C + ":/tmp/uavatar-Caddyfile")
run("docker", "exec", C, "caddy", "validate", "--config", "/tmp/uavatar-Caddyfile", "--adapter", "caddyfile")
if run("docker", "exec", C, "cat", "/etc/caddy/Caddyfile") != cfg:
    raise SystemExit("gateway config changed meanwhile; nothing changed, retry")
run("docker", "cp", str(new), C + ":/etc/caddy/Caddyfile")
run("docker", "exec", C, "caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
after = hosts(json.loads(run("docker", "exec", C, "caddy", "adapt", "--config", "/etc/caddy/Caddyfile",
                             "--adapter", "caddyfile")))
assert present | {HOST} == after, (present, after)
print(f"Added UAvatar-Live gateway route; hosts after: {sorted(after)}")
print(f"Undo: docker cp {backup} {C}:/etc/caddy/Caddyfile && docker exec {C} caddy reload --config /etc/caddy/Caddyfile")
