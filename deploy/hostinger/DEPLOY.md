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
tar --exclude=node_modules --exclude=.venv --exclude=__pycache__ --exclude='*.pyc' --exclude='.env' --exclude='frontend/dist' \
    --exclude='frontend/public/local-media' --exclude='frontend/verify-out' --exclude='frontend/test-results' \
    --exclude='*.log' --exclude='*.wav' --exclude='*.mp4' --exclude='*.png' \
    -czf ~/Documents/UAvatar-private/deploy/uavatar-live-src.tgz AGENTS.md .dockerignore backend frontend deploy \
    trainer/requirements-modal.txt trainer/requirements-face-fast.txt benchmark/flashhead/pod benchmark/musetalk/pod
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
- **Sofia with the cards** needs three things: `SOFIA_LIVE=1` in the `.env` beside `compose.yml`, her recordings in `/srv/uavatar-live/private/sofia-spoken` (folder 755, files 644), and `KNOWLEDGE`. Her voice is not in the image, so she says only what is recorded: whole answers, in the wording that lies there; for the rest "Sorry, I can't answer that right now". It takes no GPU, no language model and nothing from a video call.
  - What was missing stands in the log of the container as `sofia: not recorded <name of the file>`, never a word. The laptop finds the sentence by that name.
  - New recordings: copy them into the folder. They are found without a new start.
  - Off again: `SOFIA_LIVE=0` in that `.env`, then `docker compose -p uavatar-live up -d --no-build`. She has her prepared lines about the page then, as before.
- A file in `frontend/public/assets/sofia/v3` or `v4` that was released never changes: a changed one goes into a new folder, see `frontend/scripts/sofia/README.md`.
- `BRAIN_TOPICS=0` switches off that the language model names the topic of an open question (on by default with `KNOWLEDGE`).

## The 2-minute call for every visitor (`PUBLIC_CALLS`, off by default)

- Private env file: `PUBLIC_CALLS=1`, `ACCESS_OPEN=1`, `KNOWLEDGE`, `PUBLIC_CALL_S`, `MAX_CALLS`. `compose.yml` sets the places (`KNOWLEDGE_DIR`, `VISITORS_FILE`, `COSTS_FILE`, `LIVE_GPU_KEY_DIR`), mounts their folders, and sets `TRUST_PROXY=1`.
- Staging: `compose.staging-calls.yml` on top of `compose.staging.yml`, with the same folders under `/srv/uavatar-live-staging/private/`.
- For the 20 test calls on staging: `PUBLIC_CALLS_A_DAY=20` (calls of one browser and one address; without it 3, as the page says). Not on the live site.
- **`COSTS_FILE`:** the private cost log, one line a day. Without it: `costs.jsonl` beside `VISITORS_FILE`, or in `LIVE_GPU_KEY_DIR`. Keep it in a mounted folder that is not served.
- Read it: `python -m uav_backend.costs` in the container, with the same settings. Fill in Modal's bill: `python -m uav_backend.costs bill YYYY-MM-DD DOLLARS`.
- Every morning a private report of the day before (counts and dollars, no words): `docker compose -p uavatar-live exec -T web python -m uav_backend.costs morning` from a timer of the host, once a day after midnight IST. It lies in the folder `reports` beside the log. No timer is installed.

## The way there and back, for the calls of visitors

Blocks 1 to 3 were run on the live server on 30 December 2026 (name of the swap `20261230-0422`); the rest was not. Checked on the laptop only: `docker compose config` of all four combinations of files, and the watchdog units under systemd 259 (Ubuntu 26.04, as the VPS) with a stand-in for Modal. 
**Every block here changes something on the server: only with the owner's yes.** Run all of them in one shell as root; `S` is the name of this swap, note it.

**1. Once: the user, the folders, the watchdog.** Only with the owner's yes.
```bash
# The app is uid 10001. Without this user on the host systemd refuses the watchdog ("status=217/USER"), on staging too.
getent passwd 10001 || { groupadd --gid 10001 uavatar-app && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin uavatar-app; }
install -d -m 755 /srv/uavatar-live/private/knowledge /srv/uavatar-live/private/knowledge/spm      # then copy cards.json into spm/, mode 644
install -d -o 10001 -g 10001 -m 700 /srv/uavatar-live/private/calls /srv/uavatar-live/private/live-gpu
```
The picture of Jarvis goes to `private/media/jarvis.jpg`, mode 644, beside Nancy's; his moving face to `private/media/jarvis-face.bin`. **`nancy-face.bin` goes there only with the owner's word for the live site** (the owner's word of 2 January 2027: her picture is made by AI, and the file says so itself); without it the page shows her photo until the live picture comes.

Since 31 December 2026 also the folder of the kept voice, before the trial (compose.yml names it; the sentences of the cards from another computer with the same `cards.json` may be copied in, then the server makes none of them):
```bash
install -d -o 10001 -g 10001 -m 755 /srv/uavatar-live/private/voices-kept
```
In `uavatar.env`: `VOICE_EITAN=kokoro-best`, `VOICE_NANCY=kokoro-best` ([REAL_CALL.md](../../docs/REAL_CALL.md)) and `LIVE_GPU_ROUTE=ap-south`, for this server stands in Mumbai (6 ms to the door there, 250 ms to Virginia). **After every swap copy the watchdog's files too** (block 4, second line) and start it once: it must say `success`. On 31 December 2026 one file was missing there and it did not run for a minute.

New knowledge (`cards.json`, `talks.json` of each pack and `learned.npz`, which belong together) goes into a folder of its own, `private/knowledge.new-$S`; the trial reads that one, and in the swap it takes the place of `private/knowledge`, while the old one stays as `knowledge.prev-$S`. The container has to be made anew then (`up -d --no-build --force-recreate`). Done on 31 December 2026.

Before the swap, look whether the package for the card lies ready at Modal (no GPU; about 10 s). Longer than a minute means that Modal builds it anew, and the first caller would wait for that:
```bash
docker run --rm --env-file /srv/uavatar-live/private/uavatar.env -e LIVE_GPU_KEY_DIR=/tmp/k -e LIVE_GPU_MODAL_APP=uavatar-live-check --tmpfs /tmp:rw,exec,mode=1777 uavatar-live:candidate python -m uav_backend.modal_gpu build --yes
```

**2. Build beside the live site.** Only with the owner's yes. The bundle of step 1 above lies in `/srv/uavatar-live/`.
```bash
S=$(date +%Y%m%d-%H%M); echo "S=$S"; cd /srv/uavatar-live
mkdir app.new-$S && tar -xzf uavatar-live-src.tgz -C app.new-$S --no-same-owner
[ -f app/deploy/hostinger/.env ] && cp -p app/deploy/hostinger/.env app.new-$S/deploy/hostinger/     # UAV_BIND_IP
cd app.new-$S && docker build -f deploy/hostinger/Dockerfile -t uavatar-live:candidate .
cd deploy/hostinger && docker compose -p uavatar-live-trial -f compose.yml -f compose.trial.yml up -d --no-build
sleep 60; curl -s 127.0.0.1:8799/api/health                    # {"ok": true, "active_calls": 0}
docker compose -p uavatar-live-trial -f compose.yml -f compose.trial.yml down
```

**3. The new image, every switch as it was.** Only with the owner's yes. The site is away for some seconds.
```bash
cd /srv/uavatar-live
cp -p private/uavatar.env private/uavatar.env.before-$S         # "all switches off" is this file
docker tag uavatar-live:local uavatar-live:backup-$S
docker create --name uavatar-live-backup-$S uavatar-live:backup-$S   # never started; without it the clean-up at night would take the image away
docker tag uavatar-live:candidate uavatar-live:local
mv app app.prev-$S && mv app.new-$S app
cd app/deploy/hostinger && docker compose -p uavatar-live up -d
```
Check, after this and after every block below:
```bash
cd /srv/uavatar-live/app/deploy/hostinger; A=$(docker compose -p uavatar-live port web 8787)
docker inspect -f '{{.State.Health.Status}} {{.Image}}' uavatar-live-web-1; docker image inspect -f '{{.Id}}' uavatar-live:local     # healthy, and twice the same id
curl -s $A/api/health; echo; curl -s $A/api/access; echo        # "public_calls" is there only when the calls of visitors are on; "live_video" says whether video is
docker compose -p uavatar-live logs --since 5m web | grep -E "knowledge:|public calls:|access:|costs:|live gpu"
```
Then one call by hand, as the visitors of today make it.

**4. The watchdog, before `LIVE_GPU=modal`.** Only with the owner's yes. It lies beside the app folder, so that it stays when the site goes back.
```bash
python3 -m venv /srv/uavatar-live/modal-env && /srv/uavatar-live/modal-env/bin/pip install -r /srv/uavatar-live/app/trainer/requirements-modal.txt
cd /srv/uavatar-live/app && mkdir -p ../watchdog && cp --parents deploy/hostinger/live_modal_watchdog.py backend/uav_backend/{__init__,private_file,gpu_manager,modal_gpu}.py ../watchdog/ && chmod -R a+rX ../watchdog ../modal-env
for u in service timer; do tr -d '\r' < deploy/hostinger/systemd/uavatar-live-modal-watchdog.$u > /etc/systemd/system/uavatar-live-modal-watchdog.$u; done
systemctl daemon-reload && systemctl start uavatar-live-modal-watchdog.service; systemctl show -p Result,ExecMainStatus uavatar-live-modal-watchdog.service   # success, 0
systemctl enable --now uavatar-live-modal-watchdog.timer
```
- This server has no `ensurepip`, so `python3 -m venv` stops. Without a package of the system: `python3 -m venv --without-pip modal-env`, then `pip install --target modal-env/lib/python3.14/site-packages --python-version 3.14 --platform manylinux2014_x86_64 --only-binary=:all: --no-deps -r requirements-modal.txt` with the pip of the app's image. Done on 30 December 2026.
- `LIVE_GPU_MODAL_APP`, the token and `LIVE_GPU_MAX_POD_MINUTES` must stand in `uavatar.env`: the watchdog reads only this file, not `compose.yml`. Without a token it ends with status 2.
- The name must differ from the one of staging. With the same name each server ends the container of the other in the middle of a call.
- `/srv/uavatar-live` and `/srv` must let this user through (`chmod a+x`, not more); `private` stays 700, systemd hands over what is needed.

**5. The switches on:** in `private/uavatar.env`, in the order of [GO_LIVE.md](../../docs/GO_LIVE.md); then `docker compose -p uavatar-live up -d` and the check. Only with the owner's yes.

### Back

**All switches off, the new image stays.** Only with the owner's yes. A restart, no build.
```bash
touch /srv/uavatar-live/private/live-gpu/disabled               # no new video from this moment on
cd /srv/uavatar-live/app/deploy/hostinger
docker compose -p uavatar-live exec web python -m uav_backend.modal_gpu stop     # ends the GPU of this server, then shows what runs in the whole account
cp -p /srv/uavatar-live/private/uavatar.env /srv/uavatar-live/private/uavatar.env.on-$S
cp -p /srv/uavatar-live/private/uavatar.env.before-$S /srv/uavatar-live/private/uavatar.env
docker compose -p uavatar-live up -d
```
Check as above: no `public_calls` in `/api/access`. On again: `uavatar.env.on-$S` back to `uavatar.env`, delete `disabled`, `up -d`, check.

**The old image.** Only with the owner's yes. **First all switches off, always:** the old image knows `ACCESS_OPEN` but not `PUBLIC_CALLS`, so it would open calls to everybody without the 2 minutes and without the limit of a day; and it cannot end a GPU at Modal.
```bash
cd /srv/uavatar-live && docker tag uavatar-live:local uavatar-live:candidate
docker create --name uavatar-live-new-$S uavatar-live:candidate      # keeps the new image for the way there
docker tag uavatar-live:backup-$S uavatar-live:local
mv app app.new-$S && mv app.prev-$S app
cd app/deploy/hostinger && docker compose -p uavatar-live up -d --no-build
```
Check as above; the id is the one of `uavatar-live:backup-$S`. The timer of the watchdog goes on running and finds nothing.

**The new image again.** Only with the owner's yes: `docker rm uavatar-live-new-$S`, then block 3 from `docker tag uavatar-live:candidate` on, and the check.

**Clean up** after some good days, only with the owner's yes: `docker rm uavatar-live-backup-$S && docker image rm uavatar-live:backup-$S`, and the folder `app.prev-$S`.

## Live video with a GPU at Modal (`LIVE_GPU=modal`): it ran from the owner's laptop, never from a server

Run on 29 and 30 December 2026 from the laptop: seven starts, calls with both avatars, each ended by itself. The Dockerfile puts what it needs into the image (the build itself was not tried, see `docs/STATUS.md`); it lies unused until `LIVE_GPU=modal` is set. `compose.staging.yml` still says `runpod`; with `compose.staging-calls.yml` on top the env file decides.

- **Python for Modal:** a separate environment with `trainer/requirements-modal.txt` (`modal` 1.7.1, Apache 2.0). `LIVE_GPU_MODAL_PYTHON` is the path to it, `LIVE_GPU_APP_FILE` the path to `live_app.py`; the image sets both. The server itself never loads the package.
- **Keys, only in the private env file:** `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`, and the proxy token of the tunnel `UAV_MODAL_PROXY_KEY`, `UAV_MODAL_PROXY_SECRET`. A file `.modal.toml` is not read.
- **Limits, all needed, else every start is refused:** `LIVE_GPU_DAY_CAP_USD`, `LIVE_GPU_MONTH_CAP_USD`, `LIVE_GPU_MAX_STARTS_PER_DAY`, `LIVE_GPU_MAX_CALLS_PER_DAY`, `LIVE_GPU_MAX_POD_MINUTES`, `LIVE_GPU_APPROVED_UNTIL`; and the price in dollars a second: `LIVE_GPU_CARD_PER_S`, `LIVE_GPU_CPU_CORE_PER_S`, `LIVE_GPU_MEMORY_GIB_PER_S`.
- `LIVE_GPU_APPROVED_UNTIL` is a real day as `YYYY-MM-DD`, and that day still counts. Written in another way the video is off, and the log says so. Empty: every start is refused.
- **The container:** `LIVE_GPU_PORTRAIT` (needed: the folder in the Volume of the picture that the container starts with), `LIVE_GPU_FACE`, `LIVE_GPU_MODAL_GPU`, `LIVE_GPU_CPU_CORES`, `LIVE_GPU_MEMORY_GIB`, `LIVE_GPU_IDLE_SECONDS` (0, the default with public calls: it ends with the call), `LIVE_GPU_BOOT_TIMEOUT_S`, `LIVE_GPU_WARM_HOURS` (hours in IST in which an idle container stays), `LIVE_GPU_KEY_DIR` (ledger, state, kill switch).
- **The faster face:** `LIVE_GPU_FACE_WAY=all` (the makers' faster way with 8 bit) and `LIVE_GPU_KEEP_COMPILED=1`: what PyTorch compiled stays in the Volume. Measured with both: ready after 185, 262, 192, 224 and 235 s (five starts); the first start of all, which compiles, took 726 s. Another way, card or version compiles anew once: let `LIVE_GPU_BOOT_TIMEOUT_S` be longer for that one start.
- **Whose face:** with `KNOWLEDGE` on, a call takes the folder with the id of its avatar's profile (`nancy`; `eitan` is Jarvis). Each needs its own folder in the Volume, else that avatar's video is refused; it never gets another face. With `KNOWLEDGE` off it is the folder of `LIVE_GPU_PORTRAIT`. `LIVE_GPU_AVATARS` (for example `eitan,nancy`) names whose call may start the GPU; empty means only `LIVE_GPU_PORTRAIT`. The others are called by voice, and nothing starts for them.
- **Ear and voice:** `LIVE_GPU_EAR` is `large-v3-turbo` (the default at Modal), `base.en` or `cpu`; `LIVE_GPU_VOICE=cpu` keeps the voice on the server. `cpu` works for every `LIVE_GPU`. The versions on the processor always stay the spare.
- **The pictures on their way:** `LIVE_GPU_WIRE=h264` (the default at Modal): the container sends its pictures as one H.264 stream, about 1 Mbit/s instead of 6.5, and this server opens it. `jpeg` is as before. It needs PyAV in the container: after an update once `build`, without a GPU. If H.264 is missing there, the pictures go as JPEG and the log says so. From here to the browser `LIVE_PICTURES=small` does the same (off by default). The first ran at Modal (25 pictures a second in the owner's browser), the second with stand-ins only.
- **`LIVE_GPU_MODAL_APP`:** another name for each server. Whatever has this name at Modal belongs to this server and may be ended by it.
- **Kill switch:** the file `disabled` in `LIVE_GPU_KEY_DIR`, as with RunPod. It stops new calls, not a call that runs.
- **Proof from Modal's own lists:** `python -m uav_backend.modal_gpu proof`; end everything of this server: `python -m uav_backend.modal_gpu stop`. Both, and the watchdog, need only the token and `LIVE_GPU_MODAL_APP`: when another setting cannot be read, they say so and go on.
- **Watchdog**, from a timer on the host, also after `docker compose down`: `python3 deploy/hostinger/live_modal_watchdog.py ENV_FILE LIVE_GPU_DIR [--all-idle] [--dry-run]`. The timer: `systemd/uavatar-staging-modal-watchdog.timer` and `.service` (every 2 minutes, as for RunPod; not installed anywhere); for the live site `systemd/uavatar-live-modal-watchdog.*`. Tried on Ubuntu 26.04 with a stand-in for Modal: it needs a user with uid 10001 on the host ("The way there and back", block 1). The service is not root: it runs as uid 10001, the user of the app in the container, sees `private/live-gpu` read-only and logs to `/var/log/uavatar-staging-modal-watchdog/`; it needs systemd 247 or newer and an app folder that this user may read. The host needs its own Python for Modal: `python3 -m venv /srv/uavatar-live-staging/modal-env`, then its `pip install -r trainer/requirements-modal.txt`.
- **Models (costs money, only with the owner's yes):** `live_app.py fill --yes`, then `live_app.py portrait <folder> <name> --yes`, with the Python for Modal and the token in the environment.
