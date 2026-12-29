# Going live with the 2-minute call: check list for the owner

State of 29 December 2026: everything here is off, and nothing of it was deployed. Go from top to bottom, one step a day if you like. Do not start a step before its box is ticked.
The settings stand in the private file `uavatar.env` on the server. It is never in git. Details: [DEPLOY.md](../deploy/hostinger/DEPLOY.md).

## 1. The avatars know only approved facts

- [ ] A named person at SPM has read the cards and set the right ones to `approved`. The server loads no others.
- [ ] You have decided which catalogue counts, and whether names, phone numbers and commissions may be said.
- [ ] A lawyer has said yes to the name "Jarvis", to the company and product names, and to claims about medical products.

| Set | Value |
|---|---|
| `KNOWLEDGE` | `spm` |
| `KNOWLEDGE_DIR` | the private folder with `spm/cards.json`; mount it read only (`compose.yml` does not do it yet) |

From this step on Nancy answers only from these cards, also in the calls of today.
Check: the log says how many approved cards each pack has. If a pack is missing, the server does not start.

## 2. Calls for every visitor, by voice only

- [ ] The signed consent form of the person behind Nancy covers a public website, live calls, her picture and the voice.
- [ ] You have approved the sentences of the page and the picture of Jarvis. It must lie beside Nancy's in the media folder as `eitan.jpg`.
- [ ] The privacy text is approved: voice not kept, words go to a language service, one cookie, addresses only scrambled.
- [ ] The language service (Groq) allows enough requests. The free key stops after about 100 a day.
- [ ] A copy of the server that is not public was tried first with a real microphone, a phone and the real proxy.

| Set, in this order | Value |
|---|---|
| `GROQ_API_KEY`, `SESSION_SECRET` (32 characters or more), `PUBLIC_ORIGINS` | private; there already |
| `TRUST_PROXY` | `1`, else all visitors count as one address |
| `LIVE_GPU` | leave it out: voice only, no GPU |
| `MAX_CALLS` | `1`: calls at the same time |
| `PUBLIC_CALL_S` | `120` |
| `VISITORS_FILE`, `COSTS_FILE` | files in a private folder that is mounted and can be written |
| `ACCESS_OPEN` | `1`: no code. **Alone it opens calls without the 2 minutes and without the limit of 3 a day** |
| `PUBLIC_CALLS` | `1`, last, in the same restart as `ACCESS_OPEN` |

Check: the log says "public calls: ON, 120 s each". Make one call yourself. The fourth call of a day must be refused.

## 3. Video

- [ ] Step 2 ran for some days without trouble.
- [ ] A lawyer has read the licences of the face model ([LIVE_CALL_NOTES.md](LIVE_CALL_NOTES.md), [MODEL_SCREENING.md](MODEL_SCREENING.md)). The two papers do not agree on FlashHead Pro.
- [ ] You have said yes in writing to an amount for a day, for a month, and a last day.
- [ ] The volume at Modal holds a folder for each avatar (`nancy`, `eitan`). Without its own folder an avatar has no video.
- [ ] The watchdog timer is installed on the server (so far there is only a version for the staging copy), and `python -m uav_backend.modal_gpu proof` shows that nothing runs.

| Set, in this order | Value |
|---|---|
| `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`, `UAV_MODAL_PROXY_KEY`, `UAV_MODAL_PROXY_SECRET` | private keys |
| `LIVE_GPU_KEY_DIR` | private mounted folder: cost ledger and stop file |
| `LIVE_GPU_DAY_CAP_USD`, `LIVE_GPU_MONTH_CAP_USD`, `LIVE_GPU_APPROVED_UNTIL` | your limits; the last one as `YYYY-MM-DD` |
| `LIVE_GPU_MAX_STARTS_PER_DAY`, `LIVE_GPU_MAX_CALLS_PER_DAY`, `LIVE_GPU_MAX_POD_MINUTES` | small numbers at first |
| `LIVE_GPU_CARD_PER_S`, `LIVE_GPU_CPU_CORE_PER_S`, `LIVE_GPU_MEMORY_GIB_PER_S` | Modal's prices of that day |
| `LIVE_GPU_PORTRAIT` | `nancy` |
| `MAX_CALL_S` | `900` or more: it also counts the minutes in which the GPU starts |
| `LIVE_GPU` | `modal`, last |

If a limit is missing, no GPU starts. Each day compare `python -m uav_backend.costs` with Modal's own bill.

## Off in ten seconds

- **Everything:** in the folder of `compose.yml`: `docker compose -p uavatar-live stop -t 5`. The whole website is then away, Sofia too.
- **Only video:** make an empty file with the name `disabled` in the folder of `LIVE_GPU_KEY_DIR`. New calls are by voice; a call that runs goes on. To end the GPU too: `python -m uav_backend.modal_gpu stop`.
- **Only the public calls (a restart, about a minute):** take out `PUBLIC_CALLS` **and** `ACCESS_OPEN` together, set `ACCESS_CODE_HASHES` or `ACCESS_INVITES_FILE`, then `docker compose -p uavatar-live up -d`. Without one of these two the server does not start.

## What nobody has tried yet

- A real call with a real microphone, on a phone, in Safari or Firefox; a full call of 2 minutes in a browser.
- The build of the Docker image, and the real proxy with the new time and number limits for connections.
- Anything at Modal: start, stop, price, picture speed. The face model was measured at about 21 pictures a second; 25 are needed.
- A change from Nancy to Jarvis on a real card, and two video calls at the same time.
- Many real visitors at once. The tests used 60 pages on one PC with stand-ins for ear, voice, language and face.
