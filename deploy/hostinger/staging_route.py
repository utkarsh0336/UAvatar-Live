"""Add or remove ONLY the uavatar-live-staging.ubossai.com route in the shared UBoss gateway Caddy (ubossai-gateway-1).

Same safety pattern as ensure_gateway_route.py (production): back up the live config, change only this one host
block, `caddy validate` the result, refuse if the config changed meanwhile, graceful `caddy reload`, then assert
that the set of hosts is exactly the old set plus (or minus) this host. Run on the VPS as root:
    python3 staging_route.py add      |   python3 staging_route.py remove
"""
import fcntl
import json
import subprocess
import sys
import time
from pathlib import Path

C, HOST, UPSTREAM = "ubossai-gateway-1", "uavatar-live-staging.ubossai.com", "172.16.1.1:8797"
MARK_BEGIN, MARK_END = "# >>> uavatar-live-staging (temporary evaluation)", "# <<< uavatar-live-staging"
BLOCK = f"""
{MARK_BEGIN}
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
  X-Robots-Tag "noindex, nofollow"
  -Server
 }}
 reverse_proxy {UPSTREAM} {{
  flush_interval -1
 }}
}}
{MARK_END}
"""
BASE = Path("/srv/uavatar-live-staging/gateway")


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


def live_hosts() -> set:
    return hosts(json.loads(run("docker", "exec", C, "caddy", "adapt", "--config", "/etc/caddy/Caddyfile",
                                "--adapter", "caddyfile")))


mode = sys.argv[1] if len(sys.argv) > 1 else ""
if mode not in ("add", "remove"):
    raise SystemExit("usage: staging_route.py add|remove")
BASE.mkdir(parents=True, exist_ok=True)
lock = open(BASE / ".lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
cfg = run("docker", "exec", C, "cat", "/etc/caddy/Caddyfile")
present = live_hosts()
if mode == "add":
    if HOST in present:
        print("staging route present; no change.")
        raise SystemExit(0)
    new_cfg, want = cfg.rstrip("\n") + "\n" + BLOCK, present | {HOST}
else:
    if HOST not in present:
        print("staging route absent; no change.")
        raise SystemExit(0)
    i, j = cfg.find(MARK_BEGIN), cfg.find(MARK_END)
    if i < 0 or j < i:
        raise SystemExit("staging block markers not found; not touching the config")
    new_cfg, want = cfg[:i].rstrip("\n") + "\n" + cfg[j + len(MARK_END):].lstrip("\n"), present - {HOST}
stamp = time.strftime("%Y%m%d-%H%M%S")
backup = BASE / f"Caddyfile.backup-{mode}-{stamp}"
backup.write_text(cfg)
new = BASE / "Caddyfile.new"
new.write_text(new_cfg)
run("docker", "cp", str(new), C + ":/tmp/uavatar-staging-Caddyfile")
run("docker", "exec", C, "caddy", "validate", "--config", "/tmp/uavatar-staging-Caddyfile", "--adapter", "caddyfile")
if run("docker", "exec", C, "cat", "/etc/caddy/Caddyfile") != cfg:
    raise SystemExit("gateway config changed meanwhile; nothing changed, retry")
run("docker", "cp", str(new), C + ":/etc/caddy/Caddyfile")
run("docker", "exec", C, "caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
after = live_hosts()
assert after == want, (sorted(present), sorted(after))
print(f"{mode} done; backup {backup}; hosts now {len(after)} (was {len(present)})")
