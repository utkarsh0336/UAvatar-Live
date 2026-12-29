# Private deployment on the Hostinger KVM 4 VPS

Status: **live (private pilot) at https://uavatar-live.ubossai.com since 2026-12-11.**
- Voice call only. Video replies is shown but switched off.
- Pilot limit: 2 calls at once.
- HTTPS comes from the UBoss gateway (`ubossai-gateway-1`). The route was added by `ensure_gateway_route.py` (see "HTTPS route" below). `ucxo-edge` was not changed.

## What gets deployed

| | |
|---|---|
| App | One container, `uavatar-live-web-1` (compose project `uavatar-live`) |
| Default mode | English **Voice call**. Whisper base.en and Kokoro run on the VPS CPU; Groq is called from the server only. |
| Video replies | Shown but switched off (`VIDEO_RENDERER=none`). The app never creates or starts a GPU. |
| Access control | An access code is needed. The server keeps only SHA-256 hashes of the codes. A correct code sets a signed `HttpOnly; Secure; SameSite=Strict` cookie for 12 h. The call WebSocket and clip route refuse visitors without the cookie. After 5 wrong codes, a client must wait 10 min. |
| Limits | One call at a time (the next caller gets "a call is already active"). A call closes after `MAX_CALL_S` (600 s). The container is capped at 3 GB RAM. |
| HTTPS | Comes from the existing edge proxy on :443, which needs a separate, approved route (step 6). |
| Private files on the VPS | `/srv/uavatar-live/private/uavatar.env` (secrets, chmod 600) and `/srv/uavatar-live/private/media/nancy-portrait.png`. Neither is in the image or in Git. |

## Checked on Linux (2026-12-11, WSL Ubuntu 22.04 + Docker 29.10.1, no Windows backend)

- **Image build:** the image builds from `deploy/hostinger/Dockerfile`. The model checksums match the tested Windows files. Image size is 1.87 GB.
- **Tests in the container:**
  - `tests.test_hosted`: 30/30 checks passed.
  - `tests.fixture_call` on 4 pinned cores: PASS.
    - Speech-end to first audible reply: 2.0–2.2 s.
    - Barge-in stop: 191 ms.
    - No playback gaps.
- **Hosted container + Windows Chrome (`scripts/verify-hosted.mjs`): 12/12 passed.**
  - The flow works with a real Groq call.
  - Speech-end to first audio: 3.16 s on 4 cores.
  - RAM at idle: 615 MiB.
- **Compose stack:** it ran healthy with a read-only root, `cap_drop: ALL` and a 127.0.0.1-only port.
- **Found and fixed:**
  - With a read-only root, `/tmp` must allow exec. Otherwise Kokoro's espeak library fails to load.
  - Thread counts must match the cores. On a 4-CPU limit with 32 threads, the first audio took 6–7 s.
  - An empty value in the env file overrides the image's model paths. The env file must hold only the keys listed in the example.

These are local Linux numbers. The VPS shares its 4 vCPUs with about 20 other containers, so measure there before inviting anyone (step 7).

## VPS facts (Hostinger API, read-only, 2026-12-11)

| | |
|---|---|
| VPS | `srv2005629.hstgr.cloud`, id 2005629, KVM 4, Ubuntu 26.04 LTS, running |
| Size | 4 vCPU, 16 GB RAM, 200 GB disk |
| Use | About 75 GB disk used. About 6 GB RAM used. CPU averages 6–9 %. |
| Ports 80/443 | Already used by `ucxo-edge` (Caddy) |
| Other compose projects | `avtar`, `gloviaa`, `spm-tcs-tunnel`, `ubossai`, `ucxo-edge`, `ucxo-media`, `ucxo-production`, `ucxo-staging` |
| How Avtar is reached | Avtar publishes on `172.16.1.1:8790`, behind the edge |
| Published ports in use | 80, 443, 3308*, 3311*, 3478/udp, 7881, 8443, 8444, 8790, 50000-50100/udp (*127.0.0.1 only) |
| Port this app uses | `8795`. It is free among Docker-published ports; host processes have not been checked yet. |
| Root SSH keys | avtar-vps-deploy, ucxo-admin, gloviaa-hostinger-deploy. **There is no UAvatar-Live key yet.** |

## Exact commands

Steps 1, 2 and 5 run on your PC. Steps 3, 4, 6 and 7 run on the VPS. `SSH` below stands for a working SSH login to `root@187.126.114.141` (see "What is still needed").

**1. Make the code bundle (PC, Git Bash, from the repo root).** It contains code only: no `.env`, media, weights or outputs.
```bash
cd ~/Desktop/UAvatar-Live
tar --exclude=node_modules --exclude=__pycache__ --exclude='*.pyc' --exclude='.env' --exclude='frontend/dist' \
    --exclude='frontend/public/local-media' --exclude='frontend/verify-out' --exclude='frontend/test-results' \
    --exclude='*.log' --exclude='*.wav' --exclude='*.mp4' --exclude='*.png' \
    -czf ~/Documents/UAvatar-private/deploy/uavatar-live-src.tgz AGENTS.md .dockerignore backend frontend deploy \
    trainer/requirements-modal.txt benchmark/flashhead/pod benchmark/musetalk/pod
sha256sum ~/Documents/UAvatar-private/deploy/uavatar-live-src.tgz
```

**2. Copy the bundle and the portrait (PC).**
```bash
ssh root@187.126.114.141 'mkdir -p /srv/uavatar-live/app /srv/uavatar-live/private/media && chmod 700 /srv/uavatar-live/private'
scp ~/Documents/UAvatar-private/deploy/uavatar-live-src.tgz root@187.126.114.141:/srv/uavatar-live/
scp ~/Desktop/UAvatar-Live/frontend/public/local-media/nancy-portrait.png root@187.126.114.141:/srv/uavatar-live/private/media/
```

**3. Unpack and build (VPS).**
```bash
sha256sum /srv/uavatar-live/uavatar-live-src.tgz        # must match step 1
tar -xzf /srv/uavatar-live/uavatar-live-src.tgz -C /srv/uavatar-live/app --no-same-owner
cd /srv/uavatar-live/app && docker build -f deploy/hostinger/Dockerfile -t uavatar-live:local .
```

**4. Secrets (VPS).** Type them in yourself; never paste them into chat.
```bash
install -m 600 deploy/hostinger/uavatar.env.example /srv/uavatar-live/private/uavatar.env
openssl rand -hex 32                                     # -> SESSION_SECRET
read -rs CODE && printf '%s\n' "$CODE" | docker run --rm -i uavatar-live:local python -m uav_backend.access hash; unset CODE   # -> ACCESS_CODE_HASHES
nano /srv/uavatar-live/private/uavatar.env               # GROQ_API_KEY, ACCESS_CODE_HASHES, SESSION_SECRET, PUBLIC_ORIGINS
```

**5. Start privately (VPS).** The app is then reachable only from the VPS itself.
```bash
cd /srv/uavatar-live/app/deploy/hostinger && docker compose -p uavatar-live up -d
docker inspect -f '{{.State.Health.Status}}' uavatar-live-web-1      # healthy
curl -s 127.0.0.1:8795/api/access                                    # {"required": true, "ok": false, "video_replies": false}
```
To test from your PC before any DNS or proxy change, open a tunnel: `ssh -L 8795:127.0.0.1:8795 root@187.126.114.141`. Then open http://localhost:8795/ and use the access code.

**6. HTTPS route (done 2026-12-11).** ucxo-edge passes every `*.ubossai.com` name, undecrypted, to `ubossai-gateway-1`. That gateway holds the TLS certificate and the route.
- Add or check the route: `python3 /srv/uavatar-live/ensure_gateway_route.py`. It backs up the config, appends only this host, validates, reloads gracefully and checks the host list.
- The route sits in the gateway container's own config. `uavatar-live-gateway-check.timer` re-adds it within 2 min if UBoss recreates that container. This follows the Gloviaa pattern.
- Undo: the script prints the `docker cp <backup> … && caddy reload` command. Backups are in `/srv/uavatar-live/gateway/`.

*Earlier plan, superseded:*
- Add a DNS A record `<subdomain>` → `187.126.114.141`.
- Add the `edge-route.caddy` route to the ucxo-edge proxy and reload it.
- If the edge reaches apps through the Docker gateway the way Avtar does, set `UAV_BIND_IP=172.16.1.1` and run `docker compose -p uavatar-live up -d` again.

**7. Measure on the VPS before sharing.** Run one call through the tunnel or the subdomain and read the timings panel. The voice call should stay near 2–3 s speech-end to first audio.

**Stop or remove:**
- Stop: `docker compose -p uavatar-live down`.
- Remove completely: also run `rm -rf /srv/uavatar-live` and `docker image rm uavatar-live:local`.

## Revoke the deploy key

To revoke the key, use either of these:
- **hPanel:** VPS → SSH keys → delete `uavatar-live-deploy-20261211`.
- **Hostinger API:** `vps_ssh-keys_remove-virtual-machine` with `virtualMachineId` 2005629 and only that public key.

The private half is in `Documents/UAvatar-private/vps/` on the PC.

## Video replies later

The image already contains the InfiniteTalk client and `openssh-client`. A hosted video test needs four things:
- separate GPU approval;
- a running pod;
- the pod's SSH key mounted read-only;
- `VIDEO_RENDERER=infinitetalk` with `IT_SSH_HOST`/`IT_SSH_PORT` in the env file.

The app only connects to a pod that is already running. It never starts one.

## What is still needed (from you)

1. **Subdomain.** The exact name, for example `nancy.<your-domain>`, and which domain or DNS account it lives in.
2. **SSH access for this project.** Choose one:
   - **(a)** Approve that I create a dedicated key `uavatar-live-deploy` and add its public half to the VPS through the Hostinger API. Then I can do a read-only SSH check (edge config, free ports, Docker version) and run the steps above.
   - **(b)** You run the commands yourself in Hostinger's browser terminal.

   I will not use the Avtar, UCXO or Gloviaa keys.
3. **Edge proxy approval.** Adding a route to `ucxo-edge` changes a proxy that serves other production sites. It needs your OK and the owner's.
4. **Secrets, typed on the server by you:**
   - the Groq key;
   - one or more access codes, 12 or more characters each. Give a different code to each group, so you can revoke one later.
5. **Consent and disclosure.** Before people outside the team use it, confirm that Nancy's likeness and the stock voice may be used publicly. The app already labels Nancy as an AI presenter.
6. **Groq data.** Visitors' spoken questions are sent to Groq as text. Make sure that is acceptable for the people you invite.

## Staging: automatic live-video GPU (2026-12-14)
Staging only (`uavatar-live-staging`, :8797, https://<staging-host>/). Production is unchanged.
- Service: `compose.staging.yml` (web, `restart: unless-stopped`). Private dirs on the VPS: `private/staging.env`
  (key + limits, chmod 600), `private/live-gpu/` (ledger, state, per-pod keys, alerts, kill switch),
  `private/access/invites.json` (hashes only), `bundle/mt_bundle.tgz` (code + avatars, no weights, no secrets).
- Limits (all required, else every start is refused): `LIVE_GPU_PRICE_PER_HR`, `LIVE_GPU_DAY_CAP_USD`,
  `LIVE_GPU_MONTH_CAP_USD`, `LIVE_GPU_MAX_STARTS_PER_DAY`; also `LIVE_GPU_MAX_POD_MINUTES`, `LIVE_GPU_GPU_TYPE`,
  `LIVE_GPU_CLOUD`, `LIVE_GPU_DATA_CENTER`, and `RUNPOD_API_KEY`.
  FlashTalk-14B (8 GPUs): `LIVE_GPU_RENDERER=flashtalk`, `LIVE_GPU_GPU_COUNT=8` and the FlashTalk bundle; see
  `docs/FLASHTALK_LIVE_PLAN.md`.
- Invitations: `docker exec uavatar-live-staging-web-1 python -m uav_backend.access invite add <label> [days]`
  (prints the code once), `... invite revoke <label>`, `... invite list`.
- Stop new video starts (kill switch): `touch /srv/uavatar-live-staging/private/live-gpu/disabled` (remove to re-enable).
- End an idle pod now: `python3 /srv/uavatar-live-staging/app/deploy/hostinger/live_gpu_watchdog.py
  /srv/uavatar-live-staging/private/staging.env /srv/uavatar-live-staging/private/live-gpu --all-idle`.
- Remove all paid capability: delete `RUNPOD_API_KEY` from `staging.env` and `docker compose ... up -d` (video then
  shows "switched off"; voice keeps working).
- Watchdog timer: `systemctl status uavatar-staging-gpu-watchdog.timer`; log `private/live-gpu/watchdog.log`.
- Rollback: restore `backup-20261214-030811/` (compose + env) and rebuild from the previous source; the route is unchanged.

## Approved cards (`KNOWLEDGE`, off by default)

- `KNOWLEDGE=spm` and `KNOWLEDGE_DIR=/data/knowledge` in the private env file; mount the private folder read only, with `spm/cards.json` in it. The cards are never in the image or in git.
- The server does not start when the pack is missing. Only cards with the status "approved" are loaded; its log says how many.
- Sofia's face: the Dockerfile downloads it by itself (48 MB, checksum-pinned) and the build stops with a clear sentence when that fails. A build without Docker: `node scripts/sofia/iris.mjs` in `frontend` first.
- Leave `SOFIA_LIVE` off: her live voice is not in the image yet (`docs/SOFIA.md`). When a file in `frontend/public/assets/sofia/v2` changes after a release, rename the folder.
- `BRAIN_TOPICS=0` switches off that the language model names the topic of an open question (on by default with `KNOWLEDGE`).

## The 2-minute call for every visitor (`PUBLIC_CALLS`, off by default)

- Private env file: `PUBLIC_CALLS=1`, `ACCESS_OPEN=1`, `KNOWLEDGE`, `KNOWLEDGE_DIR`, `TRUST_PROXY=1` (behind the edge proxy), `PUBLIC_CALL_S`, `MAX_CALLS`, `VISITORS_FILE` (private, in a mounted folder).
- **`COSTS_FILE`:** the private cost log, one line a day. Without it: `costs.jsonl` beside `VISITORS_FILE`, or in `LIVE_GPU_KEY_DIR`. Keep it in a mounted folder that is not served.
- Read it: `python -m uav_backend.costs` in the container, with the same settings. Fill in Modal's bill: `python -m uav_backend.costs bill YYYY-MM-DD DOLLARS`.

## Live video with a GPU at Modal (`LIVE_GPU=modal`): code only, never run at Modal, not deployed

The Dockerfile puts what it needs into the image (the build itself was not tried, see `docs/STATUS.md`); it lies unused until `LIVE_GPU=modal` is set. `compose.staging.yml` still says `runpod`.

- **Python for Modal:** a separate environment with `trainer/requirements-modal.txt` (`modal` 1.7.1, Apache 2.0). `LIVE_GPU_MODAL_PYTHON` is the path to it, `LIVE_GPU_APP_FILE` the path to `live_app.py`; the image sets both. The server itself never loads the package.
- **Keys, only in the private env file:** `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`, and the proxy token of the tunnel `UAV_MODAL_PROXY_KEY`, `UAV_MODAL_PROXY_SECRET`. A file `.modal.toml` is not read.
- **Limits, all needed, else every start is refused:** `LIVE_GPU_DAY_CAP_USD`, `LIVE_GPU_MONTH_CAP_USD`, `LIVE_GPU_MAX_STARTS_PER_DAY`, `LIVE_GPU_MAX_CALLS_PER_DAY`, `LIVE_GPU_MAX_POD_MINUTES`, `LIVE_GPU_APPROVED_UNTIL`; and the price in dollars a second: `LIVE_GPU_CARD_PER_S`, `LIVE_GPU_CPU_CORE_PER_S`, `LIVE_GPU_MEMORY_GIB_PER_S`.
- **The container:** `LIVE_GPU_PORTRAIT` (needed: the folder in the Volume of the picture that the container starts with), `LIVE_GPU_FACE`, `LIVE_GPU_MODAL_GPU`, `LIVE_GPU_CPU_CORES`, `LIVE_GPU_MEMORY_GIB`, `LIVE_GPU_IDLE_SECONDS`, `LIVE_GPU_BOOT_TIMEOUT_S`, `LIVE_GPU_WARM_HOURS` (hours in IST in which an idle container stays), `LIVE_GPU_KEY_DIR` (ledger, state, kill switch).
- **Whose face:** with `KNOWLEDGE` on, a call takes the folder with the id of its avatar's profile (`nancy`; `eitan` is Jarvis). Each needs its own folder in the Volume, else that avatar's video is refused; it never gets another face. With `KNOWLEDGE` off it is the folder of `LIVE_GPU_PORTRAIT`.
- **Ear and voice:** `LIVE_GPU_EAR` is `large-v3-turbo` (the default at Modal), `base.en` or `cpu`; `LIVE_GPU_VOICE=cpu` keeps the voice on the server. `cpu` works for every `LIVE_GPU`. The versions on the processor always stay the spare.
- **`LIVE_GPU_MODAL_APP`:** another name for each server. Whatever has this name at Modal belongs to this server and may be ended by it.
- **Kill switch:** the file `disabled` in `LIVE_GPU_KEY_DIR`, as with RunPod. It stops new calls, not a call that runs.
- **Proof from Modal's own lists:** `python -m uav_backend.modal_gpu proof`; end everything of this server: `python -m uav_backend.modal_gpu stop`.
- **Watchdog**, from a timer on the host, also after `docker compose down`: `python3 deploy/hostinger/live_modal_watchdog.py ENV_FILE LIVE_GPU_DIR [--all-idle] [--dry-run]`. The timer: `systemd/uavatar-staging-modal-watchdog.timer` and `.service` (every 2 minutes, as for RunPod; not installed anywhere, not tried on Linux yet). The service is not root: it runs as uid 10001, the user of the app in the container, sees `private/live-gpu` read-only and logs to `/var/log/uavatar-staging-modal-watchdog/`; it needs systemd 247 or newer and an app folder that this user may read. The host needs its own Python for Modal: `python3 -m venv /srv/uavatar-live-staging/modal-env`, then its `pip install -r trainer/requirements-modal.txt`.
- **Models (costs money, only with the owner's yes):** `live_app.py fill --yes`, then `live_app.py portrait <folder> <name> --yes`, with the Python for Modal and the token in the environment.
