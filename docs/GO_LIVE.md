# Going live with the 2-minute call: check list for the owner

State of 30 December 2026, 10:00: steps 1 to 3 are on at the live site by the owner's word (video since 10:11). Boxes that are not ticked were not done, only decided over. Go from top to bottom, one step a day if you like. Do not start a step before its box is ticked.
The settings stand in the private file `uavatar.env` on the server. It is never in git. Details: [DEPLOY.md](../deploy/hostinger/DEPLOY.md).

## 1. The avatars know only approved facts

- [ ] A named person at SPM has read the cards and set the right ones to `approved`. The server loads no others.
- [ ] You have decided which catalogue counts, and whether names, phone numbers and commissions may be said.
- [ ] A lawyer has said yes to the name "Jarvis", to the company and product names, and to claims about medical products.

| Set | Value |
|---|---|
| `KNOWLEDGE` | `spm`, or `spm,uboss` for both packs |
| `SALES_NANCY`, `LLM_PROVIDER` | `0` and `groq`, in the file `.env` beside `compose.yml` (not in `uavatar.env`): the setting in which the cards were tried. To go back, take both lines out |

The cards lie on the server in `private/knowledge/spm/cards.json`; `compose.yml` mounts this folder read only.

From this step on Nancy answers only from these cards, also in the calls of today.
Check: the log says how many approved cards each pack has. If a pack is missing, the server does not start.

## 2. Calls for every visitor, by voice only

- [x] Nancy's picture is made by AI (the owner's word and the mark in the file, 2 January 2027), and her voice is a stock voice of Kokoro: no consent form of a person is needed. The label "AI avatar" stays in every call.
- [ ] You have approved the sentences of the page and the picture of Jarvis. It must lie beside Nancy's in the media folder as `jarvis.jpg`.
- [ ] The privacy text is approved: voice not kept, words go to a language service, one cookie, addresses only scrambled.
- [ ] The language service (Groq) allows enough requests. The free key stops after about 100 a day.
- [ ] A copy of the server that is not public was tried first with a real microphone, a phone and the real proxy.

| Set, in this order | Value |
|---|---|
| `GROQ_API_KEY`, `SESSION_SECRET` (32 characters or more), `PUBLIC_ORIGINS` | private; there already |
| `LIVE_GPU` | leave it out: voice only, no GPU |
| `MAX_CALLS` | `1`: calls at the same time |
| `PUBLIC_CALL_S` | `120` |
| `PUBLIC_CALL_GAP_S` | seconds between two calls of one visitor; without it 60 |
| `ACCESS_OPEN` | `1`: no code. **Alone it opens calls without the 2 minutes and without the limit of 3 a day** |
| `PUBLIC_CALLS` | `1`, last, in the same restart as `ACCESS_OPEN` |

`compose.yml` sets `TRUST_PROXY` and the files for the counts and the costs (`private/calls`). The folder must exist first and belong to the user of the app (DEPLOY.md, "The way there and back", block 1), else no count is kept.

Check: the log says "public calls: ON, 120 s each". Make one call yourself. The fourth call of a day must be refused.

## 3. Video

- [ ] Step 2 ran for some days without trouble.
- [ ] A lawyer has read the licences of the face model ([LIVE_CALL_NOTES.md](LIVE_CALL_NOTES.md), [MODEL_SCREENING.md](MODEL_SCREENING.md)). The two papers do not agree on FlashHead Pro.
- [ ] You have said yes in writing to an amount for a day, for a month, and a last day.
- [ ] The volume at Modal holds a folder for each avatar (`nancy`, `eitan`). Without its own folder an avatar has no video.
- [ ] The watchdog timer is installed on the server (DEPLOY.md, "The way there and back", block 4; it needs a user with the number 10001), and `python -m uav_backend.modal_gpu proof` shows that nothing runs.

| Set, in this order | Value |
|---|---|
| `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`, `UAV_MODAL_PROXY_KEY`, `UAV_MODAL_PROXY_SECRET` | private keys |
| `LIVE_GPU_MODAL_APP` | another name than on staging, else each server ends the GPU of the other |
| `LIVE_GPU_DAY_CAP_USD`, `LIVE_GPU_MONTH_CAP_USD`, `LIVE_GPU_APPROVED_UNTIL` | your limits; the last one as `YYYY-MM-DD` |
| `LIVE_GPU_MAX_STARTS_PER_DAY`, `LIVE_GPU_MAX_CALLS_PER_DAY`, `LIVE_GPU_MAX_POD_MINUTES` | small numbers at first |
| `LIVE_GPU_CARD_PER_S`, `LIVE_GPU_CPU_CORE_PER_S`, `LIVE_GPU_MEMORY_GIB_PER_S` | Modal's prices of that day |
| `LIVE_GPU_PORTRAIT`, `LIVE_GPU_AVATARS` | `nancy`; the avatars whose call may start the GPU, for example `eitan,nancy` |
| `LIVE_GPU_FACE_WAY`, `LIVE_GPU_KEEP_COMPILED` | `all`, `1`: without them a start takes 12 minutes and the picture is too slow |
| `LIVE_GPU_USUAL_START_S` | what the page names as waiting time until this server has measured a start itself (measured on the laptop: 185 to 262) |
| `MAX_CALL_S` | `900` or more: it also counts the minutes in which the GPU starts |
| `LIVE_GPU` | `modal`, last |

The cost ledger and the stop file lie in `private/live-gpu`. If a limit is missing, no GPU starts. Each day compare `python -m uav_backend.costs` with Modal's own bill.

## Off in ten seconds

- **Everything:** in the folder of `compose.yml`: `docker compose -p uavatar-live stop -t 5`. The whole website is then away, Sofia too.
- **Only video:** make an empty file with the name `disabled` in `private/live-gpu`. New calls are by voice; a call that runs goes on. To end the GPU too: `python -m uav_backend.modal_gpu stop`.
- **Only the public calls (a restart, about a minute):** take out `PUBLIC_CALLS` **and** `ACCESS_OPEN` together, set `ACCESS_CODE_HASHES` or `ACCESS_INVITES_FILE`, then `docker compose -p uavatar-live up -d`. Without one of these two the server does not start.
- **Back to the old image:** first the switches off, then the image; the old one does not know the 2 minutes. The commands and the check after each: DEPLOY.md, "The way there and back".

## What was tried, and what not (30 December 2026)

Tried, on the owner's laptop only:

- Seven starts at Modal. With the kept pack a start takes 185 to 262 s (five starts, 220 s in the middle); a lone call of about 2 minutes costs 0.31 to 0.36 dollars, two thirds of it for the start. After each call Modal's own list was empty.
- Real calls of the owner with both avatars, with a real microphone, on a computer.
- The way with 8 bit: 28.9 pictures a second in a speed run, 25 in a call.

Not tried by anybody:

- A phone, Safari or Firefox; a call through the real proxy of the server; two video calls at the same time.
- The build of the Docker image, and a start of the GPU from the server.
- The repairs of 30 December (no second face, lips in time) with the real face: until now only with a made-up face server.
- Many real visitors at once. The tests used 60 pages on one PC with stand-ins for ear, voice, language and face.
