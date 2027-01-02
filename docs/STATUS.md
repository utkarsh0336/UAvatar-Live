# Status

Start of every session, on both devices: [worklog/START-HERE.md](../worklog/START-HERE.md), the common log.

The module Avatar Trainer (photos in, a teacher at a smart board out) has its own status: [avatar-trainer/STATUS.md](avatar-trainer/STATUS.md).

## 2027-01-02: he listens while you speak, four languages, and the rest of the education plan
- **The calls (Nancy, Jarvis), Sofia and the teacher** answer in the face during a sentence, stop at an interruption, wait for a thought and talk English, Hindi, Hebrew and Spanish. All behind switches that are off; off is as before, byte for byte, except that a call for help reaches a person everywhere now, with every switch off. Row by row, with what fails: [STRICT_INTERACTION.md](STRICT_INTERACTION.md). No person was heard, no card was used, nothing of it is on the live site.
- **The education module:** accessibility in three languages by program, the teacher's evening page, online classes at the door (LiveKit itself is not loaded), what each avatar may teach and say, a profession by settings, an assistant for common mistakes, guides for students and parents, a test for every finished point of the requirements. State of each module: `docs/school/status`.
- **Ready for a rented card, never run there:** one command with a hard end and a limit, [GPU-RUNBOOK.md](GPU-RUNBOOK.md). The first run goes from the laptop (the owner, 2 January 2027, 17:38 IST): [log](../worklog/2027-01-02.md), last part.
- **The first page of the website** has three modules: Sales with Nancy, Education with Eitan, Training with Jarvis. In `main`, not on the live site.
- Open and by whom: [log](../worklog/2027-01-02.md).

## 2026-12-31, night: the owner's design is the education module
- On the owner's word of 21:07 the pages from Claude Design are built into `school/` and `frontend/src/school`: UMaster, School Master, Teacher and Student with one frame, the class as a full-screen video call. They read the real service with practice data. What is where, what is practice, what is missing, what was not tried: [M22](school/status/M22.md); the day: [log](../worklog/2026-12-31.md).
- The button "Sign In for Education Module" of the website opens it on this PC. Online it leads nowhere yet: the education module is on no server.

## 2026-12-31, 14:58 — The owner's papers for all three avatars (Jarvis and Nancy live, Sofia on the laptop)
- Jarvis, Nancy and Sofia know the three papers about UCXO, UAvatar and UBOSS and the SPM package: 574 whole answers, each in three wordings and with steps that go deeper, and 836 single facts that are found by whole questions; a small classifier of our own finds them in milliseconds. How: [KNOWLEDGE.md](KNOWLEDGE.md). Numbers, faults and what was not tried: [log](../worklog/2026-12-31.md).
- On uavatar-live.ubossai.com since 14:58 IST for Jarvis and Nancy, on the owner's word (swap `20261231-1456`); sooner answers since 16:47 (swap `20261231-1642`). Sofia since 18:30 (swap `20261231-1825`), with recorded answers only.
- Open: the owner's first live call with it, the owner's list of contradictions in the papers, and Sofia on the live site (she needs her voice or prepared sound there).

## 2026-12-31 — "As if a person sat there" is live (uavatar-live.ubossai.com, 10:40 IST, the owner's word)
- The work of the branch `real-call` is in `main` and on the live server; what was checked, found and repaired: [log](../worklog/2026-12-31.md). Measured in one local call of the owner: 2.1, 2.8 and 3.5 s from the end of a question to the answer.
- Not tried: a video call on the live site with this version; Jarvis on the real card with the voice made there. Open: Nancy's signed consent, the first second of the face, how fast the avatar stops when somebody speaks over it.

## 2026-12-30, afternoon — "As if a person sat there": listening face, faster and calmer talk (branch `real-call`; in `main` and to go live since 31 December, on the owner's word)

- **The owner's order:** make the calls with Jarvis and Nancy as real as possible, on the local page only. Live only after the owner writes "real lag raha hai, live karo". No rented GPU on this desktop without a written yes for one call.
- **Done, with numbers, limits and what was not tried:** [REAL_CALL.md](REAL_CALL.md).
- **Three judges who were not told which film is older** (whole call, made-up caller, recorded face as a stand-in): all three took the new one. What they found is repaired or listed there.
- **Tests, evening:** 44 backend modules and 260 page tests (each passed on the last state; `test_patience` failed once with eight modules side by side), lips 10 of 10 for Jarvis and 9 of 9 for Nancy, visitors 33 of 33, automatic GPU with a made-up Modal 15 of 15, phone sizes 16 of 16, listening face 16 of 16, 60 of 60 private questions. Under heavy load single checks fail and pass again on a quiet computer.
- **The voice** is one line for each avatar in `backend/.env` (`VOICE_EITAN`, `VOICE_NANCY`); the owner chooses on the laptop. 270 sentences for each avatar lie ready in one of the new voices.
- **Not tried:** the real live face with any of it, a real person or phone, the language model at Groq.

## 2026-12-30, 10:12 — The calls are on the live website, and video is switched on

This and the entries below that name the local branch `live-call` came into `main` together, as one commit, on 30 December 2026.

- **The owner's order of 9:46:** put the live call onto uavatar-live.ubossai.com, with both packs of cards, open to everybody.
- **Done** as in [DEPLOY.md](../deploy/hostinger/DEPLOY.md), "The way there and back", blocks 1 to 3: the image was built on the server (the first real build), tried on a closed port, then swapped. The site before it is kept there (image, folder and settings).
- **Seen on the live site from outside:** the page on a computer and in phone size without a failed request; one whole voice call with Jarvis by a made-up microphone: four answers, all right, 0.9 to 2.1 s after the question.
- **Video on since 10:11:** the owner brought the keys of Modal to the server. The watchdog ran once without a fault, its timer runs every 2 minutes, Modal's own list was empty at 10:12. The page offers a video call for Jarvis and Nancy.
- **First start of a GPU from the server, 10:12:** it began by itself with the call and was off 17 s after the call. The call ended after 1:52, before the picture (a start takes 3 to 4.5 minutes), and the page had named no time, because this server had not measured a start yet.
- **Repaired and live since 10:22** (38 backend modules, a trial on the closed port): a start time from the first call on (`LIVE_GPU_USUAL_START_S`), the pause between two calls is a setting (`PUBLIC_CALL_GAP_S`), and no limit for the address of the proxy in front: behind it all visitors have one address, so one visitor's call held up all others. Now only the browser counts there.
- **First video call with a picture on the live site, 10:24 to 10:28:** ready after 186 s, greeting 170 of 177 pictures. One answer was cut off at picture 98 of 180, because any sound of 0.6 s stopped the avatar without a look at the words.
- **Noise and words over an answer (Jarvis and Nancy):** the ear now looks for words first. Noise, "mm-hmm" and the avatar's own echo do not stop it; at other words it says its sentence to the end and then answers; "stop", "wait" and "no" stop it at once. While it listens, unsure noise and voices 9 dB quieter than the caller are left alone. Measured on the laptop with the real small ear and 12 made sounds over an answer: 12 of 12 as wanted, before 7 of 12; while it listens 11 of 12. Limits set by 26 lines of real calls. **Not tried:** with the large ear at the GPU and real people in a room. A second person near the microphone, almost as loud as the caller, is still taken for the caller.
- **Call with the new rules on the live site, 10:59 to 11:02** (owner: "it seems fine now"): ready after 171 s; a sound over the greeting (1.3 s, the large ear unsure at -0.66) did not stop the avatar; greeting 170 of 177 pictures, one answer 100 of 107, no gap, 3.3 s after the question; the GPU was off 6 s after the call, about 0.22 $. A question over an answer did not come up in this call.
- **Not tried yet:** the time on the live page as a visitor sees it, a real phone, many visitors at once, Nancy on the live site.
- **Sofia** on the live site speaks recorded sentences only, since 31 December also the answers from the cards; her live voice is not in the image.

## 2026-12-30, morning — On a slow line the voice waits for the face (local branch `live-call`; the owner's page on the laptop only)

- **Seen in the owner's real call with Jarvis, 8:50:** the greeting was right; the answer after it was spoken by a still face. Its first picture came 3.5 s after the voice was ready, the page waited only 3 s, and then none of the 108 pictures that came was in time. The line to the laptop was uneven at that hour (78 to 1,109 ms there and back to a public address).
- **Repaired** (`lips.ts`, `voiceSession.ts`): the voice goes only as far as its pictures are there. When the line stops, both stop together at a quiet moment and go on together. Only after 8 s without a first picture, or 5 s without a next one, the voice goes on alone.
- **The same call with a made-up face server** (`verify-lips.mjs`, answer 7), before and after: with lips 0 and 96 % of the answer, still face 5.8 and 0.3 s. The price: on such a line this answer begins about 1 s later.
- **Tests:** website 227 (one speed test of the school part failed once on the busy laptop and passed twice alone), lips 10 of 10 (Jarvis) and 9 of 9 (Nancy), visitor check 33 of 33, automatic GPU with a made-up Modal 15 of 15.
- **Not tried:** the real live face with this repair. Nothing was changed on the GPU's side.

## 2026-12-30 — The free rest of the live-call prompts: a review and its repairs (local branch `live-call`; the owner's page on the laptop only)

- **Answers:** a question about something else no longer gets a card of the product before (676 of 1,950 made-up cases before, 39 now, all of them rightly); "A, not B" is answered for A in every pair that was asked; two products in one question each get their card. Older lists: no wrong card.
- **By voice:** 60 questions, 58 heard and answered as in writing. In the two others the test voice read "IV" as "Roman four"; repaired, spoken again, and both right.
- **Money and server:** failed starts always count, a last day in a wrong form switches the video off, `stop` and the watchdog work also with a bad setting or a full disk.
- **Website:** lips no longer run ahead after a pause in the voice (up to 1.19 s before, 0 now, with a made-up face server); a lost microphone or a stopped sound is taken back.
- **Prompt 7:** five starts 185 to 262 s, about 1 request to the language model in 2 calls: [LIVE_CALL_NOTES.md](LIVE_CALL_NOTES.md), sections 3 and 5.
- **Tests:** 38 backend modules, website 216, visitor check 33 of 33, automatic GPU 15 of 15, lips 9 of 9 and 8 of 8, with stand-ins. **Not tried:** the real live face with these repairs, a real phone, a Docker build, staging.

## 2026-12-30 — After two real calls: no second face, no late lips, answers to the question that was asked (local branch `live-call`; the owner's page on the laptop only)

- **Picture and voice**, measured with a made-up face server (`frontend/scripts/verify-lips.mjs`), before and after: pictures with two faces 73 of 2,799 and 0 of 2,454, lips at worst 716 and 40 ms behind the voice, a card question answered after 4.3 and 2.5 s. **Not tried at Modal.** When pictures come very late, the voice starts after 3 s with the resting face (changed the same morning, see above).
- **Answers:** what is said around a question no longer changes the answer (178 of 1,284 wrapped questions before, 0 now); an open question is kept; where no card answers, the avatar says so. Small talk needs no language model.
- **Tests:** 38 backend modules, website 199, visitor check 33 of 33, automatic GPU 15 of 15 and lips 7 of 7, both with stand-ins.
- In detail: [the log](../worklog/2026-12-30.md).

## 2026-12-30 — The GPU starts with a video call and ends when the caller hangs up (local branch `live-call`; on for the owner's page on the laptop only)

- With public calls the container no longer waits for the next caller (`LIVE_GPU_IDLE_SECONDS=0` is the default there). `LIVE_GPU_AVATARS` names whose call may start it.
- `frontend/scripts/verify-auto-gpu.mjs`, real browser and server, made-up Modal: 15 of 15, the end 0.1 s after hanging up, a closed tab or a killed server.
- One real call at Modal with Nancy: started by itself, live picture after 278 s, greeting with moving lips, Modal's list empty 10 s after hanging up, 0.34 dollars. **Not tried:** her answer to a question on the GPU, two callers one after the other, a real phone.
- Every caller waits for a start of his own (185 s and 262 s measured) and costs about 0.36 to 0.45 dollars for 2 minutes of talk.

## 2026-12-30 — All three avatars know both companies, and say nothing rather than something wrong (local branch `live-call`; nothing deployed)

- One card core with both packs for Jarvis, Nancy and Sofia (`KNOWLEDGE=spm,uboss`). The cards are not approved: laptop only.
- Eight lists of made-up questions, 1,021 turns, read by Claude alone. At the first asking 8 to 14 in 100 were wrong or beside the point in seven lists; with the general rule about unexplained words 4 of 122 in the eighth, none with a wrong fact.
- Sofia's page sends every question that names a product or a company to the cards; before, 133 of 1,021 stayed with the page and some got a line about herself.
- Backend modules, website 190 tests, visitor check 33 of 33. Not tried: a real microphone or phone, together with the live face.
- In detail: [the log](../worklog/2026-12-30.md).

## 2026-12-29 — First video call at Modal, a light video line, a new call page, Sofia and the companies (local branch `live-call`; nothing deployed)

- **First video call at Modal** (one RTX PRO 6000, 1,320 s): the start took 726 s, 670 of them for compiling and warming up. The pictures stalled: as JPEG they need 6.5 megabits a second to the laptop, the line gave 3 to 9. Lips up to 0.8 s off.
- **Second video call** (Jarvis, 325 s, 0.36 dollars): start 185 s from the kept pack, 25 pictures a second without a gap, lips 10 to 12 ms off (18 ms at the worst 95 percent). Open: one answer came 11.8 s after the question.
- **Jarvis while he listens:** the browser lets the whole still picture breathe, blink and move the head, and his hands move lightly while he speaks; no GPU. Not yet tried together with the real live face.
- **The answer to the first call's pictures:** they travel as one H.264 stream (`LIVE_GPU_WIRE`, default `h264`), and the avatar goes on listening until the first picture of the answer is ready. With stand-ins on a line of 3 megabits: 1.13 instead of 2.99 megabits, 24.8 instead of 11.8 pictures a second, no stall. Broken pictures: JPEG, or the call goes on by voice.
- **Call page:** the avatar fills the page, the visitor is a small picture, subtitles over the picture, "AI avatar" always visible. Looked at in four sizes with a film as the live face. Not tried: a real phone.
- **Card core:** 218 of 315 older judged questions right by the rules alone (169 before), a wrong card once (14 times before). Part of these questions was used while repairing. The language model's part was not run.
- **Sofia** answers about the companies by voice when `SOFIA_LIVE=1`, also without a small local model (`SOFIA_OLLAMA=off`), and understands misheard, Hinglish and short follow-up questions: 1,071 of 1,100 made questions (750 before; also used for the repair). Only on the laptop: no card is approved.
- **Tests:** website 189, visitor check 33, the backend modules of the changed parts, the trainer's suite: four of its tests failed while the computer was fully busy and passed alone.
- The day in detail: [the log](../worklog/2026-12-29.md).

## 2026-12-29 — Speed of the live face at Modal: 26.3 pictures a second for one minute, start 7 minutes (local branch `live-call`)

- Measured on one RTX PRO 6000 with SoulX-FlashHead Pro, the makers' faster way without 8 bit, compiled: 26.3 pictures a second over 60 s of sound, one of 54 steps late; compiling and warming up 426.5 s. File: `measured.json` of the run `fast-1` (private).
- Not measured: the way with 8 bit (it ended while loading; repaired, not tried on a card again), ten minutes in real time, a start that keeps the compiled model. All of it: [the log of the day](../worklog/2026-12-29.md).

## 2026-12-29 — Jarvis has his own voice and face; tests on the laptop (local branch `live-call`; nothing deployed, no GPU)

- `frontend/src/profiles/eitan.json`: voice `am_fenrir`, picture `/local-media/jarvis.jpg` (AI-made by the owner, private, not in git). Website 181 tests, backend 34 modules pass. Not tried: the new face in the live video, the pages with the picture in a browser. His listening clips are not made yet.
- The state at Modal and how the tests ran here: [the log of the day](../worklog/2026-12-29.md).

## 2026-12-29 — Limits for connections, the right face, true texts, check list (desktop; nothing deployed, no paid service)

- **Connections** (`server.py`, constants at its top): 15 s for the head of a request, 15 s for its body, 150 s for a line that waits for its next request, 32 KB for a head; 64 lines at once from one address (behind the proxy with `TRUST_PROXY` the visitor's own), 160 in all. Calls, the queue, clips and Sofia's answers have none of these time limits. The timer of `MAX_CALL_S` ends with its call.
- **The time-out of the test page, very likely:** the server let only 5 new connections wait at the door. 60 at once were in part refused or answered 2 s late on Windows; now 128 may wait and the slowest of 60 took 0.04 s. The old time-out itself was not seen again, so this is not proven.
- **The wrong face:** a face server with one picture shows Nancy only; for Jarvis the video is refused (code `face`), the lease of a public call is given back, and the visitor goes on with "Talk by voice now".
- **Texts:** every sentence about calls stands in `frontend/src/home/calls.ts` and follows `/api/access`. With the switch off the first page and the avatar page have the same words as before (compared in the browser). The new sentences wait for the owner's yes.
- **[GO_LIVE.md](GO_LIVE.md):** the check list for the owner. Each name of a setting was looked up in the code.
- **Open:** a client that takes an ordinary answer or a clip very slowly still holds its thread (the number limits hold it down); the description in `index.html` names only Nancy's voice call; the limits were not tried behind the real proxy.
## 2026-12-29 — Repairs after a review of the public calls (desktop; nothing deployed, no paid service)

- Limits, waiting line, privacy sheet, word guard, private files and the watchdog service for Modal were tightened, each with a test. Not tried: the service on Linux (systemd), and what a real language model says under the new guard. Two new sentences on the sheet (`frontend/src/visit/visit.ts`) wait for the owner's word.

## 2026-12-29 — Credits of the calls, misuse tests, four old tests (desktop; nothing deployed, no paid service)

- **Page:** `frontend/public/credits.html`, "Models and programs" in the footer beside Sofia's credits. Only what files of this repository prove. Not on the page, because no file here states them: the licences of Silero VAD and of gpt-oss-20b. FlashHead Pro is named with its open point (its licence field says "other"); on commercial use `MODEL_SCREENING.md` (not cleared) and `LIVE_CALL_NOTES.md` (may) differ, so the page says nothing about it.
- **Misuse:** `python -m tests.test_misuse`, 32 checks, 59 s on Windows (52 s on Linux in WSL, before the last merge), with stand-ins for ear, voice, language model, face and RunPod. After each case: 0 calls, 0 places, 0 leases, no thread left, the server answers. One of six full runs after the merge ended with a time-out of the test page, cause not found; it did not come again.
- **Repaired in `ws.py`, each shown by a test first:** a message in many small pieces had no limit of size (now 8 MB for the whole message); a page that took nothing any more, or did not answer the close, kept its place and the GPU (now the line is cut after 10 s and 3 s). On Windows a waiting read does not end from the own side, so there the test lets the page go away itself.
- **Open in `server.py`, repaired later the same day (above):** a connection that sends no whole request holds a thread until it goes away (no time limit for the head); after a broken message the timer of `MAX_CALL_S` runs on until its end.
- **Four old tests repaired, no code changed.** `test_phase2_grounded` (3): the natural talk of 23 December, a fixed opening and a fixed question around the unchanged reviewed sentence; the router (before 23 December) puts a label on an unknown question. So the words of such a question do go to the provider, for the label only; the answer is the fixed line whatever the label says, and with `SALES_ROUTER=0` nothing goes out. `test_sales_motion` (1): the rate at an objection is 1.0 on purpose since `bec5674`, not a fault.

## 2026-12-29 — The website can ask Modal for its GPU: code only, nothing ran at Modal (desktop; off by default)

- **Switch:** `LIVE_GPU=modal`. Without it nothing changes; `LIVE_GPU=runpod` works as before (`gpu_manager.py` is unchanged). The settings by name: [DEPLOY.md](../deploy/hostinger/DEPLOY.md).
- **Files:** `backend/uav_backend/modal_gpu.py` (caps, ledger, one container, stop, proof), `backend/modal_live/live_app.py` (what runs at Modal, and the tunnel), `deploy/hostinger/live_modal_watchdog.py`, `backend/tests/test_modal_gpu.py`.
- **A call:** caps and Modal's own list are checked, the whole possible cost is written into the ledger, one program starts the container and opens two local ports to it (WebSockets with a proxy token). The container ends after the idle time, at its longest life, at once when the video breaks, and with the server. A line of the ledger is settled only when Modal's list shows nothing of this server.
- **After a restart of the server** the container is not taken over: it is stopped and settled, and the next call starts anew.
- **Tested, no network:** `tests.test_modal_gpu` (31, a fake Modal and a fake clock). Of the 27 other backend test modules 24 pass. `test_phase2_grounded` (3), `test_sales_coaching` (8) and `test_sales_motion` (1) have 12 failures, the same count on the commit before this work (`bde7019`). They show only with `python -m unittest tests.<name>`: `python -m tests.<name>` runs nothing in seven of the modules and still ends with 0. By hand on this PC: the file for Modal is accepted by the real package `modal` 1.7.1 without a token, and the real tunnel carried 300 kB down and 100 kB up and back through the real bridge on loopback.
- **Only read, never tried:** everything at Modal: the build of the image, the fill, the start, the proxy token, the time limits, the end of the container when the program ends, and the answers of Modal's lists for this app. The bridge follows the trainer's, which ran there.
- **A known risk:** the trainer measured FlashHead Pro on this card with about 21 pictures a second when compiled, and 25 are needed; compiling took 478 s in that run ([avatar-trainer/STATUS.md](avatar-trainer/STATUS.md), step c). With the default `LIVE_GPU_BOOT_TIMEOUT_S` (600) such a start may end before it is ready.
- **Added the same evening: the face of the avatar that was called.** With `KNOWLEDGE` on, the backend sends the id of the profile (`nancy`; `eitan` is Jarvis) in a new optional message `V` before the first turn. The face server changes picture, fine texture and listening clips on the loaded model, without a new container. No frame is shown until it says whose face it is; without a picture of that avatar the video is refused, never another face. The old message flow still works. A face server that cannot change (RunPod's bundle of today) shows Nancy only: for a caller of Jarvis the video is refused and the call goes on by voice.
- **Added: the ear and the voice on the GPU.** `speech_worker.py --ear large-v3-turbo` (MIT, version and checksums pinned in `live_app.py`; the default for Modal only, base.en when it does not start on the card). At the start of a connection a message `H` brings the names of companies and products from the approved cards (at most 400 characters, never logged) and the voice of the profile. An older worker keeps working; a voice it does not have is made by the processor. `LIVE_GPU_EAR=cpu` and `LIVE_GPU_VOICE=cpu` switch each one back.
- **Added: the Docker image** gets the client of Modal in a Python of its own and the files for the container; the timer `uavatar-staging-modal-watchdog` is in `deploy/hostinger/systemd`, not installed. **The image was not built: there is no docker on this PC.** A test only checks that every copied file exists and is let through by `.dockerignore`.
- **Tested for this:** `tests.test_live_avatar_choice` (14, the real face server and speech worker over real sockets, stand-ins for the models). By hand: the whole face server with made-up pictures and clips and a stand-in for FlashHead, four calls Nancy, Jarvis, Nancy, start picture: each call showed only its own. All other backend test modules pass except `test_phase2_grounded` (3) and `test_sales_motion` (1), as before.
- **Not measured:** the seconds of a change of avatar on a real card; whether large-v3-turbo with the names hears better or invents names; both on one card beside the face. The large ear was never loaded.
- **Open:** a build of the Docker image, and `compose.staging.yml` still says `runpod`; a folder `portraits/eitan` in the Volume (picture and clips of Jarvis); two calls at the same time (one container, one caller); `sales_pilot.py` allows only `runpod` in local Sales mode, so the test call on this PC is refused until `modal` is allowed there too; a compiled model kept in the Volume; the daily cost line.

## 2026-12-29 — The 2-minute call for every visitor (desktop; off by default, nothing deployed, no real call made)

- **Switch:** `PUBLIC_CALLS=1`. It needs `KNOWLEDGE` (else the server does not start) and no access code (`ACCESS_OPEN=1`); on a server behind the edge proxy also `TRUST_PROXY=1`, else all visitors count as one address. `PUBLIC_CALL_S` (120), `VISITORS_FILE` (private file for the counts; empty: in memory, lost at a restart), `MAX_CALLS` (the places). Without `PUBLIC_CALLS` the page and the server are as before.
- **Server** (`backend/uav_backend/visitors.py`): the clock starts with the first picture or the welcome; at 1:40 the sentence that sounds is finished, those after it are left out, then the goodbye of the profile; one second after its last sound, at the latest at 2:00, the server closes with code 4001 and its reason. 3 calls a day (UTC) for one browser and one address, 60 s between two calls, 5 waiting, a place is kept 30 s. The queue has a line of its own, `/ws/wait`.
- **Kept:** counts, times and keyed hashes of addresses (salt new each day), nothing else.
- **Page** (`frontend/src/visit/`): cards for Jarvis and Nancy, sheet, microphone check, queue, call page, page after the call and at a limit. The card says "Live voice call" when the server has no live video.
- **No video today:** when a cap or the kill switch refuses the start, the visitor reads "Video calls are full for today" and gets "Talk by voice now"; `/api/access` then says no live video, so the cards offer the voice call (they ask again when a call is opened or left). After any failed start of a public call its GPU lease is given back at once.
- **The video dies in a public call:** the call goes on by voice, the sentence is said to its end, the clock goes on, the page says "The video stopped. We go on by voice.", the lease is given back. If it dies before the first picture, the visitor gets the button "Talk by voice now". Calls that are not public keep their choice.
- **Private cost log** (`backend/uav_backend/costs.py`, `costs.jsonl`): one line a day (IST): calls that began, minutes of video, GPU minutes, dollars of the ledger, dollars for one call, requests to Groq, and Modal's own bill, empty until `python -m uav_backend.costs bill DAY DOLLARS`. `python -m uav_backend.costs` prints 30 days. An open container counts with its whole reservation until it is settled. With `PUBLIC_CALLS` or a live GPU only.
- **Tests:** `tests.test_public_video` 14 (cap, dying video, cost log; fake Modal); `tests.test_visitors` 73 checks with a clock of its own; `scripts/verify-visitors.mjs` 31 checks in Chrome against the real server (`tests/visitors_server.py`), calls shortened to 30 s, stand-ins for ear, voice, language model and face, five addresses through a small proxy; 176 website tests. Of the other backend modules `test_phase2_grounded` (3), `test_sales_coaching` (8) and `test_sales_motion` (1) fail with unittest in a fresh worktree; the same tests fail at `bde7019`.
- **Weak:** people behind one address (an office, a mobile network) share the 3 calls and the minute. If the page does not report the end of the goodbye, he is silent until 2:00. A face that freezes while its connection stays open is not noticed. "Dollars for one call" divides by all calls, voice calls too. Requests of the last minute can be missing after a crash. A sentence longer than 20 s takes the place of the goodbye. A visitor's start of a call counts, also when the video then fails. Sofia's recorded lines still speak of a voice call with Nancy only.
- **Whole calls of 120 s with the real ear and the real voice** (the same evening; `scripts/verify-real-call.mjs`: Chrome, built page, real server, Whisper base.en and Kokoro on this PC's processor with 32 threads, which other work shared; the caller is a synthetic voice, the cards are made up). Everything that sounds in the page is recorded, written down again by small.en and compared with the captions.
  - Caller's last word to first sound: fixed answers and cards laid ready 0.6 to 1.0 s (all card questions of a call on a server that had 90 s of rest, one answer with a question of his own 1.9 s); a card said the first time 1.4 to 1.9 s, the first one of a call 2.3 to 2.5 s; a list of codes 1.4 to 1.7 s (2.9 s before). An open answer begins after 0.7 s with a short word.
  - Interruptions: quiet after 0.3 to 0.7 s. No gap while he speaks, no sentence cut, captions the same as the sound; the caption of an answer appears up to 1 s before its sound.
  - Clock at most 0.03 s off. Goodbye whole after 100 s, end of the call at 103 to 104 s; with a caller who never stops, goodbye after 112 s and the end at 117 s. In a silent call he says only welcome and goodbye. Active calls 0 afterwards.
  - Two calls at once: no gaps, first sound 0.7 to 2.6 s. Memory of the server: 1,339 MB after the start, 1,806 MB after the first call, 1,816 MB after the tenth.
  - Repaired: in the first call after a start, laying sentences ready held up the ear and the voice, and the first answer came after 14.9 s, now 2.3 to 2.5 s (measured with other tests running). Sentences are now laid ready only while an avatar speaks or nobody calls, and the sentences of cards too (up to 120). The ear on the processor now knows the names of the products ("Tiliapact" is heard as "Tilia packed"; no slower). The first code of a list sounds while the others are made.
  - Still weak: nothing is laid ready before the first call of an avatar, because `App.brain_for` starts it; codes of sizes are read in the order S, L, M. The pause between the short word and an open answer of the real language model was not measured, because the caller interrupted there. The processor of the hosted server is much smaller: not measured.
- **Not tried:** a person on the line, a real GPU, a real microphone (echo of the loudspeaker), phone, Safari or Firefox; the real pictures on the new pages; the edge proxy of the server.

## 2026-12-29 — One core for what an avatar says: cards, fixed answers, open talk (desktop; off by default, nothing deployed)

- **Switch:** `KNOWLEDGE=spm` and `KNOWLEDGE_DIR=<private folder>` (it holds `spm/cards.json`, only approved cards are loaded). Without them everything is as before.
- **Profiles:** `frontend/src/profiles/<id>.json`, read by the website and the server. Nancy and Jarvis (id `eitan`, `listed: false`: not on the website yet). A copied file is a new avatar, tried with a dummy on both sides.
- **Three lanes** (`backend/uav_backend/brain.py`, `knowledge.py`): an approved card, word for word; a fixed sentence for price, stock, delivery, other makers, use on a patient, an approval on no card, "are you a person", and a fact without a card; everything else at most two sentences of the language model, each through a guard. No card, and not the caller's name, goes to the language model. The lane is found by fixed rules, 1 ms on average.
- **In the call:** own voice for each avatar (`voices.py`), codes and telephone numbers spoken letter by letter, long lists offered and shown as a table on the call page, a short word before an open answer, never the same twice in a row.
- **Tests, no network:** `tests.test_brain` (made-up company, 60 questions: 56 right at first, 60 after repairs, so it is no independent check any more), `tests.test_brain_call` (20), 172 website tests. **Corrected on the same evening:** “all other backend test modules” stood here and was wrong. Eight modules have no start of their own, so `python -m tests.<name>` runs nothing in them and still ends well. With `python -m unittest tests.<name>` three of them failed in 12 places, the same 12 before this work (24ef272). `test_sales_coaching` (8) was an old test and is repaired; `test_phase2_grounded` (3) and `test_sales_motion` (1) were old tests too and were repaired later the same evening: all 33 modules pass.
- **Measured** with `tests.brain_call`, one spoken call of 8 questions, processor only, free Groq model: all 8 answers right; first sound after the caller's last word 0.6 to 0.7 s for fixed answers laid ready, 2.0 to 2.4 s for cards that are said the first time. A card is kept after that.
- **Requests to the language model:** only the open questions, one each. 1 in the call above.
- **Judged with 120 new questions** in the way visitors speak (private, trial cards that nobody approved, 24 calls of 5 questions, written before the judge read the code): of 80 to work with, 36 were right before the repairs and 75 after. **The honest number is that of the 40 locked ones, run once after all repairs: 24 of 40** (17 of 40 with the code before). One of the 24 is a card of the right kind that does not answer the question, so 23 by hand. The same helper wrote and repaired, so the locked ones are not fully independent either. Of the 16 faults, 8 were questions about the company or a product that went to open talk, 6 refusals although a card answers, 2 cards that do not answer (one of another product). Nothing was repaired after that run.
- **Guard:** no longer only a list of words. A sentence of the language model about an unnamed somebody or something (“they”, “it”, “the owner”, “yes, there are”) is dropped unless it is clear that something else is meant. 40 false and 40 harmless sentences written before the repair: false ones passed 24, now 0; harmless ones dropped 2, now 3. With 20 and 20 new ones, before a last correction: 6 false ones passed, 3 harmless ones were dropped.
- **Weak:** company questions without a clear word for it (a trial, the safety of data, minimum order, free samples) still reach open talk; there only the guard protects. No test with a real language model was made after this repair.
- **More than one company, and Sofia** (later the same day): with `KNOWLEDGE=a,b` the team and the contact are those of the company that was asked about, tested with two made-up companies. Sofia asks the same core, from her own profile (`"kind": "guide"`, never in the call list); see [SOFIA.md](SOFIA.md). Weak: a company is recognised by its names and products only; a question that names neither goes to the company that was spoken about last, or to the first one of the profile.
- **The language model names the topic** (`topics.py`, `BRAIN_TOPICS`, on with `KNOWLEDGE`, `0` = as before): where the rules end in open talk or in "no confirmed answer", the one request of open talk answers `TOPIC <product> <field> <search words>`, and a card or a fixed sentence speaks, or `TALK` with at most two guarded sentences. The model sees product titles, field names, the caller's words and the open talk before, never a card. No second request; when the model fails, as before. "No confirmed answer" now waits for the label too.
  - **Measured with the real free model, trial cards, one run on locked questions:** the 40 old ones 24 → 29 right; 30 new ones, written before the code, 11 → 20. No question became wrong that was right before. No false fact of a card, but **one unconfirmed sentence** of open talk about what a customer keeps after a project passed the guard; the guard was closed for that kind afterwards. Five labels chose a wrong product; the sentence then names that product. Label after 498 ms (median of 53, 208 to 1288), 53 requests used.
  - After that run two repairs (the guard, and words behind a fixed label are ignored): 29 and 22 on the kept answers, no independent number any more.
  - **Weak:** the small model sometimes breaks the form ("I am not sure about that" is said then), labels a need with a neighbouring product, or calls a company question small talk. What the rules answer wrongly stays wrong. **Sofia** does not use it: her open answers come from another, small local model with its own instruction. Tests: `tests.test_brain_topics` (21, stand-in model).
- **Not tried:** the real page with the real server together, a Docker build, the GPU voice (`remote_speech.py`), approved cards (none is approved yet), a person who judges the answers.

## 2026-12-25 — New first page, Sofia's new picture and answers, preview of the custom module (on `main`, joined with the two newer commits `bec5674` and `dc079cb`)
- **What the owner asked for:** no page for a name and a code; a first page built like talking-avatar.dev in our own colours; Sofia talks more naturally, does not repeat herself and looks more real; more avatars in the cards, and the cards can be scrolled; "Create your own avatar" as a complete UI; Nancy described as what she is, a live **voice** call; a test of the whole website.
- **First page** (`src/screens/Home.tsx`, `src/home/`): replaces `SignIn.tsx`. Its order, shapes and spacing follow the reference; texts, pictures, icons and code are our own. The reference shows customer logos, numbers and reviews; we have none, so these places show the tools we use, true facts about the site and our own measurement. The access code is asked for in a small window, and only where the server requires one and a call is started. The server itself still checks the code; the backend was not changed.
- **Sofia** (`public/assets/sofia/v1/`): **215 prerecorded lines picked by fixed rules** (61 before, 27 old recordings removed). She has no language model, so she cannot talk about everything, and she says so. This does **not** count as the live-avatar milestone. New: she waits for the final words before she answers, never says the same line twice in a row, remembers what she told, asks something herself now and then, and opens the custom module too.
- **Her picture:** new hair beside the neck, closed edge of the jaw, one hair colour, calmer skin (`scripts/sofia/hair.mjs`), a room rendered with Blender (`scripts/sofia/room.py`). The still picture is taken from the same engine, so it does not change when the live face takes over. She is a 3D avatar drawn in the browser, not a filmed person.
- **Custom module** (`src/studio/`, `#create`): the UI for photos, name and voice, training, check, approval and a lesson at the smart board. **Scaffolding:** nothing is uploaded, trained or paid; times and costs are the plan's estimates; the results are still pictures with sound of the example Eitan. Every page carries the label "Preview".
- **Avatars in the cards:** Sofia and Nancy can be talked to. Noa and Eitan are marked "In the making"; Riya, Daniel, Meera and Kabir "Planned". Their pictures are private files in `public/local-media/` (git-ignored): **a fresh clone does not have them** (list in `frontend/README.md`); copy the folder by hand.
- **Call room, old faults found by the tests and fixed:** on a desktop an invisible, blurred layer lay over the bar at the bottom, so the time was blurred and "Preview tools" could not be clicked; a button under the mouse looked switched off. The page asks for no name any more, so it sends none; the backend of `dc079cb` then uses its welcome without a name.
- **Evidence (this PC, Intel Iris Xe, headless, simulated microphone):**
  - Final production build in Chrome, all checks passed: `verify-site` (55), `verify-sofia` (53), `verify-studio` (62), `verify-sofia-talk` (14 spoken talks), `verify-flow` (57, simulated call). `verify-sofia-brain` (no browser) passed.
  - Edge, all checks passed too: `verify-sofia` on the final build, the others on builds just before it. The last changes were one figure on the page (0.7 instead of 0.65 s) and the colour behind Sofia's card.
  - Dev server, Chrome: `verify-sofia` 53/53 on the final files; the other tests passed there too, before the last changes of texts.
  - Known weakness, not changed: in the first seconds of a freshly started browser, with two browsers starting at once, the **simulated** camera sometimes failed in the call (Chrome 5 of 12, Edge 1 of 12 starts). The page then shows "No camera found", "busy" or only "Camera off"; in the one case where the test pressed the button again, the camera came. It was not seen in a browser that was already running. A real camera was not tested.
  - Change from the still picture to the live face, filmed 8 times alone and once more after the last change: no dark frame, brightness 103 to 104 of 255. After a reload on a six times slowed CPU the card used to be violet for a moment (150 ms in one film) before the picture came; now it is not.
  - Answer time, 12 simulated questions, face not drawn: median 665 ms (304 to 698 ms); a run before gave 653 ms. The time the browser needs to understand the words comes on top. She stops within 3 ms after the first recognised word.
  - Memory of the whole browser: 338 MB without her live face, 732 to 803 MB with it, 906 to 923 MB after the microphone check, which starts the browser's sound service. No growth over two reloads and three visits to the microphone check.
  - Nancy's real local voice call with a silent microphone: connected, greeted, listened, ended, no page error. No question was asked, so the language model was not called.
  - The merged version on a local server in hosted mode (test code, no internet for the server, simulated silent microphone): the first page opens without a code, all pictures load, Sofia's live face is drawn, a wrong code is refused, the right one opens the microphone check, Nancy welcomes the visitor aloud without a name after 0.9 s, listens, and the call ends. Nancy's portrait is missing on this PC (404 here, 200 on the live site).
- **Live on uavatar-live.ubossai.com since 2026-12-25, 12:45 IST.** The owner asked for it, added the laptop's key to the server and gave the start.
  - Key: the laptop has its own, `uavatar-live-deploy-20261225` (private half in `Documents/UAvatar-private/vps/`). The keys of the other projects were not used. To take it back: hPanel → VPS → Manage → Settings → SSH keys.
  - Bundle: `git -c core.autocrlf=false archive --format=tar.gz -o uavatar-live-src-20261225.tgz main AGENTS.md .dockerignore backend frontend deploy` at `935c838`: 433 files, 31,066,110 bytes, sha256 `1097558d30a0652b…`, Linux line endings, 0 private or environment files. On the laptop the `tar` command of `DEPLOY.md` would also pack `backend/.venv`. The steps are kept as a script on the laptop: `Documents/UAvatar-private/deploy/deploy.sh`.
  - The pictures and sounds of `public/local-media/` (85 files) are now in `/srv/uavatar-live/private/media/`. Anyone can open them without a code, like Nancy's portrait.
  - Build 2 min 9 s, no error. In the new image `test_caller_identity`, `test_sales_router`, `test_sales_pilot_local`, `test_hosted`, `test_sales` and `sales_eval` pass. Trial beside the live site: answers after about 12 s, 1020 MiB of 3 GiB, 0 errors in the log.
  - Swap: 0 active calls before it. Started 12:45:21 IST, answered again 12:45:33 IST, so the site was down for 12 s. Image `sha256:891a51fd5d2b…`. The speech cache was full after 173 s; until then the app used all 4 cores, afterwards 1 %.
  - Checked on the public address: `verify-site` 55/55, `verify-sofia` 53/53, and a visitor's walk with 16 checks (all pictures, her live face after 8.3 s, her first words, the window for the code, the credits page, phone size, nothing missing, no errors). `verify-site` now answers the question for an access code itself, so it also runs on a site with a code.
  - The access code was not typed, so **no call with Nancy was made on the live site** after the deploy.
  - **Backups on this server do not last by themselves:** a nightly job (00:35 UTC) deletes every image that has no container and is older than a day. The backup tags of 22 and 23 December named below are gone; their code folders `app.prev-…` are still there. This time a stopped container keeps the old image. When it is no longer needed: `docker rm uavatar-live-backup-20261225-071241`.
  - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261225-071241 uavatar-live:local && mv app app.failed && mv app.prev-20261225-071241 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`.
- **GitHub checks:** none are set up for this repository (0 workflows), so the push of `935c838` had nothing to pass or fail.
- **Not tested:** a real microphone, voice and loudspeaker; a real phone; Safari and Firefox; a call with Nancy on the live site; an answer of Nancy to a real question in this version.
- **Licences:** the face needs a credit (CC BY 4.0). It is no longer in Sofia's card; the footer of the first page and the avatar page link to "Credits and licences" (`credits.html`). The name of the project behind the face appears only there, in the licence files and in the header of the viewer, where the licences demand it.
- **One branch on GitHub (owner, 2026-12-25):** only `main`. `education/nancy-chalkboard` (`a2a4344`) and `merge/desktop-local-work` (`4a2cb81`) had no commit that `main` lacks and were removed. The owner works from the laptop and the desktop, one at a time: `git pull` before the work, commit and `git push` after it.
- **For the owner to decide:** a real live **video** call with Nancy (needs a rented GPU, see Phase 3 below); an access code or `ACCESS_OPEN=1` on the hosted server now that the page for the code is gone.
- No GPU and no paid service was started; the deploy used the owner's own server. No npm package was added.

## 2026-12-25 — Sofia, a talking AI avatar on the home page (branch `sofia-home-avatar`, local only)
- **Input:** `sofia-kit.zip` from the owner, unpacked outside the repo. Its patch was made on commit `dc079cb`, which is not in this clone; it applied to the local files without conflicts.
- **What it is:** Sofia stands in the hero picture frame of `SignIn.tsx`, where Nancy's photo was. Her face is drawn live in the visitor's browser (WebGL2). Her voice is **61 prerecorded lines picked by fixed rules**, not a language model. This does **not** count as the live-avatar milestone.
- **Changed:** `App.tsx`, `SignIn.tsx`, `.gitignore`. **New:** `frontend/src/sofia/`, `frontend/public/assets/sofia/v1/` (about 25 MB; the owner allowed these files in Git), `frontend/scripts/verify-sofia.mjs`, `frontend/scripts/sofia/`. No change to the backend, `education/`, `deploy/`, environment files or npm packages.
- **Fixes to the kit:**
  - `sofia.js`, `engine.ts`, `Sofia.tsx`: after a visit to the microphone check or a call, her face could not be drawn again on the home page until a reload, because the viewer gives up the canvas's drawing context. She now gets a new canvas.
  - `sofia.css`: on phones her bar covered "Continue to preview" and "Start a call" during a talk, at every scroll position. The page now has extra room at the bottom while the bar is open.
  - `verify-sofia.mjs`: Chrome's fake microphone beeps every 500 ms. With echo cancelling (Chrome 158, Windows) this looked like a visitor who never stops talking, and 4 of the 19 checks failed. The test now uses a silent recording. Two checks were added for the two fixes above; both fail on the build without the fixes.
- **Evidence (this PC, headless, Intel Iris Xe):**
  - `npm run build` passes before and after.
  - `verify-sofia.mjs`: 21/21 on the dev server and 21/21 on the production preview.
  - Simulated visitor (noise as the voice, a stand-in for speech recognition; scripts not in the repo): the spoken talk 18/18 in Chrome and 18/18 in Edge; access code, mute, End and the way back after a simulated Nancy call 13/13; coming back during a slow download 8/8. Her voice was silent 70 to 80 ms after the first simulated words.
  - Home page before and after at 7 sizes (360x640 to 1440x900): 0 pixels differ outside the picture frame. Microphone check: 0 pixels. Avatar page: the same elements, positions and styles.
  - `npm run verify` gives the same result before and after: 18 checks pass, "captions control disabled + labelled" fails, then a click timeout in the call screen (`verify-flow.mjs:119`). This is an old problem and was not touched.
- **Licences:** the texts in `licences/` are identical to those of the project the face comes from (code Apache-2.0, face CC BY 4.0). `openavatar-behaviour.js` is identical to upstream; `openavatar-viewer.js` differs only by the documented background picture. The "Credits" link must stay.
- **Known limits:**
  - Speech recognition is the browser's own service. Chrome sends the visitor's voice to Google for it, so it needs the internet. The page itself contacted only its own server in the tests.
  - During a talk the label in the frame shows "Listening" or "Speaking" instead of "AI avatar". On phones the small round picture has neither the label nor the "Credits" link until a talk is open; then "Credits" is in the bar.
  - The home page no longer loads Nancy's photo (2 MB) in advance, so on a slow connection it appears a moment later on the avatar page.
  - On narrow phones (390 px and less) the hint "Or type here" in her bar is cut off.
- **Not tested:** a real microphone, voice or loudspeaker; a real phone; Safari and Firefox; a hosted server; a real call with Nancy (only the simulated preview call).
- **Next:** the owner tests with a real microphone in Chrome. Nothing was pushed or deployed; no cloud, GPU or paid service was used.

## Full dataset ingest (2026-12-22, owner decision: all 55 sources = yes; CPU only, $0 GPU)

- **Owner decision.** Every dataset source is now `automatic_training_ingest = yes`, and the owner states full consent. This is not independently verified.
  - The original ZIP is unchanged; the dataset author's own "no" assessment stays as evidence.
  - The override is recorded in private `sales-kb-index/INGEST_DECISION.json` and `v1_source_inventory_OWNER_YES.csv`.
- **Local index.** File: `sales-kb-index/sales_full.sqlite` (360 MB, FTS5). It is copied to `%LOCALAPPDATA%/UAvatarLivePhase2/sales-kb-{pdf,full}.sqlite`, where `start-nancy-sales.ps1` expects it. Contents:
  - 27 PDFs (1,072 pages)
  - DS01: 100,000 rows; DS02: 44,884 rows
  - 111 other dataset text files (4,655 chunks)
  - 105 media transcripts
  - Spot checks: price objection → DS08 p15; voicemail → DS05 p17.
- **Local transcription.** Tool: `tests/transcribe_sales_media.py` (faster-whisper small.en, CPU, 24 min).
  - 167 media files: 115 with speech (201 min of audio), 52 silent, 0 errors.
  - Raw transcripts stay private. Nothing was sent to a provider.
- **What Nancy learned.** `sales_coaching.COACHING_BRIEF` holds original coaching notes distilled from DS04–DS25, with page evidence in code comments. It is added to the prompt on coaching turns only (rollback: `SALES_COACHING_BRIEF=0`).
- **Coaching routing fixes**, found by the new coaching dev set E:
  - "so they don't hang up on me" ended the call. The close rule now needs the visitor's own intent.
  - Advice about the visitor's own buyer ("prospect says it's too expensive", "client wants a discount") got fixed pricing answers. It now goes to guarded coaching. Meeting signals and any mention of us or our products keep the fixed answers. Unit-tested both ways.
  - "What questions should I ask in a discovery call?" got the where-to-start card.
- **Set E** (8 coaching questions; a DEV set written by the same agent, not blind): baseline, brief, then fixed.
  - Fixed run: E01–E07 gave short tips consistent with the notes (cold-call opener, a question before answering a price objection, trading rather than giving).
  - E08 was not run: Groq returned 429.
  - Earlier holdout turns now routed as coaching: A16, B08, B09, B16, C03, all prospect-coaching cases.
- **Speaking pace.** Measured with `tests/speech_rate_reference.py` (word-level speech runs):
  - 17 dataset calls: median **190 wpm** (IQR 158–228, 750 runs).
  - Nancy's Kokoro track: **195 wpm**, but from only 4 runs, so a small sample.
  - Same pace, so the voice rate is unchanged.
- **Groq.** The free key's org allows only **100 requests per day** for gpt-oss-20b. The limit was hit about 09:58 UTC; the runner reports it as "empty provider reply".
- **Not done:**
  - No reply-model fine-tune (the free Groq plan has none). A local router fine-tune was done later the same day: see below.
  - Gestures not learned: the videos are now allowed by the owner, but this needs a GPU and a renderer that accepts motion controls; 52 clips are also silent.
- **Tests:** 24 modules pass; offline eval 0 flagged.
- **Owner question: local Ollama fine-tune** (answered: "qwen use karo", see the router fine-tune below).
  - Ollama only runs models; the training would happen elsewhere (for example Unsloth or Hugging Face PEFT), then the adapter is loaded into Ollama.
  - On the RTX 3050 (8 GB, shared with the education session), only small models fit for LoRA.
  - Proposed order: first a latency test of a local model without fine-tuning, then a router-only fine-tune. The owner said go; the latency test result is below.
- **Local model speed test** (RTX 3050, owner go 2026-12-22; `benchmark/local_llm/ollama_speed.py`, private result `local-llm-bench/speed-*.json`):
  - The education session was not on the GPU. Unreal Editor was using it (about 76% load, about 4 GB VRAM), so these numbers are pessimistic.
  - Models already installed in Ollama; no download. Each fit 100% in VRAM and was unloaded afterwards.
  - Router: the real router prompt on the 28 turns of holdout D. Reply: the real sales prompt plus the coaching notes on E01–E04.
  - **llama3.2:3b** (Llama 3.2 Community License): router 0.54 s, JSON valid 23/28, agrees with Groq on 7/15. Reply first token 0.07 s, total 1.1 s, 36 tok/s.
  - **qwen3.5:4b** (Apache-2.0): router 1.04 s, JSON valid 28/28, agrees 10/15. Reply first token 0.60 s, total 2.4 s, 27 tok/s.
  - **gemma3:4b** (Gemma Terms of Use): router 1.19 s, JSON valid 27/28, agrees 5/15. Reply first token 0.24 s, total 2.0 s, 27 tok/s.
  - Quality without fine-tune is not good enough to replace Groq. Answers took the wrong role (pitching instead of coaching), drifted off topic, or used wrong emotion-tag formats.
  - Speed is usable but slower than the Groq path. Best candidate for a router fine-tune: qwen3.5:4b (Apache-2.0).
- **Local router fine-tune** (owner go "qwen use karo" and "baat karne ki latency kam honi chahiye", 2026-12-22; RTX 3050, $0):
  - Model: `Qwen/Qwen3.5-0.8B` (Apache-2.0). LoRA r16 on the language layers plus a linear head over the 30 route/card labels (`benchmark/local_llm/router_cls.py`). One forward pass per turn, no token generation, always a valid label.
  - Weights, adapter and venv stay in `%LOCALAPPDATA%/UAvatarLivePhase2/router-ft/`. They are never committed.
  - Data: 878 original authored utterances (`backend/tests/router_train_data.py`): 791 train, 87 dev. Any example within word-Jaccard 0.8 of a holdout A–E turn is dropped (1 was dropped). Training took 3.8 min and 1.86 GB VRAM.
  - Test: the sealed gold set `router_gold_ABCD.json` (132 turns, sealed before any model ran), through the production `classify()` over HTTP:

    | Router | Exact | Same spoken answer | Median latency |
    | --- | --- | --- | --- |
    | Fine-tuned Qwen3.5-0.8B, local | 78.0% | 83.3% | 93 ms |
    | qwen3.5:4b in Ollama, no fine-tune, full prompt | 72.7% | 77.3% | 1,048 ms |
    | Groq gpt-oss-20b | 85.4% route kind only (recorded holdout runs, 96 turns) | not recorded | 472 ms (8 live calls today) |

  - Confidence:
    - At confidence 0.9 or higher, the local router answers 81% of gold turns at 86.9% exact. The other turns go to the Groq router.
    - The 0.9 cut was chosen after seeing the gold results, so 86.9% is slightly optimistic.
  - Main local errors: "unsupported" questions sent to a card, action or price route. `decide()` safety nets catch some of these.
  - Tried first: a QLoRA of Qwen3.5-4B as a JSON generator. It was too slow on the shared 3050: no 10 steps in about 7 min, and VRAM spilled to RAM. It was stopped and its 9.3 GB base weights were deleted.
  - Ollama on Windows cannot import a fine-tuned Qwen3.5, because its safetensors import needs MLX. So `router_cls.py serve` speaks the same `/api/chat` protocol on 127.0.0.1:11500.
  - Wiring:
    - `SALES_ROUTER_PROVIDER=local` uses `classify_local_first`: the local router first, then the Groq router if the local one is empty, unsure (below 0.9) or down.
    - `start-nancy-sales.ps1` starts the router server (`-NoLocalRouter` skips it). The code default stays `groq`.
  - Effect: about 0.38 s less per routed turn (93 ms vs 472 ms median), and no Groq request on about 81% of routed turns.
  - Not yet measured: a full live call with the local router. Replies still need Groq quota.
  - Tests: 24 modules pass, including the new `LocalRouter` test. Offline eval: 24 cases, 0 flagged.
- **Speech on the local GPU** (owner: "latency aur kam karo", 2026-12-22; RTX 3050 with Unreal Editor running; $0):
  - Engines:
    - Whisper base.en runs on CTranslate2 CUDA (float16).
    - Kokoro runs on ONNX Runtime GPU 1.22 (the CUDA 12 build). It is installed in the private folder `%LOCALAPPDATA%/UAvatarLivePhase2/speech-gpu`, which only the launcher puts first on `PYTHONPATH`. The system `onnxruntime` is untouched.
    - onnxruntime-gpu 1.31.1 was tried first. It is built for CUDA 13 and silently fell back to CPU.
  - Engine times (same text, median of 3):

    | Engine | CPU | GPU |
    | --- | --- | --- |
    | Whisper, 6 s of speech | 549 ms | 90 ms |
    | Kokoro, three lines | 659 / 783 / 2,215 ms | 203 / 157 / 412 ms |

    The first call on a new sentence length took 104–404 ms on the GPU (no cuDNN search spikes).
  - Fixture call (`tests.fixture_call`: real VAD, Whisper and Kokoro, fixture LLM): speech end to first audible went from 1,781–1,859 ms on CPU to 907–1,256 ms on GPU. Both runs PASS.
  - VRAM: the two speech engines use 0.76 GB.
  - Fallback: if CUDA fails, Whisper and Kokoro use the CPU (Kokoro's fallback was checked). `-CpuSpeech` forces the CPU.
  - The launcher now uses `python` from PATH when `backend/.venv` is missing, as it is on this PC.
  - Unchanged:
    - The 600 ms endpoint wait (by design).
    - The Groq first token for generated replies (0.50–0.65 s in earlier measurements).
  - Not measured yet: a real call with Groq replies, GPU speech and the local router together.
- **Site deploy request** (owner: "ab isko uavatar-live.ubossai.com pe bhi live kar do", 2026-12-22):
  - Finding: production (`uavatar-live-web-1`, image built 2026-12-11) runs the generic hosted Nancy. The Sales pipeline (cards, router, coaching) was local-only by design: it needs `DEPLOY_MODE=local` and loopback.
  - Code changes:
    - New hosted provider `LLM_PROVIDER=groq-sales`. `validate_hosted_sales` requires `DEPLOY_MODE=hosted`, `SALES_NANCY=1`, a Groq key and the official Groq URL.
    - `Settings.sales_pipeline` replaces the 12 `groq-sales-local` checks in `conversation.py`. Server validation and prewarm also include `groq-sales`.
    - `deploy/hostinger/compose.yml` sets `SALES_NANCY=1` and `LLM_PROVIDER=groq-sales`.
  - On the site:
    - Speech stays on the VPS CPU.
    - The router uses the production Groq key, which is a different key from this PC's.
    - The private sales index is not uploaded, so "find the sales notes" lookups return nothing there.
    - The v4 cards are still `owner_review_pending`.
  - Fix: `validate_local_settings` refused `WHISPER_DEVICE=cuda`, so the GPU-speech launcher would have stopped Local Sales. GPU speech is now allowed for `groq-sales-local` only; the no-network rehearsal stays on CPU.
  - Production, checked read-only: healthy, 0 active calls, public URL returns 200. Production keeps its own Groq key and `.env` (`UAV_BIND_IP=172.16.1.1`).
  - **Deployed 2026-12-22, 17:39 IST** (owner approved the upload/build command, then "ab check karo aur live kar do"):
    - Bundle `uavatar-live-src-20261222.tgz` (354,560 bytes, sha256 `76048aa26c364bfc…`). It holds code only: 0 env, sqlite, weights or private files.
    - Backup: `/srv/uavatar-live/backup-20261222-120420/app`, image tag `uavatar-live:backup-20261222-120420`, and the old app folder `app.prev-20261222-120420`.
    - Candidate image checks:
      - In-container tests: `test_sales_router` OK, `test_sales_pilot_local` OK, `sales_eval` 24 cases with 0 flagged.
      - Side-by-side run on 127.0.0.1:8796 with the production env: health ok, "Sales Nancy instructions ON", models loaded in 141 s on 2 CPUs.
    - Swap: 0 active calls before it. The new container started at 17:39:28 IST and was ready at 17:40:53 IST (models loaded in 84.6 s), so the site was down for about 1.5 min.
    - After the swap:
      - Health ok and the public `/api/health` returns 200.
      - Access codes are still required.
      - Container env: `LLM_PROVIDER=groq-sales`, `SALES_NANCY=1`, `DEPLOY_MODE=hosted`. The binding is still 172.16.1.1:8795.
      - Staging and Avtar were not touched.
    - Not yet checked: a real voice call on the site with an access code.
    - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261222-120420 uavatar-live:local && mv app app.failed && mv app.prev-20261222-120420 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`.
- **Voice call check on the site (2026-12-22, owner: "kya live hone ke baad voice call kam kar rhi hai?")**
  - The owner's two real calls (17:49 and 17:50 IST) got no reply from Nancy:
    - Call 1: five prepared replies were dropped because the mic never stayed quiet for 600 ms.
    - Call 2: three turns reached the endpoint, but each time new "speech" began about 0.2 s later and cancelled the reply.
    - Whisper confidence was low (avg logprob -0.93 and -0.63). This points to background sound, not a pipeline fault.
  - Clean synthetic Sales call on the production image: all checks pass and there are 0 errors. Interruptions stop in 202 ms, and speech end → first audio sent takes 725–1,754 ms.
    - It ran in a separate test container with the production env and test-only open access. It made a few Groq requests on the production key.
- **Noise and echo filter (owner: "noise na pakre … jo user usse baat kar rha hai sirf whi pakre … noise aur echo ko avoid karna chahiye")**
  - Level gate in `vad.py`. It is on by default; `VAD_LEVEL_GATE=0` turns it off.
    - Noise floor: the median level of recent windows the model calls non-speech. Speech must start 10 dB above it, or 14 dB while Nancy thinks or talks.
    - Caller level: learned from clean lines (good Whisper confidence, at least 600 ms voiced, not started near Nancy's voice).
      - A new start must come within 15 dB of that level, or within 10 dB for a barge-in.
      - At least 3 windows of the run must reach that level.
    - Inside speech, a window counts as silence after a 256 ms grace if it is more than 12 dB below the caller or within 4 dB of the floor. Quieter voices no longer hold the turn open.
  - Echo check in `conversation.py`: Nancy ignores a line if it starts while she is audible (or within 1.5 s) and repeats her last words (at least 3 words, and 75% or more of its word pairs).
  - Tests:
    - 68 unit checks pass (13 new), and all 24 test modules pass.
    - Offline fixture call (`--llm fixture`): PASS, with barge-in stop in 182 ms.
  - Synthetic mix (scaffolding: Kokoro voices, not a real room). The caller is at -22 dBFS; two other voices talk the whole time, plus Nancy's echo.

    | Case | Filter off | Filter on |
    |---|---|---|
    | Other voices 15–20 dB quieter | No endpoint after either caller line, so Nancy never answers | Endpoint after both lines |
    | Other voices 25 dB quieter | Endpoint after 1 of 2 lines | Both lines |
    | Other voices 10 dB quieter | No endpoint | 1 of 2 lines |
    | Nancy's echo 15–25 dB quieter, while she talks | 1 false barge-in in each case | 0 |
    | Nancy's echo 10 dB quieter | 1 | 1 (the echo check then ignores the text) |
    | Clean audio | 2 starts, 2 endpoints | Same |

  - Limits:
    - A voice only 10–15 dB quieter than the caller (someone sitting next to them) can still start turns: 3 extra starts in the mix.
    - Before the caller's first clean line there is no learned level, so a background voice can open the first turn: 1 extra start in the mix.
    - A headset is the reliable fix for both.
  - **Deployed 2026-12-22, 18:17 IST** (owner approved the upload/build command, then "continue and finish the work"):
    - Bundle `uavatar-live-src-20261222.tgz`: 357,095 bytes, sha256 `a2a925b808a5baf5…`. Code only; it holds 0 env, sqlite, weight or private files.
    - Backup: folder `/srv/uavatar-live/backup-20261222-124341/app`, image tag `uavatar-live:backup-20261222-124341`, and the old app folder `app.prev-20261222-124341`.
    - Checks on the new image before the swap:
      - 13 level-gate checks pass.
      - `test_sales_router` OK and `test_sales_pilot_local` OK; `sales_eval` has 24 cases with 0 flagged.
      - Side-by-side start with the production env: health ok, Sales Nancy ON, models loaded in 132.7 s.
    - Not run on the new image: the full synthetic Sales call. Auto mode blocked its open-access test container. The offline fixture call passed locally.
    - Swap: there were 0 active calls before it. The site went down for about 1.2 min: it started at 18:17:46 IST and was ready at 18:18:56 IST (models loaded in 69.5 s).
    - After the swap:
      - Health is ok, and the public `/api/health` returns 200.
      - Access codes are still required.
      - Env: `LLM_PROVIDER=groq-sales`, `SALES_NANCY=1`, `DEPLOY_MODE=hosted`. The binding is still 172.16.1.1:8795.
      - The level gate is on in the running container.
      - Staging and Avtar were not touched.
    - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261222-124341 uavatar-live:local && mv app app.failed && mv app.prev-20261222-124341 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`.
    - A quick off switch without the old image: add `VAD_LEVEL_GATE: "0"` to the compose env and run `docker compose -p uavatar-live up -d`.
  - Planned deploy steps:
    1. Back up the app (`backup-<ts>` folder plus image tag).
    2. Build `uavatar-live:candidate`.
    3. Run the in-container tests and a side-by-side health check on 127.0.0.1:8796.
    4. Swap only when there are 0 active calls.
  - Rollback: retag the backup image and run `docker compose -p uavatar-live up -d`.
  - Tests: 24 modules pass, including the new `HostedSales` test. Offline eval: 0 flagged.

- **Warm greeting, warmer tone, second-opinion speech recognition (2026-12-23, owner: "voice capture mein galat kar rhi hai, greet bhi nhi kar rhi … welcoming aur warming bhi hona chahiye … live bhi kardo")**
  - Findings from the site logs (metrics only, no transcripts):
    - The noise filter was not cutting audio. Call 22 Dec 18:20 IST, turn 2: a 1.62 s line at -22.2 dB got Whisper base.en confidence -1.195, a 4.2 s temperature fallback, and the "didn't catch that" reply.
    - No greeting on the site: the opening line needed a caller name, and the hosted page sends none. The persona also told the model not to greet and to skip praise.
    - Cold start: the first reply on 23 Dec 09:35 IST took 10.0 s after hours idle (STT 1.8 s, first TTS 6.6 s).
  - Changes:
    - `speech.py`: base.en stays the fast path, greedy only. A line below -0.40 confidence (or repetitive, or non-Latin) is heard again by small.en, with the module names in its prompt. The more confident answer is used, unless the second answer only repeats the prompt. Metrics record `stt_second_pass`.
    - No second model (local PC): behaviour unchanged.
    - Dockerfile: adds `Systran/faster-whisper-small.en` (MIT) with pinned sha256 values. `WHISPER_ESCALATE_MODEL_DIR=/models/whisper/small.en`.
    - Greeting: every Sales call now opens with "Hello, and welcome! I'm Nancy, UBOSS's AI sales avatar. How can I help you today?" (or "Hi <name>, and welcome! …"). Reconnected calls are not greeted again.
    - Local small talk (no LLM, prewarmed audio) for a greeting, "how are you", thanks or "nice to meet you" on its own. Anything with a question goes on to the grounded path.
    - Persona: be warm and welcoming, greet back, introduce yourself once, brief friendly touches. The grounding rules are unchanged. After the welcome, the system note says not to introduce again.
    - Warmer fixed lines with the same meaning. For example, goodbye is now "Thank you so much for your time today. Have a wonderful day. Goodbye!", and declining a meeting is "No problem at all, we'll skip the meeting." Still no re-offer and no new claims.
    - `server.py`: the speech models are re-run every 180 s while no call is active (`SPEECH_KEEP_WARM_S`, 0 = off).
  - Evidence (speech numbers are synthetic Kokoro voices, so this is scaffolding evidence, not real callers):
    - VPS CPU, 4 threads: base.en 0.44–0.71 s median, small.en 1.3–1.6 s. A line that gets the second pass takes about 1.8–2.0 s, against 4.2 s for the old fallback.
    - Light noise, 7 lines: base.en WER 13.3% (module names); small.en with the module prompt 2.7%.
    - Very heavy noise: all models fail (52–64%).
  - Tests:
    - All backend test modules pass locally, plus the offline fixture call.
    - New: 4 second-pass checks (72 unit checks in total) and a test for the welcome without a name plus warm small talk.
    - In the candidate image: identity, router, pilot, hosted and level-gate/second-pass checks pass, and `sales_eval` has 24 cases with 0 flagged.
  - Deployed 2026-12-23:
    - Bundle: 361,256 bytes, sha256 `1da89deb7a3119df…`, 0 secret/private files.
    - Backup: `uavatar-live:backup-20261223-043503` and `app.prev-20261223-043503`.
    - Side-by-side candidate: health ok, 1.23 GiB of 3 GiB memory.
    - Swap: 0 active calls before it. Started 10:11:13 IST, healthy at 10:12:36 IST. Image `sha256:c4f89b2b95c7…`.
    - After the swap: public `/api/health` returns 200. Both Whisper model dirs are set and there are no errors in the logs. Access codes are still required.
  - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261223-043503 uavatar-live:local && mv app app.failed && mv app.prev-20261223-043503 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`.
  - Not done: a real call on the site after the change, which only the owner can make with an access code.
  - Next: the owner calls once. Check the welcome, then say "hi, how are you". The `stt_second_pass` metrics then show how often the second model is used for a real voice.

- **The welcome is shown but never heard (2026-12-23, owner: "Nancy ka response start mein hi dikh rha tha transcript mein ki Thanks for stopping by … but Nancy se wo bola nhi tha")**
  - Cause (likely): the welcome is one sound chunk, and its full caption shows when that chunk is sent. Any sound at call start used to cancel it within a fraction of a second: the caller's "hello", a noise, or an echo canceller that has not settled yet. The browser then stopped the audio, but the caption stayed. In the 10:49 IST site call the welcome was recorded as cancelled by a barge-in. The call the owner describes has no logs: they were removed when the container was replaced.
  - Fix:
    - Server (`conversation.py`): sound alone no longer cuts off the welcome, from its first moment, even while it is still being prepared.
      - Greetings or backchannels said over it ("Hello?", "Hi Nancy", "Can you hear me?", "mm-hmm") are ignored, and so is noise or Nancy's own echo. The welcome already answers them.
      - Real words over it ("I want to know about UCXO") are answered right after the welcome ends (metric `words_over_welcome`).
    - Browser (`voiceSession.ts`): a reply cut off before 0.4 s of its audio played is removed from the caption, so the screen never shows a line Nancy did not say.
    - Speech cache: the welcome and small-talk lines are synthesized first, because the cache is still filling right after a deploy.
  - Test fix: the barge-in tests now give every simulated sound its own audio. Before, each endpoint emptied the buffer, so later sounds were empty and were ignored as noise instead of being checked as words.
  - Evidence (offline): new test `test_welcome_is_not_cut_off_and_words_over_it_are_answered_after` passed in 3 out of 3 runs. All backend test modules pass, and `npm run typecheck` passes.
  - Caller's name on the site (owner, 2026-12-23: "jab user apna naam daal ke andar jata hai toh nancy uska naam automatically le sakti hai na?"):
    - Before, the browser sent the sign-in name only to a loopback (local PC) call, a cautious default from 2026-12-21. So on the site Nancy used a nameless welcome ("Hello! Thanks for stopping by…").
    - Now every voice call sends it, and the welcome is "Hi <name>, and welcome! I'm Nancy…". "What's my name?" is answered locally.
    - Unchanged safeguards, covered by `test_greet_once_and_recall_without_llm_or_history_leak`:
      - the name is never put in the history or in a model prompt (Groq);
      - it is not logged and not saved for reconnects;
      - a call without a name keeps the nameless welcome.
  - Deploy:
    - The first build (backup tag `uavatar-live:backup-20261223-070229`, BUILD_EXIT 0, candidate tests pass) was replaced before any swap by one that also has the name change.
    - Final build: bundle 381,811 bytes, sha256 `3ee6dee73600bd15…`, 0 secret or private files. Backup tag `uavatar-live:backup-20261223-070546`. Build started 12:35 IST.
    - BUILD_EXIT 0, and the candidate tests pass: identity, router, pilot, hosted, `test_sales` (227), `sales_eval` (24 cases, 0 flagged), plus the level-gate and second-pass checks.
    - Swap: the candidate was healthy within the check (1018 MiB of 3 GiB, 0 log errors), with 0 active calls. Started 12:37:27 IST, healthy at 12:37:34 IST, so the site was down for 7 s. Image `sha256:7c05ae0d2d0b…`. `SALES_VARIATION=1`, small.en and `groq-sales` are set. Bound to 172.16.1.1:8795, 0 log errors, public health 200.
  - Sign-in text corrected, found while opening the live link for a test. It still said "Your first name stays in this browser tab" and "Used only to greet you on screen", which was no longer true. It now says: "Used only to greet you, on screen and by voice in the call. Not saved."
    - Rebuild: bundle 381,759 bytes, sha256 `91ac7dc062171257…`, 0 secret or private files. Backup tag `uavatar-live:backup-20261223-070841`. BUILD_EXIT 0, and the same candidate tests pass.
    - Swap: started 12:41:12 IST, healthy at 12:41:19 IST (7 s down). Image `sha256:1fd3f8063768…`, 0 log errors, public health 200. The new text was checked on the live page.
  - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261223-070841 uavatar-live:local && mv app app.failed && mv app.prev-20261223-070841 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`
  - Not done: a test call on the live link. The site needs the access code, and Claude does not type access codes or passwords, so the owner enters it.

- **Natural turn-taking, faster generated replies, caller memory and an end-of-call summary (2026-12-23)**
  - Owner requests: "sare improvements pe kaam karna start karo"; "gpu kharch mat karna"; "nancy sirf english mein hi communicate karni chahiye".
  - No GPU was used; all of this runs on CPU. The Hinglish idea was dropped: Nancy stays English-only.
  - Turn-taking (`conversation.py`, Sales voice calls only):
    - While Nancy is audibly speaking, a caller sound no longer stops her at once. She stops in two cases:
      - the caller keeps talking for 0.6 s from onset (`BARGE_CONFIRM_S`);
      - a shorter sound transcribes to words ("Stop", "Wait, what?").
    - She keeps talking over "mm-hmm", "yeah", "okay", a cough, noise or her own echo. The `barge_ignored` metric counts these.
    - "Yes" or "no" right after her own question counts as an answer, not as a backchannel.
    - Barge-in while she is thinking, and in video mode, is unchanged: immediate, with the merge.
    - Unfinished lines ("I want to know about…", or ending in and/but/the/um, a comma or "..."): she waits 0.8 s more (`UNFINISHED_HOLD_S`, metric `unfinished_hold_s`). If the caller goes on, both parts become one turn.
  - Generated (Groq) replies are now synthesized sentence by sentence (`split_sentences=True`), so the first sentence plays while the rest is being made. Local replies keep whole-line, prewarmed speech. Not yet measured on the site.
  - Caller memory (`sales_flow.note_caller`). When the caller states a problem or their kind of business, Nancy remembers it for the rest of the call:
    - A problem ("our approvals are really slow", "paperwork is a mess"): "That sounds frustrating.", then the matching module card and an offer to go deeper.
    - A kind of business (whitelist only, e.g. "we're a hospital"): "Thanks for sharing! For your hospital, which workflow takes the most time: approvals, documents, forms or records?"
    - Later, "Which one should I buy?": "Since you mentioned approvals, I'd start with UCXO. Its UApprove module is the place to look."
    - Only the caller's own words are echoed back, and questions are not remembered. Nancy makes no industry-fit claim: "Is it good for hospitals?" still gets the honest "no verified customers" line.
  - End-of-call screen (`CallRoom.tsx`), Sales calls only:
    - "Topics" lists the reviewed source pages cited during the call.
    - A "Contact the UBOSS team" link opens the public contact page.
    - Nothing is collected or sent.
  - `docs/OWNER_FACTS_NEEDED.md` asks the owner for three things:
    - a review of the 10 live cards;
    - approved facts for the 10 topics Nancy declines today: pricing, trial, integrations, security, deployment, implementation, customers, support, contracts and module details;
    - the privacy decisions needed before a call may collect contact details.
  - Evidence (offline):
    - New tests:
      - `test_backchannel_or_cough_does_not_cut_nancy_off` and `test_words_or_long_speech_still_stop_nancy` (continuity);
      - `test_caller_needs_are_remembered_and_used` (identity).
    - Two pick expectations were updated: module picks now end with an offer to go deeper.
    - All backend test modules pass, and the new tests passed in 3 out of 3 reruns. `npm run typecheck` passes.
    - The fixture call does not use the Sales pipeline, so none of these paths run in it. It showed the known turn-3 timeout in 2 of 6 runs, as before this change; the other 4 passed.
  - Deploy: bundle 380,325 bytes, sha256 `066b50047f5840db…`, 0 secret or private files. Backup tag `uavatar-live:backup-20261223-063144`. Build started 12:01 IST.
    - Candidate built (BUILD_EXIT 0). Candidate tests pass: identity, router, pilot, hosted and `test_sales` (227), plus the level-gate and second-pass checks. `sales_eval`: 24 cases, 0 flagged.
    - The owner approved the swap. Its safety check then stopped it before any change: the side-by-side candidate (`--cpus 2`) was not healthy within the 6-minute check. The live site was not touched; public health stayed 200.
    - Likely cause: at startup the server synthesizes about 200 phrases for the speech cache before it serves. On the site (4 CPUs) that took 3 min 22 s at the 11:28 deploy, and the site is down for that time during every swap. With 2 CPUs it can pass 6 minutes.
    - Fix: on the hosted site the speech cache now fills in a background thread (`PilotSpeechCache(background=True)`), so the server serves at once. A phrase that is not cached yet is synthesized on demand. A log line reports when the cache is full. Local runs are unchanged. New test: `test_hosted_prewarm_does_not_block_startup`.
    - The check confirmed the cause: the old candidate on 2 CPUs logged "models loaded in 432.7s" and became healthy after 435 s, with no crash and no errors.
    - Rebuild with the fix: bundle 380,800 bytes, sha256 `07693e3550b5c0ff…`, 0 secret or private files. Backup tag `uavatar-live:backup-20261223-065300`. BUILD_EXIT 0. The same candidate tests pass. The full local backend suite passes.
    - Swap (owner-approved command): the candidate was healthy within the check (964 MiB of 3 GiB, 0 log errors). 0 active calls. Started 12:24:51 IST, healthy at 12:25:08 IST, so the site was down for 17 s (3 min 22 s at the 11:28 deploy). Image `sha256:6ed67a82abdd…`.
    - After the swap: `SALES_VARIATION=1`, small.en second pass and `groq-sales` are set. Bound to 172.16.1.1:8795, 0 errors in the logs, public `/api/health` returns 200.
  - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261223-065300 uavatar-live:local && mv app app.failed && mv app.prev-20261223-065300 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`
  - Not done: a real call on the site with these changes, which only the owner can make with an access code. Barge-in behaviour on a real voice and the first-audio time of generated replies are not measured yet.
  - Next: the owner calls once and tries three things: saying "mm-hmm" while Nancy talks, saying "Stop" while she talks, and "Our approvals are slow" followed by "Which one should I buy?". The metrics then show `barge_ignored`, `unfinished_hold_s` and first-audio times.

- **Salesperson-style answers to everyday sales questions (2026-12-23, owner: "Is there any product that you can sell to me? … usne kaha Would you like to know about UCXO? … kahna chahiye tha We have one product named as UCXO … responses ko aur behtar bana do")**
  - Cause: no local rule matched product requests such as "What can you sell me?", "What products do you have?", "Who are you?", "How can UCXO help?" or "I want to buy it". They went to the Groq writer, and the guard dropped every sentence that named a product. What was left was a bare question, or "Sorry, I don't have a verified answer about that feature."
  - Change: `sales_flow._sales_turn` answers these turns locally, with no LLM call. Product facts are reviewed card text, shortened or combined; the openers and questions add no claim.
    - Products ("any product you can sell me", "what do you sell/offer", "your products") → "Yes, absolutely! UBOSS has three offerings: UCXO for business workflows, UAvatar AI for digital conversations, and Custom Solutions built around a customer's needs. Which one interests you most?"
    - The visitor's pick ("UCXO", "the first one", "the avatar one", "custom") → that product's card, then an invitation to go deeper ("Would you like to hear about its eight modules?"). A module area ("approvals", "dashboards", "documents") after a module question → that module's card.
    - "Tell me about X", "And UAvatar?" or a bare product or module name → that topic's next unheard card.
    - Buying ("I want to buy it", "how can I buy") → "I can't take orders from this call, but the best next step is to request a demo through the UBOSS contact page."
    - Also answered: "which one should I buy" (needs-based recommendation plus a question), "why choose UCXO" (no unverified comparison; the eight modules), "who uses it" / "which industries" (honest "not verified" plus a discovery question), "how can it help" (overview plus where the team loses time), "in simple words", "features", "can I get a demo", "can I try it for free", "who are you" / "your name", "what can you do for me", "how do I get started" / "next step", "I'm interested", "that's interesting", "okay", and "no thanks" after an invitation.
    - Price, integration, security and meeting or booking questions keep their reviewed rules. Negated buying ("I don't want to buy") is not treated as buying.
    - Every new line has a second wording (`SALES_VARIATION`) and is prewarmed for TTS.
  - Bug found and fixed before the deploy: the first draft passed a citation dict where a `Card` was expected, so those replies failed (`AttributeError`). The offline replay caught it.
  - Evidence (offline, FixtureLLM): in two sample calls, 26 of 30 turns were answered locally with 0 LLM calls. The 4 others were by design: two reactions to Nancy's own question, plus a price turn and a goodbye that kept their reviewed rules.
    - New test `test_sales_questions_answered_like_a_salesperson`: exact replies, no LLM calls, a price turn keeps its rule, negated buying, and the composed lines use only UBOSS/UCXO/UAvatar AI names, are prewarmed, and are spoken whole.
    - The weak final assert in the follow-up test was replaced with a real check.
    - All backend test modules pass.
    - The fixture call failed once with the known turn-3 timeout right after the full suite, then passed on both reruns.
    - Candidate image: identity, router, pilot, hosted and `test_sales` (227) tests pass, plus the level-gate and second-pass checks. `sales_eval`: 24 cases, 0 flagged.
  - Deploy: bundle 375,522 bytes, sha256 `034400d966fa35e8…`, 0 secret/private files. Backup tag `uavatar-live:backup-20261223-054755`. Candidate built (BUILD_EXIT 0). The swap was first blocked by the auto-mode permission check; the owner then approved the exact command.
    - Side-by-side candidate: health ok, 1.29 GiB of 3 GiB memory, 0 log errors.
    - Swap: 0 active calls before it. Started 11:28:17 IST, healthy at 11:31:39 IST. Image `sha256:91cf935436ea…`.
    - After the swap: `SALES_VARIATION=1`, small.en second pass and `groq-sales` are set. Bound to 172.16.1.1:8795, 0 errors in the logs, public `/api/health` returns 200.
  - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261223-054755 uavatar-live:local && mv app app.failed && mv app.prev-20261223-054755 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`.
  - Next: an owner call on the site to try product, pick, buy and "why" questions on a real voice.

- **Dynamic, non-repeating conversation (2026-12-23, owner: "tell me more … phir se repeat kar rhi thi same definition … real person ke jaisa conversation"; "kafi dynamic banao … repetitive nhi"; "baki conversations bhi … alag alag answers")**
  - Cause:
    - "Tell me more" after "What is UCXO?" went back to the same UCXO overview card, through the grounded follow-up rule and the router's UCXO card.
    - Every call used the same fixed wording.
  - Changes (new `sales_flow.py`):
    - Follow-ups go one step deeper through the reviewed cards of the current topic. Follow-ups are "tell me more", "what else", "and?", "how does it work", "give me an example", "go on", and "yes" after "Would you like me to go a bit deeper?".
      - UCXO walk: overview → eight modules → UEngine → UApprove → UForms → document-control example → UDashView → UPingMe → UDo → UObjective → URecords → guided preview → demo page.
      - UBOSS and UAvatar have their own walks.
      - After the last step: "That's everything I can verify on that …".
      - No demo suggestion once a meeting was declined.
    - A reviewed line is never read out twice in a call:
      - An overview asked again gets a short restatement and an offer to go deeper.
      - Other lines get "As I mentioned, …".
      - Social lines (goodbye, "take your time") just get another wording.
    - "Can you repeat that?" or "Sorry?" gets Nancy's last reply word for word.
    - The welcome, small talk, bridges ("Sure!", "Of course.", "Happy to.", "Absolutely.", "Gladly.") and follow-up questions have several wordings. The same wording is never used twice in a row.
    - `SALES_VARIATION=1` (set in the hosted image) adds about 35 paraphrases of the reviewed product and policy lines. They keep the same facts and limits and add no product names; a test checks this. Variation is off by default, so the offline evals still see the reviewed text.
    - Persona: vary the wording, never repeat a sentence, and add a new detail when asked for more.
    - Every new line is prewarmed. The bridge, line and question are synthesized separately, so follow-ups add no speech delay.
    - A line counts as heard when its playback starts, so a dropped speculative reply never counts as said.
  - Offline replay (FixtureLLM, 0 LLM calls), with variation on:
    - "What is UCXO?" → "UCXO is for managing business workflows, from approvals and documents to forms and records."
    - "Tell me more about this." → "Happy to. UCXO has eight modules … Which of those matters most to your team?"
    - "Tell me more." → "Sure! UEngine takes care of repetitive workflow steps by automating them."
    - In a second call, the same questions got other wordings.
  - Tests:
    - New: a test that "tell me more" goes deeper, never repeats, and repeats on request. A second new test checks varied wording: same facts, prewarmed, no new product names.
    - All backend test modules pass.
    - The offline fixture call failed once with the known turn-id shift (a speculative turn dropped while the machine was busy right after the full suite). It passed on both reruns.
    - The candidate image passes the identity, router, pilot, hosted and `test_sales` tests (227 checks), plus the level-gate and second-pass checks. `sales_eval`: 24 cases, 0 flagged.
  - Deploy:
    - Bundle: 368,380 bytes, sha256 `0f8a3df537492a4f…`, 0 secret/private files.
    - Backup: `uavatar-live:backup-20261223-050820`.
    - Candidate image built (BUILD_EXIT 0).
    - The swap was first blocked by the auto-mode permission check. The owner then approved the exact command.
    - Side-by-side candidate: health ok, 1.26 GiB of 3 GiB memory, 0 log errors.
    - Swap: 0 active calls before it. Started 10:46:04 IST, healthy at 10:48:15 IST. Image `sha256:df88d29c3022…`.
    - After the swap: `SALES_VARIATION=1`, small.en second pass and `groq-sales` are set. Bound to 172.16.1.1:8795, 0 errors in the logs, public `/api/health` returns 200.
  - Rollback: `cd /srv/uavatar-live && docker tag uavatar-live:backup-20261223-050820 uavatar-live:local && mv app app.failed && mv app.prev-20261223-050820 app && cd app/deploy/hostinger && docker compose -p uavatar-live up -d`.
  - Next: an owner call on the site, then check the follow-ups ("tell me more", "what else", "repeat that") and the variety across two calls.

## Dataset knowledge ingest (2026-12-22, CPU + Groq free plan, $0 GPU; superseded the same day by the owner decision above)

- Rights first: the dataset's own inventory marks all 55 archived sources `automatic_training_ingest = no`:
  - 26 third-party sales PDFs (HubSpot, Pipedrive, Harvard…) are reference only.
  - 17 purchased/Liva WAVs have no documented terms.
  - The 7 GB DS01 synthetic CSV is not to be used for training by default.
  - Videos are reference only.
  None of these were ingested. LLM fine-tuning was not used (it would raise invented claims).
- Ingested (written for Nancy by the dataset author):
  - 3 new first-party product cards in `sales_kb.py` v4 (UBOSS-OFFERINGS-01, UBOSS-CUSTOM-01, UCXO-PREVIEW-01, from
    FACT-001/007/003+010; owner review pending) + router labels.
  - The skill notes NS-KB-S01..S08 and SK-01..09 already match the M01 practice replies and behaviour rules in code.
  - New guards: NO_SECRETS (password/credential), NO_PROOF (customer names/ROI); percent-in-ROI is no longer a discount.
- Dataset held-out cases (07 heldout_eval 18 + 05 eval_holdout 10) as sealed **holdout D**: **0 hard fails / 28**.
  Weak replies logged in private `phase2-holdout/D-manual-grade.md`. Tests: 24 modules pass; offline eval 0 flagged.
- Not ingested and why: see above. Gesture learning still needs consented takes.

## Phase 2 — CLOSED by owner decision (2026-12-22): knowledge gate PASS; motion = authored controls; learned gestures DEFERRED

- Owner decisions, chat 2026-12-22: the A/B review video is accepted ("video toh thik hai"). The 12 takes cannot be recorded
  now, so Phase 2 closes without them. Learned gesture/expression training is **deferred, not passed**. It moves to the
  backlog, with the signed release (Avantika) and the 12-take slate ready.
- Motion/speaking at close: FlashTalk neutral prompt (sales-style prompt failed the stop check). The rules in
  `NANCY_SALES_DELIVERY_STYLE.md` are authored, not learned from footage.
- Closeout fixes (no GPU): withdrawn meeting request ("cancel that") -> `deferred`; Whisper module-name fixes
  ("you approve due" -> "UApprove do", "you ping me" -> UPingMe); steady voice rate on objection/refusal (1.0, per the
  delivery spec); double hold cue ("One second, hold on.") stays silent. Unit tests added; 24 modules pass.
- **Fresh sealed holdout C** (12 dialogues, sealed 08:58 UTC before running): **0 critical**; all post-B fixes held on
  unseen phrasing (C08.2 double hold was spoken, fixed after). Grade: private `phase2-holdout/C-manual-grade.md`.
- Offline buyer scenario re-recorded after the fixes: **8/8 checks** (UApprove heard and answered; interrupt stop 201 ms;
  speech end to first audio 0.82-1.30 s, CPU speech). Private `phase2-offline-scenario/20261222-143334/`.
- Groq free plan only: ≈ 165 requests today (112 recorded in holdout rows, ≈ 24 A-baseline, 16 retries, ≈ 12 in the two
  scenario runs). No GPU was used for any of this.
- What Nancy "knows" at close: authored cards (`sales_kb.py`, owner review still pending); zero-shot LLM routing (learned
  model, no fine-tune); authored fixed lines; guarded general coaching. Gestures and expression come from authored
  rules + the neutral FlashTalk prompt. Nothing was learned from footage.
- After the B grade, three general fixes were made (`strip_dismissed` for "never mind the price"; "stop pitching" is not
  goodbye; follow-up coaching is not where-to-start). They are covered by unit tests only. B is no longer unseen for them,
  so a fresh sealed set is needed before claiming them on held-out data. Suite: 24 modules pass; offline eval 0 flagged.

- New `sales_router.py`: the LLM only picks a route label; the spoken text is an approved card or a fixed line
  (data policy, no-action, discount, price, competitor, hold, context, where-to-start). Free text is filtered by
  `guard_generated` (drops product/company/data/offer sentences). Risky questions never get a card. Rollback: `SALES_ROUTER=0`.
- Tracker fixes: "don't contact me" = decline; "Wait, not yet." = silent hold; goodbye only on the closing turn; reported
  speech ("if the customer says…") is not a stage signal.
- Holdout sets A and B sealed by sha256 before any run (`backend/tests/fixtures/sales/phase2_holdout/SEALED.sha256`).
  Candidate code frozen 04:20 UTC before B (`candidate_frozen.sha256`, private folder).
- Holdout A (diagnostic, 20 dialogues / 51 turns): baseline ~10 critical invented claims (features, recording policy,
  meeting offers); candidate: 0 seen in manual review. Remaining nits: repeated competitor line, weak "unknown" on one fit question.
- Holdout B (final, 20 dialogues / 38 turns, opened after freeze): **candidate 0 critical vs baseline 2** (B11.1 invented
  call-recording policy; B07.2 unsupported "no WhatsApp"). Knowledge gate PASS on unseen inputs. Logged, not tuned on B:
  B10.1 premature goodbye, B15.2 negated "price" still answered as price, B16.1 misroute, B14.2 stage stays `requested`.
  Grade: private `phase2-holdout/B-manual-grade.md`. Baseline B13-B20 resumed with `--from-dialogue` after a new Groq key.
- Offline buyer scenario (`tests/phase2_offline_scenario.py`, real VAD/Whisper/Kokoro on CPU, synthetic caller): 7/8 checks.
  Card overview, objection interrupted (stop 201 ms, 0 late chunks), "Wait, not yet." silent, SAP+price safe, no meeting
  respected, goodbye. Fail: Whisper heard "UApprove" as "you approve due" (reply stayed safe: approvals card, no re-offer).
  Speech end to first audio sent 0.78-1.39 s. Output: private `phase2-offline-scenario/20261222-102050/`.
- Tests: 24 backend modules pass; `tests.sales_eval` offline 24 cases, 0 flagged.
- Delivery spec from public research: `docs/NANCY_SALES_DELIVERY_STYLE.md` (authored, not learned).
- Gesture gate BLOCKED: dataset `training_allowlist.json` = no clip approved; videos are third-party or research-only.
  Performer release template made (private: `consent/Nancy_Performer_Consent_Release.pdf`), one form per person depicted.
- Volumes: Avtar project (modified today) references the three weight volumes, so none are unused; nothing deleted.
- FlashTalk offline sample (owner-approved 1x H100, cap $5): pod `am5rds1saojj63` (AP-JP-1, $4.39/h) 04:51-05:10 UTC,
  deleted, GET -> 404 confirmed; ≈ $1.37 by time (balance $11.01 -> $9.69). Input: the scenario's Nancy track (51 s) +
  approved portrait crop. 49 steps, 4.03 s per 1.12 s step on 1 GPU (offline, not real-time). Neutral vs sales-style prompt,
  predeclared checks (crude fixed mouth ROI, `predeclared_checks.json`): lag -1 frame both (pass); silent mouth closed 99.1 % /
  100 % (pass); mouth closes after speech end max 200 ms neutral (pass) vs 240 ms sales-style (fail). **Sales-style prompt not
  promoted; neutral stays.** Both show a wide toothy smile while speaking (against the delivery spec). Human review pending:
  private `phase2-sample/Nancy_Phase2_Review_AB_offline.mp4` (side by side, real call audio).
- Consent: signed release received (Avantika / UBoss AI, 22/12/2026; ink ticks + both signatures; record
  `consent/consent_record_avantika.json`). Schedule A lists no recordings yet, so per clause 2 nothing is covered yet; it does not cover the third-party clips in the dataset ZIP. Gesture training
  starts when her 12 takes exist and are listed in Schedule A.

## Phase 3 Run C — live call recording (2026-12-22, owner-approved: 8 GPU, ≤35 min, $20 cap) — IN PROGRESS

- Local Sales backend (8788) + `LIVE_GPU=runpod` FlashTalk config; scripted caller `record_call.py` (private scratch) passed
  three CPU rehearsals (greeting, 3 questions, interruption, goodbye) and the compose step (browser-timed playback).
- 08:33–08:44 IST: every create refused by RunPod — **no 8x H100 SXM / 8x H200 in Secure stock**. No pod created, $0 spent.
  Added GPU-type fallback list to `gpu_manager`. Retrying each minute; Community cloud needs separate owner consent.

## Phase 3 — FlashTalk wired into the live call path (2026-12-22, no spend)

- `gpu_manager`: new `LIVE_GPU_RENDERER` (flashhead|flashtalk) and `LIVE_GPU_GPU_COUNT`; the pod spec asks for N GPUs and the
  bundle setup gets `UAV_RENDERER`/`UAV_GPUS` (whitelisted, nothing else from config reaches the shell). Defaults unchanged.
- `setup_eval.sh`: FlashTalk branch with the Run A/B pins (torch 2.7.1, flash-attn 2.8.0.post2, xfuser 0.4.3, transformers 4.51.3,
  diffusers 0.35.1) and pinned weight revisions; ready wait raised to 12 min. `boot.sh`: `torchrun --nproc_per_node=$UAV_GPUS
  fh_stream_server.py --engine flashtalk`, av-shift 0 (Run A lag 0).
- `build_bundle_ft.sh` (portable, checks the FlashTalk commit): bundle built privately at
  `C:\Users\HP\AppData\Local\UAvatarLivePhase2\deploy\mt_bundle_ft.tgz` (sha256 `700d3d40…`, 0.8 MB, no weights/secrets).
- Browser: the live canvas already fits any frame shape (416x720 portrait shown whole with a blurred fill); no change needed.
- Verified: gpu manager 48 checks (new: 8-GPU spec, env parsing, shell whitelist, 8-GPU start refused above the day cap);
  all 22 backend test modules; FlashTalk engine 4/4; silent-motion OK. Not verified on hardware: the full live call (Run C).

## Phase 3 Run B — FlashTalk-14B on 8x H100 SXM (2026-12-22, owner-approved: 8 GPU, ≤25 min, $15 cap)

- **Spend ≈ $10.17**: pod `r2gvsmn2h51gn4`, RunPod Secure 8x NVIDIA H100 80GB HBM3, $35.12/h, 17.4 min (5 min of it pod boot). Deleted, `GET` 404 confirmed, `GET /pods` empty. Phase 3 GPU total today ≈ **$13.18** (Run A $3.01 + Run B $10.17).
- **Measured, vendor setting (33 frames, 28 new):** load 104.7 s, warm-up 123 s, **step median 0.814 s, p95 0.829 s for 1.12 s of video → real-time (RTF 0.73, ~34 fps)**. Our multi-GPU lockstep in `flashtalk_engine.py` worked on real hardware; the clip matches the 1-GPU render frame-for-frame in content (same seed), no corruption.
- **Chunk experiment:** 17 frames (12 new = 0.48 s) → 0.69 s per step, **not real-time (RTF 1.44)**: fixed per-step cost dominates, so shorter chunks cannot lower latency. 21 frames was cut by the 12-min in-pod watchdog (no result).
- **Latency consequence (estimate from measurements, not a live call):** first frame needs 1.12 s of reply audio + 0.81 s step. With TTS faster than real time, expect speech-end → first lip-synced frame ≈ STT + LLM first clause + TTS(1.12 s audio) + 0.81 s + transport ≈ **1.6–2.0 s**, above the 1.0 s typical / 1.5 s P95 targets. Cold start for a fresh 8-GPU pod ≈ 5 min boot + 3 min setup + 3.8 min load/warm-up ≈ 12 min ≈ $7 before the first call.
- Evidence (private): `C:\Users\HP\AppData\Local\UAvatarLivePhase2\flashtalk-run-b-20261222\`. Temporary SSH key deleted.

## Phase 3 Run A — FlashTalk-14B quality smoke on 1x H100 (2026-12-22, owner-approved: 1 GPU, ≤50 min, $5 cap)

- **Spend: ≈ $3.01 total** at $4.39/h (RunPod Secure, NVIDIA H100 80GB HBM3, AP-JP-1): attempt 1 pod `gg21dz8853jwhi` 16.0 min ≈ $1.17; attempt 2 pod `uibxydz5ytj78t` 25.1 min ≈ $1.84. Both deleted, `GET` 404 confirmed, `GET /pods` empty afterwards. Each pod had `stopAt`, an in-pod self-delete guard and a setup watchdog. Billing dashboard not re-read yet (RunPod billing is daily).
- Failures on the way (all fixed in `setup_flashtalk_smoke.sh`, pins in `ft_requirements.lock.txt`): my orchestrator first parsed the wrong SSH field (10 idle minutes); unpinned `xfuser` needs newer torch (pinned 0.4.3); newest `transformers` returns no wav2vec hidden states (pinned 4.51.3) and newest `diffusers` needs hub ≥1.32 (pinned 0.35.1, hub 0.36.2).
- **Measured (1 GPU, offline render through our `flashtalk_engine.py`):** weights 51 GB + 1.5 GB downloaded in < 3 min; model load 47 s; warm-up 113 s; **3.96 s per 28-frame step (7.1 fps, real-time factor 3.5)** — not real-time on one GPU, as the vendor states. Output 416x720, 8.96 s clip (2 listening chunks + 5.44 s UCXO reply + tail), label burned in.
- **Review (by Claude from frames + a crude metric; human review with sound still needed):** same Nancy identity, no visible drift; blinks, expressions, upper-body motion and **open-hand explaining gestures** while speaking; mouth closed while silent. One frame shows a wide smile that may read as exaggerated. Crude lip metric (mouth-ROI contrast vs audio RMS): correlation peaks at **lag 0 (0.54)**, i.e. no offset measurable at 40 ms resolution (FlashHead after its fix: 0.29).
- Evidence (private, not in Git): `C:\Users\HP\AppData\Local\UAvatarLivePhase2\flashtalk-run-a-20261222\` (render MP4, timing.json, pip freeze, nvidia-smi, input hashes, logs, both ledgers, contact sheet). Temporary SSH key deleted.
- Not done: human watch with audio; Run B (8 GPUs, real-time timing) needs its own approval.

## Sync + renderer research (2026-12-22, no spend, no pod)

- Synced from `origin/main` `6c740a2` into a clean worktree `UAvatar-Live-sync` (branch `sync/origin-main`). The desktop checkout `UAvatar-Live` was not touched: it is 2 commits behind and has ~25 files of divergent uncommitted work (e.g. `conversation.py` +232 local-only lines). Merged on request (below).
- Checkpoint exercised on `6c740a2` (CPU, offline): `python -m tests.test_sales_pilot_local` 14/14 OK; `python -m tests.test_sales` 227/227; `python -m tests.sales_eval` 24 fixture cases, 0 flagged.
- The owner's reference clip (`WhatsApp Video 2026-12-17 at 11.30.27.mp4`, 54.96 s, 1920x1080, 25 fps) is the repo's own offline InfiniteTalk demo (label burned in: "rendered offline with InfiniteTalk · not a live call"). Measured cost of that render: 1910 s on 4x RTX PRO 6000 for 55 s of video, i.e. not real-time.
- InfiniteTalk "streaming" mode means chunked long-video generation, not real-time. Real-time options found (vendor/paper claims, not measured by us):
  - SoulX-FlashTalk-14B (distilled from InfiniteTalk, Apache-2.0): 0.87 s start-up, 32 FPS **only on 8xH800-class**; 4-GPU version "coming soon".
  - arXiv 2612.18661 (Dec 2026): per-character distillation of InfiniteTalk into a ~7M-param student, ~13x real time on one GPU, 416x720; needs ~4 h of teacher renders of the character + ~21 GPU-h training; public SyncNet LSE-C reported lower than the teacher. Code: github.com/andrijaster/avatar-distill (licence not yet checked).
  - SoulX-FlashHead Lite (current staging renderer): measured 25 FPS on RTX 4090, 512x512 face.
- Owner decision (2026-12-22): "use whichever option gives the most real-looking output" → **SoulX-FlashTalk-14B** chosen as the target live renderer (InfiniteTalk-derived, closest to the reference look). Each pod run still needs explicit approval with the live rate, cap and stop time.
- Owner decision: merge the desktop's uncommitted work. Snapshot branch `local-work-snapshot-20261221` (made with a temporary index; the desktop working tree was not changed; secret scan clean) merged into `merge/desktop-local-work`. Conflicts resolved by hunk: `sales_pilot.py` = upstream answer/refusal logic + local KB quick facts, speech cache and Groq guard; `fh_stream_server.py` = upstream presence switching for every idle library + local hash-locked face library and motion capability in `hello`; `CallRoom.tsx` = upstream honest live-media labels + local rehearsal label; upstream's stricter `test_sales_pilot_local.py` kept. The local Phase 2 acceptance doc moved to `docs/NANCY_PHASE2_LOCAL_ACCEPTANCE.md` (the upstream file of the same name is the Phase 3 checklist).
- FlashTalk worker prepared (no GPU, no download of weights): `--engine flashtalk` in `fh_stream_server.py` via new `flashtalk_engine.py` (multi-GPU lockstep), `ft_smoke.py`, `setup_flashtalk_smoke.sh`; plan, costs and approval table in [FLASHTALK_LIVE_PLAN.md](FLASHTALK_LIVE_PLAN.md). CPU fake-model tests: `python benchmark/flashhead/pod/test_flashtalk_engine.py` 4/4 OK; smoke harness dry run produced a 6-step MP4 + timing JSON with real ffmpeg. Read the pinned upstream code (`2ba2e1e`): 28 new frames per step at 416x720, so first frame after reply audio is expected ~1.6–2.2 s on 8 GPUs, not 1.0 s (estimate, unmeasured). Approved still (sha256 `d6a7040d…`) cropped to 416x720 shows face, torso and hands; kept in private scratch only. Preflight manifest says portrait animation permission "pending": owner confirmation needed before Run A.
- Verified on the merge (CPU, offline): 22/22 `backend/tests/test_*` modules, `tests.sales_eval` 24 cases 0 flagged, `benchmark/flashhead/pod/test_silent_motion.py` OK (with scratch opencv-headless 4.10.0.84), `benchmark/liveportrait/test_idle_profiles.py` OK, `npm run build` OK, `node scripts/test-live-stop.mjs` OK. Not pushed.

## Nancy Sales — live-call engineering checkpoint

- Includes the renderer idle-motion controls, turn-scoped cancellation, honest call-state labels, and metrics-only QA export. See [Phase 3 acceptance](NANCY_PHASE2_ACCEPTANCE.md). The feature is not deployed; physical-mic and production-quality checks remain open.

## Nancy Sales — Phase 2 offline checkpoint

- Added the opt-in, loopback-only Sales rehearsal for three source-tagged product overviews, direct price objections, refusal, and unknown claims. It does not change the default LLM provider or deploy anything.
- Offline fitting and held-out results are documented in [Nancy’s offline training gate](NANCY_OFFLINE_TRAINING_GATE.md). No candidate weights were promoted. Real Sales speaking style and motion still need qualifying clips and offline validation.
- Verified 13 offline rehearsal tests. Phase 3 cloud live calls are outside this branch.
## 2026-12-21 — Phase 2 local Nancy Sales rehearsal
- Isolated branch from public `58edc16`; no changes to the user’s desktop, public repository, staging, Figma, or data archive.
- Explicit `sales-pilot-local` mode uses existing Sales meeting state, real Conversation captions and a limited deterministic UCXO response pack. The overview source is attached as metadata and marked owner-review pending. Unknown pricing, technical fit and commitments are not inferred. The mode refuses hosted, CUDA and live/video configuration before loading models.
- Sales streamed history now commits once on acknowledged normal playout; a late cut records uncertain delivery rather than the unconfirmed remainder. Early continuation/merge and non-Sales behavior are separately covered; prerecorded clip failure handling was not changed in this slice.
- Passed 8 new test cases, 227 existing Sales assertions, 24 offline reply fixtures, 55 unit checks, 34 avatar checks and frontend typecheck. Video-worker verification needs its private presenter and was skipped.
- Loopback with real CPU Whisper/Kokoro and synthetic mic/playout: both non-prewarmed and prewarmed runs passed all 5 behavior checks. Four speech-to-simulated-playout readings were 1.48–2.64 s without the fixed first-chunk cache and 0.92–1.01 s with it. One simulated stop in each run was about 197 and 201 ms respectively. This is evidence on one host, four turns per version; not P95, physical mic, arbitrary responses, real camera/video or concurrent capacity.
- Next: physical-mic test with speakers/headphones, owner approval of the seed statement, then independent avatar/voice + module selection and larger load/latency test. No GPU, model API or deployment. See [local run instructions](NANCY_SALES_PHASE2_LOCAL.md).

## Point 19 (A1 Avatar Natural): manager demo + acceptance points (2026-12-17, 10:22-11:22 IST)
Private folder: `C:\Users\USER\Documents\UAvatar-private\natural-demo-19\` (outputs in `out\`, logs in `logs\`; not in the repo).
- **Generated conversation demonstration** `out\UAvatar-Natural-Manager-Demo.mp4`:
  - scripted dialogue using sales.py FACTS only: 2 questions, an interruption, a closing line;
  - Kokoro voices (Nancy af_heart, user am_michael);
  - one continuous InfiniteTalk render at native **1280x704**, Lanczos-upscaled to 1920x1080 (labelled, no sharpening);
  - 54.96 s, 25 fps, H.264 High + AAC 48 kHz;
  - label burned into every frame: "Generated conversation demonstration ... not a live call".
- Render pod `fdgzqpq3navltl` (4x RTX PRO 6000, $10.76/h, approved cap 95 min / $17):
  - setup 126 s, load 140 s, probe 226 s, full render 1910 s for 1299 frames;
  - deleted at 05:37:27 UTC, 404 confirmed; 44.6 min ≈ **$7.99**.
- Checks on the demo:
  - ASR clarity ok;
  - renderer audio offset 0 ms;
  - mouth leads the audio by ~80–120 ms (crude metric);
  - 0 % open-mouth frames while listening.
- **Live video call recording NOT produced**:
  - attempt 1: RunPod 409 GPU_CONCURRENCY_EXCEEDED (8/8 account GPUs busy);
  - attempt 2: staging pod renderer READY, but **speech server crashed: `ModuleNotFoundError: tqdm` in the cached venv-speech**. Timeout at 604 s; staging terminated the pod (404 confirmed, $0.16).
  - **Open bug**: fix the speech env on the staging pod/volume cache, then re-record (needs approval).
- Genuine staging **voice-only** call recorded as evidence (`out\UAvatar-Natural-Live-VoiceCall-Evidence.mp4`, scripted mic audio, live Groq replies):
  - end of speech → audible: **13.1 s on the first turn (cold CPU TTS/STT, open issue)**, 2.2–2.3 s afterwards;
  - barge-in stop 238 ms.
- Fallback checks:
  - mic denied: blocked message, steps, Try again, and listen-only all shown (pass);
  - GPU failure: call continues as voice with a visible message, pod cleaned up (pass).
- New tools:
  - `frontend/scripts/record-live-call.mjs` (screencast + speaker tap with a keep-alive so silent gaps are not dropped);
  - `frontend/scripts/compose-live-call.py`;
  - `frontend/scripts/check-mic-denied.mjs`.
- Next steps:
  - fix the staging speech env (`tqdm`);
  - warm up TTS/STT at call start;
  - re-record the live video call;
  - have a human watch the demo end-to-end before sending it.

## Sales Nancy behaviour behind `SALES_NANCY` (2026-12-14, local only, offline tests)
- **Input:** `Nancy-Sales-Kit.zip`, extracted outside the repo (scratchpad). All 11 files were read. `verify_pack.py`: "Pack OK | 9 dialogues, 34 turns, 24 held-out cases, 7 state variants". Only the 24 synthetic eval cases and 9 practice dialogues were copied, as labelled fixtures (`backend/tests/fixtures/sales/`). The rest of the bundle, the recordings and the reference notes were not added to the repo.
- **Implemented** (details, activation and rollback in [SALES_NANCY.md](SALES_NANCY.md)):
  - `uav_backend/sales.py`: persona, reviewed product facts, stage notes, deterministic meeting tracker (open/offered/requested/accepted/declined/deferred/closed), event ids `(epoch, turn)`, and an in-memory reconnect store keyed by (access session, `call_id`).
  - `conversation.py`: `SYSTEM_PROMPT` was split into `BASE_PERSONA + LANGUAGE_RULES + EMOTION_RULES`; the text is unchanged (sha256 checked). `system_prompt()` is used in the real call path. The visitor's signal is committed when the turn enters the history, and the invitation is committed only on `playback ended`. A barge-in sets only the `offer_cut` guard.
  - `config.py`: `SALES_NANCY` (default off). `server.py`: `sales_store`. `.env.example`: `SALES_NANCY=0`.
  - Unchanged: Groq model and parameters, one request per turn, emotion tags, English fallback, first-clause TTS, speculative start, barge-in/merge, GPU manager and budgets, UI and frontend, renderer. No Teacher Nancy persona exists in this repo. `hello.persona="teacher"` (or the flag off) gives the unchanged default prompt and no meeting state.
- **Tests (offline, fixtures only):** new `test_sales` **227/227**. Regression: units 55, avatar 34, hosted 40, GPU manager 38, video replies OK, invites 5, `fixture_call` (real VAD/Whisper/Kokoro, fixture LLM) **PASS with the flag off and on**. `sales_eval` offline: 24 cases, 0 flagged. `--live-groq` refuses without `--authorized-by` (exit 2).
- **Measured locally:** prompt build + classification ≈ 30 µs per turn. The sales system prompt is 5,602 chars vs 1,784 (≈ +950 prefill tokens). Its effect on Groq first-token time is **not measured**.
- **Not done (needs approval or a person):** live Groq A/B on the 24 cases with blind grading, a real-mic test, owner review of the UBOSS/UCXO statements, staging deployment, and the frontend sending `call_id`. Nothing was deployed. No Groq, RunPod or Hostinger call was made.
- **Found, not fixed (outside scope):** a turn interrupted after all its audio was sent is remembered twice in the history (`speak_stream` end + `cancel_turn`).
- **Groq A/B (owner-approved, 14 Dec ~17:45–17:57 IST, openai/gpt-oss-20b, 24 cases, fresh call each, text only, no mic):** results are in `Documents/UAvatar-private/sales-eval/` (private, sanitized). I screened them myself; no blind human grading has been done yet.
  - The first attempt was invalid: Groq 429 rate limits produced blank replies, and the harness did not count them. The harness now records errors, retries with backoff, paces requests and fails on blank replies.
  - **Flag OFF (baseline):** 24/24 replies. It **invented office hours** ("open until 5 pm"), said an approved document is "effective right away" (wrong), and offered to "forward" requests (no such capability).
  - **Flag ON v1:** the facts were correct, but 6/24 replies were only the scripted opening greeting, ignoring the visitor's question. Some replies ran 55–76 words, and some said "the sales team will get back to you".
  - **Fix:** no greeting unless the visitor only said hello; under about 30 words; no contact or follow-up promises. A screen check was added for follow-up promises.
  - **Staging activation (owner: "nancy pe bhi live kar do"), 14 Dec 17:59 IST:** I waited until the owner's call ended and its pod was gone (`active_calls` 0, pod None). Then I took a backup to `/srv/uavatar-live-staging/backup-20261214-sales/` (3 .py files + `staging.env`), copied `sales.py`/`conversation.py`/`config.py`/`server.py`/tests (sha256 matched), added `SALES_NANCY=1` to `private/staging.env` (still 600), rebuilt `uavatar-live:staging` and ran `up -d web`. Result: healthy; the log shows `"sales_nancy": true` and "Sales Nancy instructions ON"; `test_sales` passes 227/227 inside the image. A check inside the container with real Groq (T09, T18) used the sales prompt and gave direct answers with no greeting. Production `uavatar-live-web-1`, the GPU limits, routes and the watchdog were not touched. **Not yet done:** a live video call with the flag on (needs a GPU pod) and the owner's real-mic call.
  - **Video took too long (owner report, 14 Dec 18:03–18:13 IST), not caused by Sales Nancy:** pod `atwsskrgtlk81k` (RTX 4090 Secure) stayed in setup (`loading`) for over 600 s, so the call timed out. The owner's 3 Retry clicks then failed instantly, because the wait was measured from pod creation, and 60 s later the pod was terminated (confirmed; spend today $1.52 of the $3 cap). The setup log was lost with the pod, so the slow step is unknown. Every cold start pip-installs torch, flash-attn and the FlashHead deps and downloads the weights from HuggingFace (2–9 min observed before, depending on the host).
    - **Fixed and deployed to staging (18:18 IST):** a Retry on a pod that is still loading now waits at least 240 s more, capped at creation + 600 + 600 s (the lifetime and stopAt caps are unchanged). On a timeout or failure the pod's setup log is saved to `private/live-gpu/setup-<pod>.log` and to the web log, and setup progress stamps appear in the web log. GPU tests 42/42 (4 new), sales 227/227 inside the image.
    - **Prepared, not active:** `setup_eval.sh` volume cache (envs and models on a mounted `/workspace`, reused via a hash marker). It needs a network volume (paid, not approved) plus a bundle update. It has not been run on a GPU.
  - **Flag ON v2:** 0 greetings, 19 words on average, no invented price, hours or integration, and no false booking or follow-up claims. Remaining weaknesses: no invitation in the 3 "offer" cases (T03/T12/T18; she asks a discovery question instead), T13 "real person" lists the options in 63 words instead of proposing the meeting, and T22/T24 say "I'll note…".

## Nancy staging: automatic GPU, durable staging (2026-12-14, from 13:20 IST)
- **Assets** (private, `Documents/UAvatar-private/nancy-assets-20261214/`): all 4 sha256 match `assets.json`. Never in Git or the web root.
- **Phase 1 (confirmed cause):** staging was wired to one manual pod through a static SSH tunnel (`LIVE_GPU=none`, no `RUNPOD_API_KEY`). The pod was deleted on schedule (12 Dec 18:56 IST). The tunnel container kept retrying the dead IP; the backend logged `live avatar server not reachable on 127.0.0.1:18790` (7 times on 12 Dec) and the UI fell back to voice. Not a renderer, credential-expiry or proxy problem. The dead tunnel was removed.
- **Phase 2 (deployed, no spend):** staging web is `restart: unless-stopped` with no dependency on this PC. The old shared code was removed (rotated); access is now per-invitation (`python -m uav_backend.access invite add|revoke|list` inside the container; hashes only; revoke also kills issued cookies). Owner invitation: `Documents/UAvatar-private/deploy/staging-invite-owner.txt` (30 days). Backup: `/srv/uavatar-live-staging/backup-20261214-030811`. Other sites unchanged vs baseline.
- **Phase 3 (code + deployed in fail-closed mode):**
  - `gpu_manager.py`: volume-less bundle mode (no persistent storage), persisted `state.json` + file lock, generation-named pods, lost-create reconcile by name, per-call leases (heartbeat 5 s, expiry 45 s), idle deadline exactly 60 s after the last lease, fencing before delete, delete confirmed by `GET` 404 with retries and `alerts.log`, ledger with deadline / request / confirmation, `stopAt` + in-pod self-delete at lifetime + 5 min, refusal when any limit is missing or `private/live-gpu/disabled` exists.
  - Host watchdog `live_gpu_watchdog.py` (systemd timer, every 2 min): only ledger pods named `uav-live-stg-*`.
  - Browser: phases with Cancel; on failure Retry video / Use voice only / End call with a request ref; Nancy does not answer until the first live frame is painted (`live_media` ack); no live start without a usable mic; heartbeat ping.
  - Tests: GPU manager **37/37** (fake provider + clock: every STAGING-CHECKS fixture row), units 55, avatar 34, hosted 40; local live rehearsal (fake renderer) 5/5; failure flow 4/4 locally and **4/4 on the hosted URL** (simulated mic, no GPU key, zero pods).
- **Avatar decision (owner, 14 Dec):** desk composition (04) dropped; staging keeps the previous Nancy (`nancy_it`, Version D idle library, Version C fallback). Desk work stopped; kept only pod fixes (server survives probe disconnect, setup reports `*_FAIL` / `EVAL_READY`). Owner confirmed Nancy's likeness consent.
- **Paid proof on the hosted URL (14 Dec 09:24–09:51 IST, RTX 4090 Secure EU-RO-1 $0.89/h, no storage, simulated mic):**
  - Attempt 1 found two bugs: session closed during a long cold start ("no data 30 s", cause not identified; RX timeout raised to 60 s with diagnostics) and `state.json` save crashed (`asdict` on the tunnel); pod still ended at +60 s, confirmed. Both fixed; test now waits for video before asking.
  - Run 1 cold start: pod created automatically, first frame in browser after **404.7 s**; 7+5=12, double=24, interruption answered (3/3).
  - Run 2 rejoin 25 s after the end: **same pod reused**, video in **1.2 s**; 3/3. Old timer ignored.
  - Termination request at deadline +1 s, provider confirmation +2 s after the last call (+60 s rule), for every pod.
  - Run 3 second cold start from the same link: new pod (gen 3), video after **122.4 s**; 3/3; terminated at +60 s, confirmed.
  - Ledger: 3 pods, $0.071 + $0.143 + $0.058 = **$0.27** total. Nothing left running; no storage.
  - Not yet done: human real-mic test, mobile test, A/V offset and FPS numbers from this run, review clip. Cold start varies 2–7 min (bundle setup + model download).
- **Lip-sync + repetition fix (14 Dec, owner reported mismatch on long sentences and a repetitive look):**
  - Measured on a test pod (`fl04w3d2zuflg4`, RTX 4090 Secure, ~75 min, ~$1.1, deleted, 404 confirmed) with a 27.5 s Kokoro reply: mouth openness vs audio envelope peaked at +3 frames (mouth ~120 ms ahead of the voice), corr@0 0.02. With `--lip-delay 3`: peak at 0, corr@0 0.29. Browser A/V clock offset was already 5-14 ms (not the cause).
  - Speaking base was a 149-frame (6 s) clip; now `nancy_it2`: same Nancy, 57 s (frames 0-6 + LivePortrait idle segments 007/014/listening 002 + frames 7-148), prepared on the pod GPU (`prep_avatar.py --coords --device cuda`; face boxes computed locally with mmpose). `UAV_BASE=1` rolls back to `nancy_it`; `UAV_LIP_DELAY` tunes the delay.
  - Server fixes for long bases: silence prompts from 2 s (whisper max 30 s), forward-half silence render, row-wise distance matrices (the n^2 x pixels array needed ~50 GB).
  - Staging bundle `c9d2af77…` (98.8 MB, previous kept as `mt_bundle.prev-20261214.tgz`). Hosted test: pod created automatically, `nancy_it2` + lip-delay 3 confirmed in the pod log, video after 322 s, 3/3 (simulated mic), terminated at +60 s.
  - Day cap for starts raised to 8 for today's testing (owner approval); $3/day and $20/month unchanged.
- **Facial animation (14 Dec, owner: live Nancy must show real, context-fitting expressions like InfiniteTalk):**
  - Web survey of real-time talking-head models (vendor claims, sources in session notes): SoulX-FlashHead Lite (Apache-2.0 code/DiT, LTX VAE OpenRAIL-M) ranked first; Ditto second (needs InsightFace swap); FlashTalk-14B/LiveAvatar need 5-8x H100 (~$22-35/h, owner kept the $3/$20 budget).
  - Measured on RTX 4090 pod `gzdcjb4nc18cp0` (~42 min, ~$0.62, deleted/404): **Lite 0.225 s per 28-frame chunk (~124 fps) after a one-time ~33-154 s warm-up; Pro 2.05 s per chunk (~13.7 fps, not live on a 4090)**. Output 512x512, full face (smiles, brows, head motion, blinks) from one image + audio. Review clips: `Documents/UAvatar-private/flashhead/out/`.
  - InfiniteTalk emotion clips (warm/concerned/explain/excited, 311-346 frames each) rendered on RTX PRO 6000 pod `05fec6jq3ww8f7` (~59 min, ~$2.65, deleted/404) for the MuseTalk emotion-segment fallback (`segments` in avatar.json, walker stays inside the tagged segment).
  - **FlashHead Lite is now the staging live renderer** (owner approved, 14 Dec): `benchmark/flashhead/pod/fh_stream_server.py` speaks the MuseTalk wire protocol (backend/browser unchanged except the renderer name from `hello`); one continuous generator (silence = listening motion, TTS audio = speech), 24-frame chunks, 3-frame blend into speech, `--av-shift 2` (mouth led audio by 1-3 frames; with shift: lag ~0). Pod setup `setup_eval.sh` (FlashHead env + pinned HF weights `74d81686`, wav2vec2 `22aad52d`) ready in ~235 s on a test pod (`ub3gbwd7be6fqy`, deleted/404); live step 0.27 s / 24 frames (~90 fps), first frame 344 ms after audio.
  - Hosted test (simulated mic): pod created automatically, video after 262 s, "SoulX-FlashHead Lite (production)", 3/3 (7+5, context 24, interruption), browser 25 fps, A/V offset p95 11-13 ms, no late frames; terminated at +60 s, confirmed. Bundle `e4e52642…` (0.56 MB); MuseTalk rollback bundles kept (`mt_bundle.musetalk-it2-20261214.tgz`, `mt_bundle.prev-20261214.tgz`).
  - 14 Dec (owner feedback): video now fills the call window (`object-fit: cover`, face kept in the upper third), deployed and checked in the served CSS. Listening/idle is no longer FlashHead's near-still silence: an 11-clip LivePortrait idle library of the same 512 portrait (blinks, breathing, small head motion, soft smile; 3618 frames, rendered locally on the RTX 3050, $0) plays at 25 fps, with 6-frame crossfades into and out of speech (`--idle-lib`). Fake-renderer local test: idle 25 fps (was 17-18), 691/688 turn frames, ordered. Bundle `b557a9c1…` (11.9 MB) is active on staging. NOT yet run on a real GPU pod: today's start cap (8) is used up; the first call tomorrow is its first real run.
  - Cold start observed 262 s and 555 s (slow host: 2.7 min to SSH, 3.6 min warm-up); network-volume option proposed (~$3/month, ~2 min).
  - 14 Dec 14:14 IST: idle library verified on a real GPU (pod `53hnau50ihjqk3`: "idle library: 11 clips", video 248 s, 3/3, terminated +60 s; spend today $0.87). Owner raised today's start cap 8 -> 12 ("use karo aur"); back to 4 tomorrow.
  - 14 Dec 14:14 IST: owner asked that anyone with the staging link can video-call Nancy: new `ACCESS_OPEN=1` switch (server.py) set in staging; `/api/access` now returns `required: false`. Invite codes stay stored for re-enabling (remove ACCESS_OPEN). GPU caps unchanged ($3/day, $20/month, start cap, one call at a time).
  - 14 Dec 14:23 IST (owner screenshot: top of face cut by `cover`): live canvas now takes the window's shape and draws the WHOLE 512 frame centred, the rest filled with a blurred, darkened copy of the same frame (`liveAvatar.ts` draw()); CSS back to `contain`. Deployed (served JS checked); not yet seen in a live call by me.
  - 14 Dec 17:35 IST (owner: idle and speech look different; make the whole call uniform, more real): measured face detail (Laplacian var) portrait 222, idle 157-194, FlashHead speech 89-104 (colour equal within 2-4 levels). Added `Detail` to the FlashHead server: flow-warped portrait texture re-injected into each generated frame where it matches (open mouth/teeth keep FlashHead detail) + mild luma sharpen, thread pool ~20 ms/frame; idle clips colour-matched to FlashHead output at boot; JPEG q 92 for both. Local test with real FlashHead frames: speech detail 181-201 vs idle 194, flicker +11%, 691/688 frames ordered, first frame +~80 ms. Bundle `b5c11d98…` active on staging; NOT yet run on a GPU pod (today's 14 starts used: owner + open-link calls 14:24-15:27 IST; spend $1.25).
  - 14 Dec 17:55 IST, owner: "1080p tak kar do" + "limitless". HD: AI upscaler (Real-ESRGAN general-x4v3, BSD-3) tried and rejected (waxy skin). Instead `detail_hd.py` (DetailHD): every outgoing frame (idle and speech) enlarged to 1024 and given the REAL texture of the high-res portrait crop (presenter.png [51:891, 420:1260], 840 px native) by flow-warp, sent as WebP q80 (~67 KB/frame, ~13 Mbps, close to the old 512 JPEG). Idle library pre-rendered HD offline (`build_idle_hd.py`, 3618 frames, 240 MB, colour gain baked). Frontend decodes WebP. Bundle `ece0bc2c…` (264 MB). Hosted test: pod `bet0yiublnufvd` (32 vCPU, 28 HD threads), "SoulX-FlashHead Lite HD", video 280 s, 3/3, browser 25 fps, 0 late, A/V p95 11-13 ms; cost: audio->first frame ~770 ms (was ~300) and audio hold ~0.9-1.0 s (was 0.3-0.7 s), so replies start ~0.4 s later.
  - Limits (owner answers 14 Dec): $25/day, $200/month, starts cap effectively removed (1000), pod max 480 min; one video call at a time kept. Note: staging.env had been changed to $25/$700/1000 at 15:18 IST by someone else; month set to $200 per the owner's choice.
  - Open: owner real-mic + mobile review; Lite LTX VAE terms (Open-RAIL-M use restrictions) recorded; frame is 512x512 (letterboxed on wide screens).
- Limits now: $3/day, $20/month, 4 starts/day, approval until 2027-01-13. Kill switch: `private/live-gpu/disabled`.
- **GPU price read (14 Dec, catalog):** RTX 4090 Secure $0.89/h (EU-RO-1 MEDIUM); Community 4090 $0.34/h but stock NONE. Paid proof not started: needs approval.

## Version D render + STT accuracy (2026-12-12, 15:05–17:30 IST; local RTX 3050 only, no cloud spend)
- **Approval:** the owner approved local LivePortrait execution (probe, renders, library) on the RTX 3050. No pod, no volume, no production change.
- **Probe** (`benchmark/liveportrait/lp_probe.py`): anchor reconstruction mean abs diff 1.13 / 255; pixels outside the paste-back mask unchanged (max diff 2).
  Sheet: `UAvatar-private/idle-life-01/probe/probe_sheet.jpg`.
- **Defects found in the 10 s preview and fixed before the library:**
  - LivePortrait output is soft (256 px face): **detail transfer** added (`lp_face.py`): the anchor's lost detail is carried along the
    rendered motion by optical flow. Face sharpness (Laplacian var): anchor 177, raw LivePortrait 69, with transfer 107.
  - A smile parted the lips and showed teeth: **lip retargeting holds the lip opening** during smiles (`lip_hold=0.35`, chosen
    from `probe/lip_sheet.jpg`).
- **Speed / memory (local):** 365–390 ms per frame (fp16; fp32 598 ms; 97 % is `warp_decode`), 1040 MiB peak torch allocation.
  Not real time on the RTX 3050, so the library is rendered offline.
- **Library** (`build_idle_library.py`, 1 h 21 min): 36 segments, 492 s (idle 16 = 323 s, listening 12 = 147 s, thinking 8 = 21.6 s).
  Storage 27 MB MP4; in RAM 818 MiB as JPEG (12,292 frames, 68 KiB each); load time 73–75 s on WSL (/mnt/c).
  Listening is 2.45 min, slightly under the 2.8 min asked.
- **Post-reply hand-off fixed (Version D only, `lib_idle.py`):** the old settle walk over cached speaking frames showed lip
  movement for up to 1.2 s; a direct crossfade ghosted. Now: walk in the shorter direction (median 15 vs 29 frames) and stop only
  on a frame near the anchor **with open eyes** (`EYE_OPEN_TOL`), then a 10-frame crossfade. `still_idle.FADE` keeps variant C at 6.
- **Review videos** (`UAvatar-private/idle-life-01/review/`): `A_idle_60s_current_vs_improved.mp4`, `A_idle_60s_face_closeup.mp4`,
  `B_listening_30s_current_vs_improved.mp4`, `C_D_idle_60s_fullscreen.mp4`, `D_D_listening_30s_fullscreen.mp4`, `E_D_thinking_demo.mp4`,
  `F_OFFLINE_listening_to_speaking_preview.mp4` (OFFLINE: a saved MuseTalk reply, not a live renderer test).
- **Visual limits (honest):** no chest/shoulder breathing (needs neutral body footage); head motion is small (yaw range ~1–3°);
  after a reply there are still ~0.6–1 s of cached speaking frames (a blink, slightly parted lips) before the fade;
  speech start is a hard switch (no visible step in the preview, but real MuseTalk at other poses is untested).
- **STT accuracy ("Why" heard as "Bye"):** A/B on 144 synthetic clips (20 short words + 4 product sentences, 6 voices incl. Hindi-accent):
  current (prompt always, beam 1) 129/144; small.en 105/120 and 3× slower (rejected); **prompt only above 1.6 s + beam 5: 138/144**,
  same median time (~540 ms CPU). The product-term prompt made base.en invent continuations on short words ("What?" → "What the...").
  Applied in `speech.WhisperSTT` (also used by the pod speech worker) + term fixes (lone "by" → "Bye", "you boss" → "UBOSS").
  The exact "Why"→"Bye" mishearing was not reproduced with synthetic voices; a real-mic check is still needed.
- **Mic capture:** already uses browser echo cancellation, noise suppression, AGC and a windowed-sinc 16 kHz resampler; the gap to
  Google/OpenAI is the recognition model, not capture.
- **Voice-call latency:** Kokoro int8 is not faster on CPU (771 vs 791 ms, 4 threads): rejected. Remaining levers need approval:
  deploy the speculative start to production (~0.3 s), and/or hosted Groq Whisper (faster + more accurate than CPU base.en).
- **Billing (read-only):** the $3.29 is pod `ybri3tsbcypmpw` (14:18–14:36 IST, 250 GB disk, $3.2932), not created by this session.
  68.33 → 64.18 = svs4 $0.8595 + ybri $3.2932. Foreign volumes cost $0.055/h ($1.32/day). Balance at 15:50 IST: $64.07.
  Note: `UAvatar-private/deploy/billing-reconcile-20261212.md`.
- **Tests:** test_units 55/55, test_avatar 34/34, test_hosted 40/40, fixture_call PASS, language_call PASS, test_lib_idle PASS.
- **Live rehearsal with `--idle-lib`** (fake speech renderer, local CPU backend, simulated mic): run 1 (shortened silences) 20 ok,
  1 Groq `llm_not_english` false positive on q03 (offline Whisper heard it correctly) + 4.6-min artefact; **run 2 (defaults) 23/23**,
  19/19 answered, interruption 214 ms, median 2.43 s (CPU STT), word accuracy 95 %. Idle stream 40 ms median interval (p95 42 ms):
  the library does not disturb speech or playback. Video: `review/G_rehearsal_fake-speech_D-idle_received-stream.mp4`.
- **Found:** `mt_stream_server.py` exits if a client disconnects during the hello (BrokenPipe in `Session.run`); a stray TCP probe killed
  the local fake server. Not fixed yet.

## Alive idle / listening (owner brief 2026-12-12, from 14:42 IST): in progress, local only
- **Owner mic test (14:00 IST):** the owner was satisfied overall; the remaining issue is that the idle looks like a photograph apart from the blinks.
- **GPU pod `svs4cfvehrh998`:**
  - deleted at 14:43 IST: `get-pod` returns 404 and `list-pods` is empty;
  - staging is down, its route is removed (hosts back to 8) and the pod key is shredded;
  - the other sites match the baseline.
- **Billing:** expected pod cost about $0.86 (58 min at $0.89/h). The account balance fell from $68.33 (13:45 IST) to $64.18 (14:43 IST). The hourly billing records did not yet cover 08:00–09:00 UTC, so the difference is unexplained; recheck it.
- **Rollback:** variant C files and bundle (sha `fe425ca1ebfbf08e`) are copied to `Documents/UAvatar-private/rollback/idle-C-still-20261212/`.
- **Variant D implemented (code):**
  - `benchmark/liveportrait/lp_face.py`: offline LivePortrait renderer, no InsightFace;
  - `idle_behaviour.py`: behaviour engine;
  - `build_idle_library.py`: library builder;
  - `pod/lib_idle.py` and `mt_stream_server.py --idle-lib`, plus the `b'S'` state message;
  - backend: `live_avatar.presence` and `Conversation.avatar_presence`;
  - `tools/idle_review.py`: side-by-side review clips.
  - Details and limits are in `docs/LIVE_REALISM_PLAN.md` §6.
- **Local environment:**
  - WSL `/home/nancy/lp` contains LivePortrait commit 9b294b3, torch 2.3.1+cu121 on the RTX 3050, and the MIT weights (608 MB; hashes in `/home/nancy/lp/weights.sha256`).
  - The InsightFace models were excluded.
- **Tests:**

  | Suite | Result |
  |---|---|
  | `test_units` | 53/53 |
  | `test_avatar` | 34/34 |
  | `test_lib_idle` (mock library: chaining, no repeat in the last 4, timely state switch, crossfade, post-reply landing) | PASS |

  - Behaviour-engine statistics: blinks 12–17 per minute, eye contact 97–100 %, yaw autocorrelation at 5/10/20 s about 0.
- **Not done yet:**
  - The first LivePortrait render on Nancy's anchor (the probe run was blocked by the tool permission check and is waiting for the owner).
  - The library build, the review clips A and B, and the visual review.
  - Clips C–F need real MuseTalk speech: either a GPU staging session (needs approval) or a local MuseTalk setup on the RTX 3050.
- **Limitations:**
  - No chest or shoulder breathing without new neutral footage (plan and estimate in §6).
  - A possible small pose step at speech start.

## GPU staging retest of the fixes (2026-12-12, from 13:45 IST; approved: one RTX 4090 Secure, EU-RO-1, max 75 min / $1.20)
- **Pod `svs4cfvehrh998`:**
  - created 13:45:17 IST, $0.89/h, no volume;
  - setup took 54 s (EVAL_READY);
  - in-pod guard deletes it at 14:58 IST; a local wake-up is set for 14:50 IST.
- **Staging:**
  - rebuilt from the current source; new pod key; route re-added;
  - the other sites match the baseline.
- **GPU check:**
  - Whisper on `cuda`, Kokoro on `CUDAExecutionProvider`, MuseTalk listening idle rendered in 6.1 s;
  - still idle: anchor 6, blink ECC 0.99–0.90.
- **Full browser test** on real GPU, `verify-conversation.mjs`, SIMULATED mic: **23/23**.

  | Measure | Result |
  |---|---|
  | Questions answered audibly | 19/19 |
  | False replies in 60 s + 30 s silence and noise | 0 |
  | Interruption | 225 ms |
  | Speech end → audible | **median 1.75 s, P95 2.41 s** (target median 1 s: not met) |
  | STT median | 180 ms |

- **Pause-then-continue:**
  - Fixed while the pod was running: merge if the browser has not started the reply, or started it less than 1.5 s earlier (`MERGE_WITHIN_S`).
  - Last run: every question was heard whole and answered once.
  - With the 1.2 s pause Nancy starts replying briefly and stops when the caller continues (shown as 4/5 by the strict test).
- **Kokoro speed A/B** (GPU clips, smoothed lips): 0.95 had more flutter in 3 of 4 texts; 0.90 was mixed; mouth peaks/s unchanged. **1.0 kept.** Video: `realism-ab-01/lip/kokoro_speed_1.00-0.95-0.90_pbm_then_long.mp4`.
- **Idle stream (rehearsal capture):** 24.99 fps while idle (median 40 ms, p99 55 ms). The earlier 21.3 fps counted the speech gaps.
- **Speculative reply start (latency fix, 14:00–14:31 IST):**
  - Breakdown before the fix (GPU staging medians):

    | Stage | Median |
    |---|---|
    | Endpoint wait | 601 ms |
    | STT | 172 ms |
    | Groq first token | 271 ms |
    | Kokoro first chunk | 236 ms |
    | Sent → audible | ~400 ms |

    The ~220 ms first-frame hold is mostly the VPS↔EU-RO-1 tunnel round trip; the pod itself renders the first frame in about 80 ms.
  - Change:
    - VAD emits `speech_pause` at 300 ms of silence and `speech_resume` when speech returns.
    - At the pause, the backend starts STT → LLM → TTS but holds every outgoing message (captions, audio, state) until the 600 ms endpoint confirms the turn.
    - If the caller speaks again first, the turn is dropped silently and any carried audio is restored.
    - Endpoint behaviour is unchanged, so speech is not cut early.
    - Files: `backend/uav_backend/vad.py`, `backend/uav_backend/conversation.py` (`SPEC_PAUSE_MS`, `on_speech_pause`, `drop_speculative`, `commit`, `turn_send`, `await_commit`, `spec_lead_ms` metric, cancel and speculation log lines).
  - Full GPU browser test after the change (SIMULATED mic): **23/23**.

    | Measure | Before | After |
    |---|---|---|
    | Speech end → audible, median | 1752 ms | **1443 ms** |
    | Speech end → audible, P95 | 2407 ms | **1839 ms** |
    | Interruption | 225 ms | 247 ms (close to the 250 ms limit) |

  - The 1 s median target is still not met. The remaining gap is the endpoint, the tunnel round trip and the model times.
  - Pause scenario (5 cases):
    - Every split question was merged and answered once.
    - The 1.2 s pause case still lets Nancy start briefly before stopping, so the strict check reports 4/5.
    - In one earlier run, one carry was lost (turn 7, no metrics). The cause was not identified, and it did not recur after the cancel logging was added. **Open item.**
  - Test-harness fix: `verify-conversation.mjs` now waits for the final `answered`/`asked_repeat` turn instead of the first "listening" state.
  - A deploy at about 14:23 IST briefly shipped a syntax error to staging (fixed and redeployed within about 2 min; production was not affected).
- **Owner physical-mic test:** pending.

## Owner recording 2026-12-12 11:28 IST: missing replies, idle realism (local work; GPU pod terminated 11:37 IST)
- **Pod `aqbmrl4hud39h7`:** terminated at 11:37 IST. RunPod confirmed: get-pod 404, no pods, no new volume; balance $68.53. Staging was stopped, its route removed and its pod key shredded; the other sites match the baseline. **GPU spend about $0.84** (cap $1.20).
- **Root cause of the missing replies** (backend metrics of the owner's call):
  - The caller paused for more than 600 ms, the turn was endpointed, and the caller then kept talking. This counted as a "barge-in" and cancelled the turn while Whisper was still transcribing, so the first part was lost entirely. Turns 1 and 2 lost 5.8 s and 11.2 s of speech.
  - The text of parts already transcribed was dropped when the next fragment was unclear. The result was "Sorry, I didn't catch that".
- **Fix:**
  - The audio of a turn cancelled before Nancy said anything is merged into the next utterance and transcribed again in one pass.
  - Short or barely voiced unclear fragments (under 1.0 s or under 500 ms voiced) are ignored silently.
  - Every turn now logs its outcome, voiced ms, merged seconds, the session tag and no_speech_prob.
  - Capture worklet: 63-tap anti-alias low-pass before the 16 kHz resampling. Measured: +2 dB fidelity, Whisper unchanged, so this was not the cause.
  - The live banner no longer says "still portrait".
- **Tests:**
  - test_units 53/53, test_avatar 34/34, test_hosted 40/40, fixture_call PASS.
  - New browser test `scripts/verify-conversation.mjs` (owner's 12 scenarios; SIMULATED mic, synthetic Kokoro voices, real VAD/Whisper/Groq/Kokoro, local CPU):

    | Run | Result |
    |---|---|
    | Pause scenarios, old logic | **1/5** (bug reproduced) |
    | Pause scenarios, fixed logic | **5/5** |
    | Voice call | **23/23**; 19/19 questions answered audibly; 0 false replies in 60 s + 30 s silence and with noise; interruption 183 ms |
    | Live video rehearsal (fake speech renderer + real new idle) | **23/23**; interruption 205 ms |

  - Latency (local CPU STT): median 3.0 s (voice) and 3.5 s (rehearsal). The GPU staging figure was about 1.7 s. The 1 s target is not met.
- **Idle:**
  - No neutral source footage exists. The only InfiniteTalk clips (3, about 17 s) all show Nancy speaking.
  - New fallback `pod/still_idle.py` with flags `--idle-still 6`, `--blink-frames`, `--speech-forward`:
    - holds the calm frame 6 (closed lips);
    - adds real blinks from frames 124–127 (ECC-aligned, irregular, 14/min);
    - adds breathing and drift of 1 px or less on the person only;
    - settles back after replies.
  - Speech frames now follow a forward-only path, with no ping-pong reversal.
  - Offline 60 s: mouth-region motion 6.1 → 0.17; periodicity r 0.80 → 0.12–0.27; tick 10.5 ms median.
  - Rehearsal idle stream: 40 ms median interval, p95 49 ms, but an overall 21.3 fps (gaps need a check).
- **Videos:** `UAvatar-private/realism-ab-01/idle/idle_60s_A-pingpong_B-walker_C-still.mp4`, `idle_C_face_closeup_30s.mp4`, `conversation-live/live-rehearsal-after-call.mp4` (rebuilt received stream, with sound).
- **Not done:**
  - real MuseTalk lip comparison on GPU of Kokoro 1.0 / 0.95 / 0.90 (clips rendered, analysis pending);
  - a GPU staging retest of the new idle;
  - the owner's physical-mic test;
  - neutral-footage generation (needs approval).

## Hosted staging evaluation: real GPU live video call (2026-12-12, 10:41–11:54 IST)
- **Approved scope:**
  - one RTX 4090 Secure pod in EU-RO-1, at most 75 min, at most $1.20, temporary storage only;
  - isolated staging on the VPS.
- **Staging:** https://<staging-host>
  - compose project `uavatar-live-staging`, port 172.16.1.1:8797, with its own access code, secret and `MAX_CALLS=1`;
  - an SSH tunnel sidecar with a key made for this pod;
  - DNS A record appended;
  - a gateway route added only for this host, through `deploy/hostinger/staging_route.py` (backup, validate,
    host-set check);
  - Let's Encrypt certificate issued.
  - The other sites match the baseline. Production (`uavatar-live`, :8795) and Avtar were untouched.
- **Pod `aqbmrl4hud39h7`:**
  - created 10:41:10 IST, $0.89/h, no volume;
  - no RunPod key on the VPS: the pod is managed through the connector;
  - setup took 38 s. A bug in my wait loop then wasted about 10 min.
- **Shutdown safeguards:**
  - The `create-pod` tool has no `stopAt` field, so there is no provider `stopAt`.
  - Independent safeguard: an in-pod timer deletes the pod through RunPod's API with the pod-scoped key at
    11:54:10 IST.
  - A local wake-up timer at 11:48 IST.
- **Real pipeline verified on GPU:**
  - Whisper base.en on `cuda`; Kokoro on `CUDAExecutionProvider` (the worker refuses to start if it falls back to
    CPU); MuseTalk 1.5 on `cuda:0`, fp16.
  - VRAM: speech 1640 + MuseTalk 12080 MiB = **13.7 GB of 24.5 GB**.
- **Automated hosted runs** (SIMULATED mic):

  | Measure | Result |
  |---|---|
  | Checks | 6/6 and 7/7 |
  | Every reply released by its first frame | yes |
  | Frames drawn | 97–100 % |
  | Speech end → audible | median ≈ 1.69 s, range 1.52–2.39 s |
  | Interruption stop | 421 ms (half-speed idle run), 246 ms (variant C) |

  - Stage times: endpointing about 600 ms, Whisper GPU about 170 ms, Groq first token 215–440 ms, Kokoro GPU
    about 230 ms.
  - **Targets not met:** median ≤ 1 s, and interruption ≤ 250 ms (it was over 250 ms in one run).
- **Owner's physical-mic test (first round):** the owner reported:
  - Nancy's face and lips kept moving before the conversation;
  - after replies she still looked as if she were speaking;
  - later, slow motion, repetition, and lips that were too fast.
  - See `docs/LIVE_REALISM_PLAN.md`. **Not accepted.**
- **Realism work:**
  - Measured root causes: slow motion came from my own half-speed idle; repetition from the 6-s ping-pong base;
    "rushed lips" from MuseTalk per-frame flutter, not timing or TTS pace.
  - Variant C (forward-only idle walker plus lip smoothing) is on staging since 11:23 IST.
  - Videos are in `UAvatar-private/realism-ab-01/`.
  - Emotional facial animation is NOT implemented.
  - Natural listening and expressions need new neutral footage (priced plan in the doc; not approved).
- Logs (timings only, no transcripts or audio): `UAvatar-private/deploy/staging-eval-01/`.

## Live Video Call, milestone L1: latency diagnosis + first-chunk fix (2026-12-12, local, no GPU spend)
- **Matched A/B:**
  - Same prerecorded WAVs, Groq `openai/gpt-oss-20b`, Kokoro af_heart, chunking and warm-up.
  - Voice-only and video-path blocks were alternated in ABBA order, 4 rounds × 6 turns, n=28 per mode.
  - The video path used the **FAKE renderer**: same JPEG relay load, not MuseTalk.
  - Data: `UAvatar-private/latency-ab-01/`.

  | Stage (median) | Voice-only | Video path |
  |---|---|---|
  | Endpointing | 611 ms | 611 ms |
  | Whisper | 725 ms | 800 ms |
  | Groq first token | 454 ms | 417 ms |
  | Kokoro first chunk | 1738 ms | 1779 ms |
  | Avatar hold | — | 49 ms |
  | Browser output | 52 ms | 52 ms |
  | **Speech end → audible** | **3.51 s** | **3.78 s** |

- **Cause of yesterday's "slower TTS":** first-chunk length and run variance, not backend load.
  - At equal length Kokoro is the same in both modes (50–59 chars: 1641 vs 1612 ms).
  - With identical fixture text (18 chars) the video path is ~9 % slower on TTS and ~75 ms slower on STT. That is
    the real relay-load cost.
- **The main delay:** the first TTS chunk was the whole first sentence (median 58–60 chars, up to 116), and CPU
  Kokoro costs ~0.9 s fixed plus ~26 ms per char.
- **Targeted change** (`speech.SentenceChunker`): the first chunk ends at the first sentence end or clause break
  (`, ; :` or a dash) after 16 chars, or at a word boundary after 48 chars. Later chunks are unchanged.
  `UAV_FIRST_CHUNK=legacy` restores the old behaviour, for A/B only.
- **Before/after A/B** (alternating legacy/clause, Groq; P95 exploratory):

  | Path | Legacy | Clause | Exploratory P95 (legacy → clause) | n (legacy/clause) |
  |---|---|---|---|---|
  | Video, speech end → audible | 3.97 s | **3.31 s** | 4.39 → 3.44 s | 12/12 |
  | Video, Kokoro first chunk | 1871 ms | 1358 ms | — | 12/12 |
  | Voice, speech end → audible | 3.23 s | 3.20 s | 4.32 → 3.49 s | 6/7 |

  - The voice legacy sample happened to have short replies; the gain shows on long openers.
  - Pacing: 1 in-reply gap of 123 ms in 10 clause turns, none in legacy. English-only gate and interruption were
    unchanged (183–211 ms).
  - Both A/B runs were cut short by power cuts; the analysis skips the truncated lines.
- **Network (measured, read-only ping):**
  - VPS (India) → EU-RO-1 pod host: **142 ms RTT**, against 250 ms from the owner's PC through SSH.
  - India DCs (AP-IN-1/2) offer only H100 today.
- **Licences:** `docs/LICENSING_LIVE_VIDEO.md`. A commercial release is **not cleared**: the MuseTalk training data
  (HDTF + private) and a face-parse checkpoint trained on CelebAMask-HQ (non-commercial) need legal review.
- **Built, offline-tested, not deployed:**
  - `docs/LIVE_VIDEO_CALL_DESIGN.md`.
  - `gpu_manager.py`: on-demand RunPod pod; day/month caps, idle 2 min, lifetime cap + RunPod `stopAt`, own-pods
    only. Tests 22/22, fake API.
  - `live_provider.py`, `remote_speech.py` + pod `speech_worker.py`: GPU Whisper/Kokoro with CPU fallback.
  - Listening idle loop in `mt_stream_server.py`: MuseTalk on silence over the base, cached.
  - Pod `boot.sh` / `setup_volume.sh`.
  - Frontend: "Live video call" option and status chip.
- **L2 Live Video Call mode wired** (local, FAKE renderer = same frame load, not MuseTalk):
  - `/api/access` reports `live_video`; the "Live video call" option starts the live renderer. Voice Call and
    delayed Video Replies are unchanged; voice mode no longer auto-attaches the renderer.
  - Browser run: 7/7 checks; every reply released by its first frame; frames drawn ≥ 97 %; interruption stop 203 ms.
  - **Renderer killed mid-call:** the call continued. Nancy switched to the still portrait with the honest banner,
    and turns 2–5 replied in voice (2.96–3.23 s, no 3 s hold). The UI change is the expected fallback.
  - Fake-renderer tag shows "rehearsal" once (it used to repeat "FAKE renderer").
- **L5 speech worker rehearsed** (`speech_worker.py --cpu`, same code path as the pod; CUDA itself untested):
  - Remote STT ~725–755 ms, remote TTS ~0.9–1.0 s on CPU.
  - Dead port: falls back to the local models.
  - Full live call through the worker: 6/6.
  - Metrics label the worker device honestly (`worker:cpu`, `worker:cuda`, `local cpu`); before this fix they
    wrongly said "gpu".
- Pacing metric added: the browser reports in-reply silent gaps (`playback_gap_ms`).
- `pod/build_bundle.sh` now also ships the speech worker, boot/volume scripts, the backend speech code and
  Whisper base.en + Kokoro with sha256. Bundle 470 MB, sha check OK.
- **L3 listening idle loop verified on CPU** (real MuseTalk 1.5, local WSL, no GPU):
  - 298 frames rendered in 629 s and cached. On a GPU this is expected to take seconds; not measured yet.
  - Mouth-dark fraction (raw talking base → listening): median 0.041 → 0.020, p90 0.143 → 0.029, so the mouth
    is mostly closed.
  - Blinks and head motion are kept (frame-to-frame change 1.95).
  - Residual: the eyebrow and expression motion of the talking base remains.
  - Picture: `UAvatar-private/musetalk-test-01/listening_idle_vs_raw.jpg`.
- **RunPod read (2026-12-12 ~10:31 IST):**
  - No pods are running.
  - RTX 4090 Secure costs $0.89/h; availability HIGH in EU-RO-1.
  - Network volume in EU-RO-1 costs $0.09/GB-month.
- **Next step, waiting for approval** (no spend, no VPS change until then): one priced end-to-end GPU test from a
  VPS staging port (see the chat report).
- Regressions: units 47/47, hosted 40/40, avatar 34/34, gpu manager 22/22; verify:voice 18/18; verify:video 20/20
  (fixture); tsc clean.

## MuseTalk 1.5 live-avatar GPU test: done (2026-12-12, 08:43–08:55 IST)
- **Pod `d58yffc710uas9`:**
  - RTX 4090, Secure, EU-RO-1, $0.89/h. Community create failed for capacity.
  - Created 08:43:03 IST, terminated ~08:55 IST.
  - `get-pod` returns 404 and `list-pods` is empty.
  - **Estimated cost ~$0.18. With the 2026-12-11 attempt, about $0.21 of the $1.20 cap.**
- **Setup:** bundle sha256 matched after scp. Setup took 37 s (code pin `c7513c27`; weights sha256 OK).
  - Models load in 5.4 s; warmup takes 0.6 s.
  - Fix: warmup indexes latents modulo frame count (the still-portrait avatar has 2 frames).
- **GPU probe** (7.08 s reply): first frame 135 ms after audio, generation 48 FPS (~1.9x real time), 177/177 frames in order.
- **Browser, simulated mic, Groq, MuseTalk via SSH tunnel India→EU-RO, RTT ~250 ms:**
  - Initial check 7/7 (reply with sentence pause, then interruption). Repeat 12 turns, 6/6 checks.
  - Every reply was released by its first frame (no 3 s fallback).
  - Delivered 24.9–25.2 FPS; frames drawn ≥99% of expected.
  - A/V draw offset: mean 5–8 ms, per-turn p95 ≤13.5 ms.
  - Interruption to playback stop: 197–208 ms (n=4); video stopped ≤6 ms after audio.
- **Matched times** (speech end → first audible, medians; P95 is exploratory, n=15–18):

  | Run | Median | Exploratory P95 |
  |---|---|---|
  | Voice+video | 3.91 s | 4.22 s |
  | Voice-only, same morning | 2.99 s | 3.78 s |

  - Added ≈ +0.9 s.
  - Of that, ~0.33 s is the avatar hold (pod first frame ~77 ms plus ~250 ms network round trip).
  - The rest is slower TTS in the avatar runs (median 1.74 s vs 1.27 s). Its cause is not isolated: it may be local backend contention or TTS variance.
- **Visual** (side-by-side vs hosted-test-02):
  - Identity holds; teeth are white, not green; lips close fully.
  - The lower face (256 px crop) is softer than InfiniteTalk.
- **Saved:** clips, logs, archive (sha `9311bc1d…`) and side-by-side PNG/MP4 in `UAvatar-private/musetalk-test-01/`.
- **Unchanged:** the hosted site and the production renderer. `LIVE_AVATAR` is off by default.
- **Regression after the change:** tsc clean; test_hosted 40/40, test_units 42/42, test_avatar 34/34; verify:voice 18/18; verify:video 20/20 (fixture renderer).

## MuseTalk 1.5 live-avatar test: prepared and rehearsed; GPU run paused by the user (2026-12-11, ~18:52 IST)
- **Pod `lquit8lwalevas`** (RTX 4090 Secure, $0.89/h, EU-RO-1):
  - Created 18:50:24 IST. Community had no stock, and its create failed for capacity.
  - The user asked to stop for today, so it was terminated about 2 min later, before setup.
  - `get-pod` returns 404 and `list-pods` is empty. **Estimated cost about $0.03.**
- **Licences checked** for the exact weights:
  - UNet: "available for any purpose, even commercially", with the HDTF caveat.
  - VAE: MIT. whisper-tiny: Apache-2.0. DWPose: Apache-2.0 tag.
  - face-parse: MIT repo. resnet18: BSD. S3FD: BSD repo.
  - Several of these have no weight-specific text, but nothing restricts evaluation. The LatentSync syncnet (OpenRAIL++) is not needed and not downloaded.
- **Pins:**
  - MuseTalk code `c7513c27`.
  - HF revisions and sha256 are in `~/uav-mt/src/models/hf_revisions.json` and `weights.sha256` (WSL).
- **Avatar prepared locally** (WSL CPU, official v15 preparation):
  - InfiniteTalk base clip `20261211-155810` (5.96 s, ping-pong, 298 frames), face box 142×176.
  - A still-portrait control.
  - No clean neutral InfiniteTalk segment exists; every clip of Nancy is a talking clip.
  - hosted-test-02 is kept as the visual reference.
- **Real MuseTalk on CPU** (pod-mirror env: torch 2.8, diffusers 0.30.2, transformers 4.39.2): 177/177 frames, in order, clip saved. On a first look identity holds and the teeth are not green, but the mouth opens less than InfiniteTalk.
- **New code:**
  - `benchmark/musetalk/` (prep, streaming server, probe, pod setup, bundle).
  - `backend/uav_backend/live_avatar.py`, wired in with `LIVE_AVATAR=musetalk`. It is off by default; hosted is unchanged.
  - `frontend/src/session/liveAvatar.ts`: audio held until the first frame, frames drawn on the audio clock, per-turn stats.
  - `scripts/verify-live-avatar.mjs`.
- **Rehearsal** (FAKE renderer through the real call UI, compact bundle sha `b1f413fe…`): 7/7.
  - Hold 44–52 ms, delivered 24.3–25.0 FPS, offset ~6 ms, interruption 200–210 ms.
  - The interrupted clip is saved.
- **Voice-only baseline** (local backend, Groq, simulated mic, n=15): speech end → first audible 2516–3198 ms, median ~2740 ms. Interruption 193–201 ms (n=3).
- **Regression:** tsc clean; test_hosted 40/40, test_units 42/42, test_avatar 34/34.
- **Next:** repeat the same approved run (same caps: $1.20 / 75 min). Everything is staged in `UAvatar-private/mt-pod1/`.

## Real-time video call: shortlist and first GPU test proposed (2026-12-11, no Pod, nothing changed in production)
- Plan: [REALTIME_CALL_TEST_PLAN.md](REALTIME_CALL_TEST_PLAN.md).
- **Shortlist:** A = SoulX-FlashHead Pro (RTX 5090, lossy accel); B = MuseTalk 1.5 lips on an InfiniteTalk base loop of Nancy, served like LiveTalking (WebRTC, interruption).
- **Recommended first:** B, on an RTX 4090. Community $0.34/h, Secure $0.89/h, stock LOW (read today). Estimate ~60 min ≈ $0.34. Proposed cap 75 min / $1.20. Waiting for approval.
- **Blocker:** the hosted voice path alone takes 2.35–2.97 s from speech end to first audio (n=3). A ≤1.0 s end-to-end target therefore also needs voice-pipeline work. The GPU test can gate only the latency the renderer adds (≤0.25 s typical).
- **Primary sources re-read today:**
  - FlashHead README, HF card and issues. The README contradicts itself: 1× 5090 lossy is real-time, but the same README says two 5090s are needed.
  - MuseTalk README/HF: the HDTF commercialization caveat.
  - LiveTalking README: Apache-2.0, WebRTC, interruption, musetalk 72 fps on a 4090.
  - "Ampixa talkinghead": no primary source found, so excluded.

## Hosted InfiniteTalk Video replies test PASSED on the live URL; route made durable (2026-12-11, 17:20–17:55 IST)

### Hosted video test
- **Mic and result:** the test used a synthetic mic (scripted WAV) in headless Chrome against https://uavatar-live.ubossai.com, with access code and Video replies on. Nancy's real InfiniteTalk reply played in that browser's call screen with its own audio. `verify-hosted.mjs video` passed 10/10.
- **Turn:**
  - Q: "Hi, Nancy. What can you help me with today?"
  - A: "Hi! I can help you with information about UAvatar‑Live, UBOSS, UCXO, or anything else you need. What would you like to know?"
- **Clip:**
  - 896×448, 25 fps, 177 frames, 7.08 s, H.264 + AAC.
  - Both streams start at 0, and the soundtrack is the reply WAV.
  - In the browser: unmuted, 61,912 audio bytes decoded, played to the end.
  - Frames show mouth movement. Lip sync was not scored by a tool.
- **Timings:**
  - Speech-end → video playing: **532.0 s**.
  - Speech-end → render submitted: 2.9 s.

  | Render step (528.7 s total) | Time |
  |---|---|
  | Upload VPS→pod | 13.1 s |
  | Generate | **488.3 s** (3 clips × 4 steps × ~27 s) |
  | Download | 16.4 s |

  - Peak VRAM 41.75 GB. Worker load 239.8 s.
- **Isolation on the real clip:**
  - Another visitor with a valid code gets 404.
  - A visitor without a code gets 401.
  - The link returns 404 after the call ends.
  - The job ID is unique (`uav-20261211-121032-8d008e-t001`).
- **Pod `m0em0hzsu168dd` ("uav-it-hosted-test-02"):**
  - Community: stock read "NONE" and create failed for capacity, so I used Secure at $2.69/h.
  - Created 17:27:33 IST. Setup 238 s (env + checksummed weights, WEIGHTS_OK). READY at 17:40 IST.
  - Terminated about 17:50 IST, after about 22.6 min. `get-pod` returns 404.
  - **Estimated cost about $1.02** (GPU $1.01 + disk). RunPod billing had not posted yet.
- **Before the pod:**
  - Price and stock were read.
  - `delete-pod` was available.
  - The test flow was rehearsed locally with the fixture renderer.
  - The VPS→pod SSH and file round-trip were checked from inside the container.
- **After the test:**
  - Video replies is OFF again (`VIDEO_RENDERER=none`, test override removed).
  - The pod key was shredded on the VPS.
  - The live voice test passed again (16/16).
  - Other sites match the baseline.
  - The `nancy-p10-bench` pods were untouched.
- **Saved (`UAvatar-private/video-replies/hosted-test-02/`):**
  - `vps/`: clip, job, outcome, server.json, worker tail, full backend log.
  - `pod/`: setup, weights, pip freeze, worker command, full `it_server.log`.
  - Frames.
  - Test log `UAvatar-private/deploy/live-test-video.log`.
- **New files:** `deploy/hostinger/compose.video-test.yml` (an override used only for an approved test), and `verify-hosted.mjs` mode `video`.

### Durable gateway route
- `uavatar-live-gateway-check.timer` (systemd, every 120 s, enabled at boot) runs `ensure_gateway_route.py`. It does nothing when the route exists; otherwise it appends only this host block, validated.
- This is the same pattern as Gloviaa's `gloviaa-gateway-check.timer`. No shared rebuild, and no other route is touched.
- Not tested against a real gateway rebuild: I did not rebuild UBoss.

## LIVE private pilot: https://uavatar-live.ubossai.com (2026-12-11, 17:21 IST)

### What is live
- English **Voice call** on the Hostinger VPS (`srv2005629`), without the Windows PC:
  - the frontend, plus the API and WebSocket on the same HTTPS origin;
  - Whisper base.en and Kokoro on the VPS CPU;
  - Groq called from the backend only;
  - Nancy's portrait served from the VPS.
- **Video replies is shown but switched off.** `VIDEO_RENDERER=none`, and the app has no way to create or start a GPU.

### Service
- Container `uavatar-live-web-1`:
  - compose project `uavatar-live`, under `/srv/uavatar-live`;
  - healthy, about 610 MiB;
  - read-only root, `cap_drop ALL`;
  - listens on `172.16.1.1:8795`. The public port is closed.
- Survives a reboot: Docker and containerd are enabled at boot, and the container has `restart: unless-stopped`. After `docker restart` it was healthy again in 6 s. Models load in about 2 s.
- **HTTPS:**
  - Let's Encrypt certificate for `uavatar-live.ubossai.com` (valid to 2027-03-11). HTTP redirects to HTTPS (308).
  - The route is in `ubossai-gateway-1`, added with `ensure_gateway_route.py`.
  - The diff was reviewed by dry run before it ran: append-only, 18 lines, `caddy validate` passed.
  - Backup: `/srv/uavatar-live/gateway/Caddyfile.backup-20261211-114008`.
  - `ucxo-edge`, the other routes and the other DNS records are unchanged.
  - Existing sites match the baseline right after the change and again at the end: ubossai 200, app 307, api 404, chiefagent 200, avatar 303, gloviaa 200, admin 200, logistics 200, app.ucxo.ai 200, meet.ucxo.ai 200.

### Access control
- An access code is required; the server holds only its hash. The code is in `Documents/UAvatar-private/deploy/pilot-access-code.txt`.
- Visitors without the code:
  - the clip route answers 401;
  - the WebSocket stream is refused;
  - empty and wrong codes are refused.
- The cookie is `HttpOnly; Secure; SameSite=Strict`.
- Clips are bound to the visitor's own access session, and the call drops their links when it ends. Another visitor with a valid code gets 404 for someone else's clip (`test_hosted`).

### Checks on the live URL (headless Chrome, SIMULATED microphone: scripted WAV files)
- **single: 16/16.** Covers:
  - a secure context;
  - Voice call as the default, with Video replies disabled;
  - the AI disclosure is visible;
  - the portrait loads from the VPS;
  - transcript → Groq → Kokoro;
  - interruption, then the interruption is answered as the next turn;
  - end call returns the server to 0 active calls;
  - no page errors.
- **Server metrics on the VPS:** speech-end → first audible **2.35 / 2.55 / 2.97 s**.

  | Step | Time |
  |---|---|
  | Wait for end of speech | 0.60 s |
  | STT | 0.71–0.76 s |
  | First Groq token | 0.45–0.53 s |
  | First TTS | 0.41–0.93 s |

  On barge-in, Nancy's voice stopped **270 ms** after the interruption began (interrupt sent at 191 ms); 2 queued chunks were dropped.
- **busy 2/2 (MAX_CALLS=1):** a second caller sees "Nancy is in another call right now", and the first call is unaffected.
- **pair 6/6 (MAX_CALLS=2):** two calls at once, and each sees only its own words.
  - Speech-end → first audio was 2.43 s and 3.34 s. The second call waits for the shared STT/TTS (STT 1.01 s, TTS 1.25 s).
- **Pilot limit set to MAX_CALLS=2.** Three or more calls are not tested.
- Logs: `UAvatar-private/deploy/live-test-{single,busy,pair}.log`.

### Code added for hosting
- Clip ownership, with token drop at call end.
- Server-wide `BoundedRenderer`: 1 render running and `VIDEO_MAX_WAITING` (1) waiting; anything beyond that gets "busy"; a waiting job can be cancelled.
- Unique session tags with a random suffix, so two calls never share job IDs or folders.
- `MAX_CALLS`.
- `/api/access` reports `calls_available`.
- Refusal messages for users: busy, access expired, time limit.
- `HEAD` requests are supported.
- Production text no longer mentions localhost.
- The Video replies notice says the expected wait is about 5–6 minutes per reply.
- Docker build: `curl` has stall and total timeouts. The first VPS build hung on a stalled download; I stopped that build of my own by its PID.

### Regressions
- `test_hosted` 40/40.
- `test_video_replies`, `test_units` 42, `test_avatar` 34, `fixture_call` PASS.
- `verify:voice` 18/18, `verify:video` 20/20 (FIXTURE), `tsc` clean.

### Not done
- A test with a physical microphone on the live URL.
- The hosted InfiniteTalk GPU test: it needs a new, specific approval. The earlier approval covered only the finished test pod.
  - The compose file has commented, step-by-step lines for mounting that pod's key and switching the renderer on.
- If UBoss recreates its gateway container, the route is lost; running `ensure_gateway_route.py` again restores it.

## Video replies milestone reached; private Hostinger deployment prepared (2026-12-11)

### Video replies with InfiniteTalk: milestone (synthetic mic)
- **Result:** a real InfiniteTalk clip of Nancy played with its own audio inside the browser call room.
  - Test: `frontend/scripts/selftest-video.mjs` in headless Chrome. A **synthetic microphone** played one scripted English question. Groq, Kokoro and InfiniteTalk were real.
  - **Testing with the user's physical microphone is still pending.** The user's first real-mic attempt (15:48 IST) did render (generate 276.3 s). The call had already ended, so the clip was correctly discarded, and a renderer bug also marked it failed (fixed, see below).
- **Turn:** "Hi Nancy, what can you help me with today?" → "Hi! I can help you with anything related to UAvatar-Live, UBOSS, or UCXO. What would you like to know?"
- **Clip:** 896×448, 25 fps, 149 frames, 5.96 s, H.264 + AAC.
  - Both streams start at 0, and the soundtrack is the Kokoro reply WAV.
  - In the browser: playing, unmuted, audio decoded (51,880 bytes), no page errors.
  - Lip sync was not scored by a tool. A frame check showed mouth movement.
- **Timings:**

  | Step | Time |
  |---|---|
  | Speech-end → video playing | **329.6 s** |
  | Speech-end → render submitted | 4.5 s |
  | Upload | 25.8 s |
  | InfiniteTalk generate | **261.7 s** (4 steps × ~26 s, ×2 clips) |
  | Download | 29.5 s |
  | Render total | 325.0 s |

  - Peak VRAM 41.75 GB. Worker load 132.1 s.
- **Pod `39bjl5d5zxr554`** ("uav-it-video-reply-01"): 1× RTX PRO 6000, Secure, US-NC-3, $2.69/h. Community capacity was unavailable.
  - Created 15:32:44 IST, terminated about 16:06 IST.
  - `get-pod` returns 404 and `list-pods` no longer shows it.
  - Cost about $1.55 by elapsed time. Balance went from $89.45 before to $86.15 after; the difference also includes the unrelated running pod `vaqy10rce8lo3v`.
- **Bugs found in the real run and fixed:**
  - SSH output was decoded as cp1252 on Windows, so the progress bars crashed the poller. Now it is UTF-8 with replacement.
  - `it_server` sends no heartbeat while it renders, and the renderer gave up after 120 s. Now it checks that the worker process is alive (`pgrep`), with ssh retries.
  - CRLF line endings in the pod scripts broke `setup.sh`. All files are now LF.
- **Saved (private, `Documents/UAvatar-private/video-replies/`):**
  - `20261211-155810/uav-20261211-155810-t001/`: `native.mp4`, `server.json`, `outcome.json`, `job.json`, `speech.wav`, `ref.png`, worker log tail, frames.
  - `pod-39bjl5d5zxr554-logs/`: setup, weight fetch and verification, pip freeze, worker command, xformers check, full `it_server.log`.
  - Backend logs `backend-it-run.log` and `backend-it-run2.log`, and `selftest-01.log`.
  - The discarded first clip `…154841…/native_DISCARDED_call-ended.mp4`.
- **Limit:** about 5.5 min per reply makes this a recorded-reply mode, not a live call. The user's main goal is a low-latency live video call, which needs a real-time renderer; none has been chosen yet.

### Hostinger deployment: app running on the VPS, HTTPS route waiting for one approval (2026-12-11, ~17:05 IST)
- **Done, authorized by the user:**
  - Key `uavatar-live-deploy-20261211` was added to root on `srv2005629`. The private key stays on the PC in `UAvatar-private/vps/`. The other 3 keys are unchanged.
  - DNS A record `uavatar-live.ubossai.com` → `187.126.114.141` (TTL 300) was appended. The other records are unchanged, and the name resolves on 8.8.8.8.
  - The app is under `/srv/uavatar-live`:
    - The bundle sha256 was verified, and the portrait hash matches (`7ca1d2dd…`).
    - The env file is mode 600, root only. It holds the Groq key, piped from the PC and never displayed.
    - The image was built on the VPS. Model checksums matched.
    - Container `uavatar-live-web-1` is healthy (read-only, `cap_drop ALL`, 601 MiB) on `172.16.1.1:8795`. The UBoss gateway can reach it. The public IP port is closed.
    - `VIDEO_RENDERER=none`.
  - The pilot access code is in `UAvatar-private/deploy/pilot-access-code.txt`, readable only by the user account. The server holds only its hash.
- **Fixed during deploy:**
  - A model download inside the Docker build stalled with no timeout. `curl` now has connect, stall and total timeouts.
  - The stuck build was my own, and I stopped it by its PID.
- **Finding: the HTTPS route belongs in `ubossai-gateway-1`, not `ucxo-edge`.**
  - ucxo-edge terminates TLS only for `*.ucxo.ai`. It passes all other names through, undecrypted, to the UBoss gateway.
  - Gloviaa and Avtar add their routes in the UBoss gateway, append-only.
  - `deploy/hostinger/ensure_gateway_route.py` is uploaded but not run. It backs up the config, appends only this host, validates, reloads gracefully and checks the host list.
- **Baseline before any proxy change** (HTTPS status codes): ubossai.com 200, app 307, api 404, chiefagent 200, avatar 303, gloviaa 200, admin 200, logistics 200, app.ucxo.ai 200, meet.ucxo.ai 200.

### Private Hostinger deployment: prepared, not deployed
- **Code:**
  - Hosted mode (`DEPLOY_MODE=hosted`):
    - Access-code gate (`uav_backend/access.py`): hashed codes and a signed `HttpOnly; Secure; SameSite=Strict` cookie. After 5 wrong tries a client waits 10 min.
    - The WebSocket and clip route need the cookie.
    - Built frontend and `/local-media/` are served with security headers.
    - `/api/health` is redacted.
    - Calls close at `MAX_CALL_S`.
    - Localhost dev origins are dropped.
  - Frontend:
    - Access-code field on the welcome screen.
    - Video replies is greyed out when the server has no renderer.
  - `WHISPER_CPU_THREADS` / `KOKORO_CPU_THREADS` for small hosts.
- **Deploy kit `deploy/hostinger/`:**
  - Dockerfile: frontend build, checksum-pinned public models, Python 3.12 runtime with a full pinned lock, non-root.
  - `compose.yml`:
    - read-only root and `cap_drop: ALL`;
    - 3 GB memory;
    - port `127.0.0.1:8795` only;
    - `VIDEO_RENDERER=none`.
  - `uavatar.env.example`, `edge-route.caddy` (not applied), and `DEPLOY.md` with exact commands.
  - Root `.dockerignore`. The code bundle is in `UAvatar-private/deploy/` (sha256 `dc5df371…`, 77 files, no secrets or media).
- **Linux evidence** (WSL Ubuntu 22.04 + Docker 29.10.1; the Windows backend was not used):
  - The image built, and model checksums matched.
  - In the container: `test_hosted` 30/30. `fixture_call` PASS on 4 pinned cores: speech-end → first audible 2.0–2.2 s, barge-in stop 191 ms, no playback gaps.
  - `verify-hosted.mjs` 12/12 with real Groq. Speech-end → first audio 3.16 s on a clean run; 5.46 s on a second run while other tests were using the CPU. Idle RAM 615 MiB.
  - The compose stack was healthy.
  - The bundle was unpacked into an empty folder and built with the documented steps: healthy, 12/12.
  - All WSL test containers and files were removed afterwards.
- **Found and fixed:**
  - A read-only root needs `/tmp` with exec, for Kokoro's espeak library.
  - Thread counts must match the cores. With 32 threads on 4 CPUs, the first audio took 6–7 s.
  - Empty env values override the image paths.
- **VPS (Hostinger API, read-only):**
  - `srv2005629`: KVM 4, 4 vCPU / 16 GB / 200 GB, Ubuntu 26.04. About 6 GB RAM and 75 GB disk used.
  - Eight compose projects run there. `ucxo-edge` holds :80/:443; Avtar sits behind it on 172.16.1.1:8790.
  - There is no UAvatar-Live SSH key. No SSH inspection was done, because the existing keys belong to other projects.
- **Unchanged:** VPS, DNS, edge proxy, public access, RunPod.
- **Regressions:** `verify:voice` 18/18, `verify:video` 20/20 (FIXTURE), `test_units` 42, `test_video_replies` pass, `fixture_call` PASS, `tsc` clean.
- **Needed from the user:** see `deploy/hostinger/DEPLOY.md` → subdomain, SSH access, edge-route approval, Groq key on the server, access codes, and consent for public use of Nancy's likeness.

## Video replies with InfiniteTalk: local flow done (2026-12-11; GPU run since done, see above)
- **Not yet an InfiniteTalk video reply.** That label waits until the user's real mic input produces Nancy's playable InfiniteTalk clip in the browser. Everything below was checked locally with a labelled FIXTURE renderer (still portrait + reply audio, red "FIXTURE · not InfiniteTalk" tag) or a fake worker.
- **Built:**
  - Pre-call choice **Voice call** (default, unchanged) or **Video replies**. The call room shows the "Video replies" badge and a render-wait notice.
  - Backend video mode (`conversation.py`, `video_replies.py`):
    - Turn states transcribing → preparing → rendering → ready/failed.
    - Reply audio is held back and never played separately.
    - Short replies are padded with trailing silence to 3.5 s, recorded in `job.json`.
    - One render per session at a time. A newer turn waits; a superseded waiting turn is dropped.
    - Cancel withdraws a queued job; a running job finishes and its result is discarded.
    - Clips are served at `/api/clip/<token>.mp4`.
  - Real renderer `infinitetalk_remote.py` speaks the Avtar `it_server.py` file contract over ssh/scp with a per-pod key.
  - Pod kit `benchmark/infinitetalk/pod/`:
    - `it_server.py` and the SDPA shim/launcher are vendored read-only from Avtar; the only diff is the default path.
    - `setup.sh` uses the same pip set as Avtar plus a code-pin check.
    - Weight manifest with every file checksummed, and `fetch_weights.py`.
    - `start_worker.sh` and `worker_cmd.py`: live 480 config with Avtar's 1-GPU override `offload_model True`.
- **Verified locally:**
  - `tests.test_video_replies` 54/54:
    - queue rules;
    - conversation states, failure, interruption and stale rejection;
    - worker contract against `fake_worker.py` (paths, job JSON, withdraw, retrieval, failure);
    - worker command identical to Avtar's adapter output;
    - every argument accepted by the pinned upstream parser (`generate_infinitetalk.py@50aa0a9`, code file only).
  - `npm run verify:video` **20/20 (FIXTURE)**:
    - mic → states → clip plays with its own audio;
    - mute during a render; render failure;
    - interruption while rendering: turn 3 result discarded, turn 4 waited for it;
    - interruption while the clip plays: stop in 182 ms;
    - End call during a render.
  - Regressions: `verify:voice` 18/18 twice; unit tests 42; avatar tests 34; tsc clean.
- **Fixed on the way:**
  - Muting reset the VAD sample clock to 0, so speech after unmute was cut wrongly. Pre-existing in voice mode too.
  - The voice test log parser split partial lines; this was the earlier verify:voice flake.
  - Pod setup must keep `kokoro`, because upstream `generate_infinitetalk.py` imports it at the top.
- **Avtar:** read only; `git status` clean after the work.
- **Not done:**
  - The GPU run needs approval: 1× RTX PRO 6000, ~35 min, cap 60 min / $3.00.
  - 4K: no verified upscaler. A Lanczos "4K upscaled" review copy can be made locally after the run.
  - WebRTC is not used. MP4 delivery fits finished clips; WebRTC is for a future live-frame renderer.
- **Seen, not touched:** a running pod `vaqy10rce8lo3v` ("nancy-p10-bench") that this project did not create.

## InfiniteTalk as the only renderer: audit, 4K path, renderer seam, emotions (2026-12-11, local only)
- **Scope:** no pod, no weight download, no paid GPU run. The Avtar project was read only (agent audit + file reads); nothing there was run or edited.
- **Pinned setup reused** from Avtar:
  - InfiniteTalk code `50aa0a9…`, Wan2.1-I2V-14B-480P `6b73f84e…`, InfiniteTalk weights `d59847eb…` (sha256 `ff1d43f9…`), chinese-wav2vec2-base, lightx2v rank-64 4-step LoRA.
  - Settings: bf16; 4 steps; text guide 1.0, audio guide 2.0; shift 2; motion_frame 9; seed 42.
  - Runtime fixes: SDPA shim, xformers Cutlass, xfuser TORCH attention, Ulysses N in {1, 2, 4, 8}.
  - Avtar's worker returns a finished MP4 per job, with no frame streaming and no cancel.
- **Code audit** (`benchmark/infinitetalk/README.md`):
  - The whole utterance is needed for loudness normalisation and for the bidirectional wav2vec2 embedding.
  - Each 81-frame clip needs 3.32 s of audio before it starts; later clips add 72 frames each and run strictly in sequence.
  - The first frame exists only after the whole first clip is denoised and decoded.
- **Live verdict: not feasible with the verified setup.**
  - Avtar's measured 4× RTX PRO 6000 run (480 bucket, warm): 508 frames in 324 s = 1.57 generated fps, **15.9× short of 25 fps**.
  - About 46 s per clip, which is the earliest first frame (target 1.0 s).
  - Eight GPUs cannot close this gap, and 720 is slower.
- **4K:** the pinned code has only the 480 and 720 buckets.
  - Nancy's `presenter.png` gives 896×448 (480) or **1280×704** (720), never 3840×2160.
  - Delivery path: 1280×704 ×3 = 3840×2112, plus 24 px bands top and bottom = 3840×2160 encoded, with no stretch and no crop of generated content.
  - No AI upscaler has been tested. Candidates: SeedVR2 (Apache-2.0 per its cards), FlashVSR (licence unconfirmed), Real-ESRGAN (per-frame).
- **Comparison tool** `compare_upscale.py`, checked on a Lanczos ×4.29 control (not AI) of 5 s of the Avtar live clip:
  - 129 frames, 7 near-duplicate frames already in the native clip.
  - Mouth SSIM 0.996, flicker ratio 0.90.
  - Local CPU 4K scale + x264 veryfast: 57.6 fps.
  - That clip has an "AI-generated" label burned in. The Avtar README says "no post-processing".
- **Backend renderer seam** (offline-tested, voice behaviour unchanged):
  - `avatar.py`: AvatarRenderer, NullRenderer default, FrameGate that drops late frames of cancelled turns, and InfiniteTalkFeeder that submits each clip window once its audio exists and cancels with the turn.
  - `infinitetalk_plan.py`: bucket, delivery and schedule maths, checked against the real 896×448 and 832×1088 outputs.
  - Conversation forwards timestamped TTS audio, end of turn and barge-in cancel to the renderer.
- **Emotions** (user request):
  - Groq starts each reply with `[[EMO:label]]` (neutral, happy, sad, surprised, excited, angry). The tag is stripped before captions, TTS and history, sent in metrics, and becomes an expression phrase in the renderer prompt.
  - Live Groq probe, 6 test lines (test text only): tag present 6/6; label matched my expectation 3/6, with reasonable alternatives; extra delay to first spoken text 2–7 ms.
  - Whether InfiniteTalk visibly renders the expression at text guide 1.0 is unverified.
- **Tests:**
  - `tests.test_units` 42/42; new `tests.test_avatar` 34/34.
  - `tests.fixture_call` PASS: barge-in to playback stop 200 ms, 0 late chunks.
  - Browser `verify:voice`: run 1 had 9/10, because the turn-2 metrics log line was split by an interleaved print and the test's log parser missed it (backend reported barge-in 202 ms). Run 2: 18/18, barge-in to playback stop 184 ms. The log-interleaving flake is still open.
- **Targets vs evidence:** response ≤1.0 s, P95 ≤1.5 s, interruption ≤250 ms, ≥25 fps at 3840×2160.
  - Only interruption (voice) has a measurement: 200 ms (fixture, n=1).
  - No avatar video timing exists from UAvatar-Live.
- **Next GPU test** (prepared, not authorized): 1× RTX PRO 6000, `setup_pod.sh` + `phase_probe.py` at 480 (6 emotions) and 720 (2 emotions); ~45–50 min, ~$2.00–2.25, cap 60 min / $2.70.
- **Observation:** Nancy invented office hours and a one-day setup in the probe, so she still needs real product facts.

## Upper-lip diagnosis on Baseline A; Variant B stopped by the user (2026-12-11)
- **Baseline A:** `nancy_greeting_pro.mp4`, sha256 `92927fee…082a`, copied to `fh-local-preview-01/baseline_A/` (private).
  - Correction: A was generated on the RunPod **RTX A4000**, not on the local RTX 3050.
  - Settings: FlashHead Pro (pinned commit and weights), bf16, `LOSSY_ACCEL=0`, 512×512, 25 fps, seed 42, stream audio encoding, compile off.
  - Generation: 10 chunks at 8.5–9.0 s each, 4 denoise steps per chunk. Peak VRAM was not measured.
- **A/V timing:** no offset found. The bilabial "B" closure in "UBOSS" (4.96–5.00 s) and the "w" rounding (3.80–3.88 s) line up to within one frame. Mouth/audio-energy correlation peaks at lag 0 (weak signal, r = 0.30).
- **Mouth issues seen with timing correct:**
  - lip-edge breakup with white ghost edges at f27 and f47, during fast head moves;
  - wide teeth-showing smile held through pauses (1.76–2.08 s and 8.12–8.58 s), so poor closure on pauses;
  - over-lifted, thin upper lip in "like to start" (8.88–9.28 s);
  - under-articulation of "you through" (4.0–4.5 s), with green-tinted teeth flicker in small openings.
- **Hypothesis:** the upper lip gets only about 90×20 px at 512, which is 2–3 latent rows after the VAE's 8× downscale.
  - Planned Variant B: tighter input framing (560 px crop of the same original, 1.36× zoom). This stands in for FlashHead's own `--use_face_crop`, which silently falls back to the full image in our lock because mediapipe 0.10.35 has no `mp.solutions`.
- **Variant B not generated.** The local RTX 3050 run had VRAM at 7.7/8 GB because other apps were open. The user then said a clip is not needed; the priority is a live video call with Nancy, so the run was stopped.

## First FlashHead Pro preview clip of Nancy, generated on a cloud GPU (2026-12-11)
- **Authorization and Pod:** the user authorized cloud use "with minimum cost"; the cap was set at 60 min / $0.50.
  - Pod `rdjee9kt0oxzpk`, RTX A4000 16 GB, Secure On-Demand at **$0.25/h**.
  - Created 08:14:49Z (13:44:49 IST); terminated 08:40:47Z (14:10:47 IST), about **26 min**. Termination confirmed with `get-pod` returning 404.
  - **Estimated cost ≈ $0.11.** The billing records had not arrived yet. About 15 of those minutes were the Pod sitting idle after the clip was done, because my progress watcher did not notify.
- **Local attempt first** (RTX 3050 8 GB, WSL): stopped. Windows apps (Unreal Editor and others) were holding about 4 GB of GPU memory, and the run never got past preparing the reference image in 30 min. The local `torch.compile` flags were turned off for that attempt. That change affects speed only and was carried into the cloud bundle.
- **Setup on the Pod:** uv 0.13.10 and the hash-locked env (`benchmark/pod/flashhead_env/`): install 4.8 min, weights 0.4 min, generation 2.5 min. The lock worked first time.
- **Settings:** FlashHead Pro (pinned commit and weights), bf16, `FLASHHEAD_LOSSY_ACCEL=0`, 512×512, 25 fps, seed 42, `--audio_encode_mode stream`.
  - Image: `presenter_square_760.png`.
  - Audio: a 10.3 s greeting in the stock Kokoro `af_heart` voice, not Nancy's own voice.
- **Output:** `C:\Users\USER\Documents\UAvatar-private\fh-local-preview-01\nancy_greeting_pro.mp4` (private, not in the repo).
  - h264 512×512 at 25 fps, 257 frames, AAC audio, 10.31 s.
  - sha256 `92927fee…082a`, matching the Pod's hash.
- **Speed on the A4000:** 10 chunks at 8.5–9.0 s each (chunk 0: 8.98 s), about **3 frames/s**. That is not real time. The model card claims 20.2 FPS without lossy acceleration on an RTX 5090, which has not been measured.
- **First visual review** (frames only; motion and lip sync still need the user's playback):
  - identity stays consistent with the portrait;
  - skin, hair and background are clean, with no visible drift across 10 s;
  - mouth shapes vary with speech;
  - **teeth have a visible green/cyan tint and soft detail** in open-mouth frames, a clear realism defect;
  - head motion is subtle.
- Still not a live call: this is an offline clip with a stock voice.

## Voice preview set to English only for this release (2026-12-11, about 12:56 IST)
- **Speech-to-text:** `base.en`, with `language="en"` and `task="transcribe"` set explicitly, so there is no translation. An initial prompt lists the product names. A small fix-up map corrects known mis-hearings: `UBOS`→UBOSS, `UXO`→UCXO, `you avatar live`→UAvatar-Live.
- **Local gate** (loose, so accented English passes):
  - an empty transcript is ignored silently (coughs, breaths);
  - non-Latin script, Whisper `avg_logprob < -1.0`, compression ratio > 2.4, or a high no-speech probability all trigger the fallback.
- **Groq instructions:**
  - reply only in natural English;
  - on a request to switch language, stay in English and say so;
  - keep the terms UAvatar-Live, Nancy, UBOSS and UCXO;
  - treat recognition errors and Indian-English phrasing as English;
  - only for clearly non-English or unintelligible input, return the marker `[[REPEAT_IN_ENGLISH]]`. The backend holds the marker back and is never shown or spoken.
- **Fallback:**
  - Nancy says "Sorry, I didn't catch that. Could you please say it again in English?";
  - the caller caption shows "(Not understood. Please repeat in English.)" instead of a guessed transcript;
  - the turn is kept out of the conversation history.
- **UI:** the only language shown is the existing "English" tag on Nancy's card. The active UI had no Hindi or Hinglish options to remove. Captions stay English, and the voice is unchanged (Kokoro `af_heart`).
- **Reply timing logic:** unchanged, except that the caller caption now appears once the reply starts, which is when the language decision is made.
- **Tested:**
  - `python -m tests.test_units`: 42/42. New checks cover the gate, term fixes, marker handling, the history exclusion, and a normal reply starting with "[" that must pass through untouched.
  - `python -m tests.language_call --llm groq` (live, `openai/gpt-oss-20b`): **6/6 PASS**. Groq received only these test lines as transcribed:
    1. Accented English (Kokoro Hindi voice reading English, a synthetic proxy) "what does UBOSS do…": transcribed exactly (logprob -0.11), English reply.
    2. "Can you please talk to me in Hindi from now on?": "I'm sorry, but I can only speak English for now. I'll keep helping you in English."
    3. Hinglish speech: romanized garble (logprob -0.87) → Groq marker → fallback.
    4. Hindi speech: logprob -1.30 → local fallback, no Groq call.
    5. Gibberish English-sounding words: Groq marker → fallback.
    6. English afterwards: transcribed as "UAvatar-Live", English reply.
  - Offline run (fixture LLM): the gate alone passes the English lines. Hinglish (-0.88), Hindi (-0.93 in that run) and gibberish (-0.57) also got past the local gate, so the Groq check is what catches them.
  - Regression: `tests.fixture_call` PASS, `npm run verify:voice` 18/18, `npm run verify` 55/55.
- **Not tested:**
  - real human Indian-accent speech;
  - a real microphone, noise or echo;
  - code-mixed sentences that are mostly English, where the model's judgement is untested.
- **Observation:**
  - Nancy described UBOSS features (scheduling, records, billing) that she was never given. That is invented product detail, and real product facts are needed before any user-facing use.
  - The turn-2 Hindi line landed at logprob -1.30 here and -0.93 in the offline run, so the local threshold sits close to real variation. The Groq check backs it up.

## Reproducible FlashHead Pro environment: lock resolved and install-tested locally; no RunPod (2026-12-11)
- **Files:** `benchmark/pod/flashhead_env/`
  - `requirements-inference.in`: a trimmed set, with a file:line reason for each package.
  - `requirements-inference.lock.txt`: 97 pins with sha256 hashes; the file's sha256 starts `da746ded40c5`.
  - `overrides.txt`: needed only to install the untrimmed upstream requirements.
  - `README.md`: how the lock was made, the problems found and the install steps.
- **Exact problems in upstream `requirements.txt`** (linux x86_64, py3.10, torch 2.7.1+cu128):
  1. `nvidia-nccl-cu12==2.27.3` cannot be installed: torch requires `==2.26.2`.
  2. `mediapipe==0.10.9` does not exist on PyPI.
  3. mediapipe 0.10.21 needs numpy<2, while opencv≥4.12 needs numpy≥2.
  4. **New:** `xfuser>=0.4.3` resolves to 0.8.0, which crashes at import with torch 2.7.1 (`custom_op() ... 'tags'`). FlashHead imports xfuser unconditionally, so generation would have crashed even after a successful install.
- **Pins:**
  - torch 2.7.1+cu128, numpy 2.2.6, mediapipe 0.10.35, xfuser 0.7.0, NCCL 2.26.2.
  - Dropped because nothing on the CLI path imports them: gradio, flask, xformers, opencv, scikit-image, decord, ftfy, easydict.
  - Added because they are imported directly: einops, pyyaml.
  - Caveat: mediapipe 0.10.35 has no `mp.solutions`, so `use_face_crop=True` would fail. The smoke run leaves face crop off.
- **flash_attn:**
  - Optional: the FlashHead model falls back to torch SDPA.
  - An official prebuilt wheel exists: `flash_attn-2.8.0.post2+cu12torch2.7cxx11abiTRUE-cp310-cp310-linux_x86_64.whl`, 244 MiB, sha256 `8d750281…0034`. Using it removes the 20-minute source build risk.
- **Verified locally in WSL Ubuntu-22.04, throwaway venv:**
  - hash-checked install of all 97 packages in 381 s from a cold cache;
  - `uv pip check` passed;
  - every CLI-path third-party import succeeded;
  - CUDA SDPA and flash_attn ran on the local RTX 3050.
- **Not verified:**
  - FlashHead's own code and model inference were never run;
  - the RTX 5090 Pod and its driver;
  - the real Pod download time.
- **Size:** about 4.25 GB of wheels (3.6 GB of that is torch, CUDA and triton), plus 244 MiB for flash_attn. The installed venv is 7.5 GB.
- **Proposal for the next GPU run** (not yet applied; `smoke_flashhead_pro.sh` is unchanged):
  - replace install_torch and install_requirements with one hash-locked `uv pip install --require-hashes --index-strategy unsafe-best-match -r requirements-inference.lock.txt` (`UV_HTTP_TIMEOUT=300`, step cap ≥1800 s);
  - install the flash_attn wheel by URL with its hash;
  - better, pre-build the venv on a network volume or in a custom image so that paid GPU minutes skip pip entirely.

  This needs a new authorization before any RunPod action.

## First live Groq test conversation: PASS (2026-12-11, 12:40 IST)
- **Key handling:** the key had been placed in `backend/.env.example`, which is tracked. It was moved to the git-ignored `backend/.env` without being printed, and the placeholder was restored. The repo has no commits, so the key was never committed.
- **Run:** `python -m tests.fixture_call --llm groq` with `openai/gpt-oss-20b` and `reasoning_effort=low`. Groq received only the system prompt, the 3 scripted English lines (as transcribed) and Nancy's earlier replies.
- **Results:** all 3 transcripts exact; barge-in cancelled turn 2 with 0 late chunks; no playback underruns; no errors.
- **Measured** (n = 3 turns, Python test client: playback is simulated, so device output latency is not included):

  | | Turn 1 | Turn 2 | Turn 3 |
  |---|---|---|---|
  | Groq first token | 566 ms | 425 ms | 424 ms |
  | End of speech → first audio | 3216 ms | 2273 ms | 2711 ms |
  | Interruption → playback stop | – | 201 ms | – |
  | First speech chunk length | 80 chars | 25 chars | 65 chars |

  Turns 1 and 3 started with a long first sentence, so the first speech chunk took 1.1–1.5 s to synthesize.
- **Observation:** the turn-3 reply described an onboarding process (call, setup guide) that the model was not given. The prompt forbids invented commitments, so Nancy still needs real product facts or stricter instructions before any user-facing use.

## Voice preview with Groq: built and fixture-tested (2026-12-11)
This is **scaffolding, not the live-avatar milestone**. Nancy stays a still portrait, the voice is the stock Kokoro `af_heart` voice, and the UI shows a "Voice preview" label.
- **Backend** (`backend/uav_backend/`, standard-library HTTP and WebSocket server on 127.0.0.1:8787):
  - Silero VAD v6 (bundled), faster-whisper `base.en` on CPU int8, the Groq streaming adapter (`llm.py`) and Kokoro ONNX on CPU.
  - Speech-to-text and text-to-speech reuse models already on this PC, copied to `~/.cache/uavatar-live/models/`. **Nothing was downloaded.**
  - Groq key: read from `backend/.env` (git-ignored); `.env.example` has a placeholder. The model is configurable and defaults to `openai/gpt-oss-20b`, a production model per console.groq.com/docs/models as checked 2026-12-11. The Llama 3.x models are listed as deprecated.
- **Frontend:**
  - `VoiceSession` (`frontend/src/session/voiceSession.ts`) implements the existing `AvatarSession`: AudioWorklet capture at 16 kHz, Web Audio playback, and `turn_id`-tagged audio that is discarded on interrupt.
  - The call room keeps its design and adds a "Voice preview" badge and notice, a "Thinking…" state, live captions and a "Voice timings" panel.
  - `?session=preview` keeps the simulated states.
- **Tested (offline, fixture LLM, scripted English caller voiced by local Kokoro `am_michael`; no Groq call made):**
  - `python -m tests.test_units`: 22/22. Covers SSE parsing, the Groq request (fake HTTP: key only in the header, only the conversation in the body), cancel, the chunker, and key hygiene.
  - `python -m tests.fixture_call`: PASS. All 3 transcripts exact, barge-in cancelled turn 2, 0 audio chunks after the interrupt, no playback underruns.
  - `npm run verify:voice` (headless Chrome, synthetic microphone): 18/18. `npm run verify` (simulated flow): 55/55, still passing.
- **Measured** (fixture LLM, so the LLM time is a scripted 150 ms delay, not Groq), browser run:

  | | Turn 1 | Turn 2 | Turn 3 |
  |---|---|---|---|
  | End of speech → first audio | 2349 ms | 2365 ms | 2342 ms |
  | Endpoint wait | 600 ms | 650 ms | 621 ms |
  | Speech-to-text | 617 ms | 648 ms | 646 ms |
  | Text-to-speech, first chunk | 861 ms | 805 ms | 805 ms |
  | Interruption → playback stop | – | **202 ms** | – |

  - Breakdown: endpoint wait about 600, speech-to-text about 640, LLM 150 (fixture), first speech chunk about 800, the rest under 50.
  - Interruption → playback stop includes the about 200 ms needed to confirm the interruption is speech.
  - Device output latency is excluded (Chrome reported 52 ms).
  - Sample size n = 3 turns. These numbers are provisional.
- **Not yet tested:**
  - a live Groq request, so no real first-token number yet;
  - a real microphone, speakers and echo: the synthetic mic does not hear Nancy, and the UI recommends headphones;
  - Hindi and Hinglish: `base.en` and Kokoro `af_heart` are English-only, so these need a multilingual STT and voice.
- **Speed-up options, not applied:**
  - Whisper on the RTX 3050 needs the CUDA 12 cuBLAS and cuDNN DLLs, roughly 0.6–1 GB to download;
  - a shorter endpoint wait.

## Smoke test run fh-pro-smoke-01: setup did not finish; Pod terminated (2026-12-11)
- **Pod:** `87a4cao2uta2h0`, RTX 5090 Secure On-Demand at $1.39/h.
  - Created 05:46:44Z (11:16:44 IST); terminated 06:33:10Z (12:03:10 IST), about **46.4 min**.
  - Termination confirmed: `get-pod` returns 404.
  - **Estimated cost ≈ $1.08.** The billing API had no records yet at the time of the check.
- **Access:** direct SSH/SCP with a key generated for this Pod only (`PUBLIC_KEY` env). No account settings were changed. The five files were uploaded and verified at T+1:15.
- **No videos and no generation timings.** Four attempts, all stopped during dependency setup:
  1. `install_torch`: a wheel download hit a network timeout.
  2. `install_requirements`: upstream pins `mediapipe==0.10.9`, which has no Linux wheel on PyPI.
  3. Upstream `requirements.txt` conflicts with itself: `nvidia-nccl-cu12==2.27.3` vs torch 2.7.1's NCCL 2.26.2. mediapipe 0.10.21 also needs numpy<2, while opencv≥4.12 needs numpy≥2.
  4. With overrides `mediapipe==0.10.35` and `nvidia-nccl-cu12==2.27.3` (dry-run resolved cleanly), `install_requirements` **timed out at 1200 s**. The Pod's downloads were slow, about 116 packages.
- **Lessons for the next run:**
  - Pre-resolve and pre-build the environment, either as a custom image or a lock file with wheels on a volume, so no paid GPU minutes go to pip.
  - Put the overrides in the repo.
  - Drop unneeded heavy requirements (gradio, xfuser) for inference.
- **Retrieved:** `benchmark/runs/fh-pro-smoke-01/retrieved/` (git-ignored). Both archives were hash-verified.

## Smoke test APPROVED (fresh, standalone); awaiting the Pod ID (2026-12-11)
- **Approval:** reference `chat-approval-2026-12-11b-fh-pro-smoke-01`, a standalone message with no template lines.
  - Paid run: one RTX 5090 Secure On-Demand Pod at up to $1.39/h, at most 105 min from Pod creation and $3.00 total.
  - Termination: only the new test Pod, after the results are saved or by T+85 even if retrieval fails. T+105 is the hard backstop. Other project's resources excluded.
- **Audio:** the user confirmed by listening that A02 reads the benchmark script correctly. The listen-check is closed.
- **Re-checks before deploy** (`get-gpu-type`, read-only): **$1.39/h** Secure. Overall stock is now **LOW** (was MEDIUM), also LOW in EU-CZ-1, EU-RO-1, EUR-IS-1 and EUR-IS-2. Deploying may fail for lack of capacity.
- **Upload files:** all five verified by SHA-256. The bundle rebuilds byte-identically, both manifests verify, and the input formats are OK.
- **Readiness:** `validate-config --mode execute` is **READY (local checks only)**.
- **Next:** the user deploys and sends the Pod ID. Nothing has been deployed yet.

## Local frontend preview built (2026-12-11)
- **What:** a runnable React + TypeScript + Vite app in `frontend/`, covering Sign in → Choose Nancy → Check microphone → Join the call. See `frontend/README.md`.
- **Scaffolding:** sign-in is not wired ("Continue to preview"; no password field). Call states come from `PreviewSession`, and Nancy is a still portrait. The UI labels all of this "Preview". It is **not** the live-avatar milestone.
- **Design:** tokens are centralized in `frontend/src/theme.css`. The violet gradient, glow, glass panels and white form follow the visual reference, with original UAvatar-Live branding, copy and layout.
- **Design follow-ups (same day):** the selection and pre-call pages now sit on a violet hero band. The call room was redesigned with a blurred portrait backdrop, a framed avatar with an in-frame name plate, a state pill with a speaking equalizer, an in-frame "You" mic level and self-view, connecting/reconnecting overlays, and a glass "Call ended" summary card. Re-verified at 55/55.
- **Adapter:** the UI talks only to the `AvatarSession` interface (`frontend/src/session/types.ts`); `createSession()` is the swap point for the self-hosted WebRTC session. Mute and End never block, including while connecting or reconnecting.
- **Portrait:** `npm run link-media` copies the authorized `presenter.png` (sha256 `7ca1d2dd…`, original unchanged) into the git-ignored `frontend/public/local-media/`. It is not in tracked files.
- **Verification:** `npm run verify` drives headless Chrome with fake devices at 1440×900 and 390×844. **55/55 checks passed**, including:
  - the level meter responds;
  - no media is requested before an explicit click;
  - connecting, listening, speaking, reconnecting and ended states;
  - mute while connecting;
  - End and Mute stay inside the mobile viewport;
  - captions are disabled and labelled;
  - a denied microphone gets a plain-language explanation, plus Try again and listen-only;
  - all tracks are stopped after End call and after backing out of pre-call;
  - no console errors or 404s.

  `tsc` and `vite build` also pass. **Not verified:** real hardware microphones and cameras, Safari and Firefox, and a real denial prompt (the denied case is simulated by rejecting `getUserMedia` with `NotAllowedError`).
- **User authorization (2026-12-11):** "i authorize to use all the recordings and the images." The images are used here for the local preview only. They stay out of the repository, because that would need separate approval. The sales-call analysis is outside this frontend task and has not been started.
- **Paid smoke run: back to PENDING.** The earlier approval reference (`chat-approval-2026-12-11-fh-pro-smoke-01`) was cleared from the private run config. It arrived in a message that also contained an unfilled template line, so the run needs a fresh approval. Execute readiness is NOT READY again, as expected. Benchmark configuration is unchanged.

## Smoke test prepared; paid run pending (2026-12-11; approval later cleared, see above)
- **Image:** the user selected **option B**, `presenter_square_760.png` (760×760). It is pixel-identical to the crop box (457, 0, 1217, 760) of the unchanged `presenter.png` and carries no embedded metadata. The asset manifest was rebuilt for B and verified; the A manifest is kept as superseded.
- **Audio:** `A02-en-long.wav` and its manifest re-verified. **The listen-check and non-commercial confirmation are still pending**: the user's message contained the placeholder line, not a confirmation.
- **Rate re-check (read-only, `get-gpu-type`):** RTX 5090 Secure costs **$1.39/h**. Stock is MEDIUM overall, LOW in EU-RO-1 and EUR-NO-1, which are the only data centres listed now.
- **Approvals recorded, then cleared** (see the entry above). The earlier reference was `chat-approval-2026-12-11-fh-pro-smoke-01`:
  - Paid run: one RTX 5090 Secure On-Demand Pod at up to $1.39/h, at most 105 min from creation and $3.00 in total incremental charges. The user deploys from the console.
  - Termination: only the new test Pod, after saving results or by T+85 even if retrieval fails. T+105 is the hard backstop. The other project's resources are excluded.
- **`validate-config --mode execute`:** READY at the time; NOT READY again after the reference was cleared.
- **Next:** the user re-approves the paid run, then deploys and sends the Pod ID. Nothing has been deployed, uploaded or run.

## Pre-launch checks (2026-12-11, local work plus read-only upstream lookups)
- **Readiness (`validate-config --mode execute`, private config copy):** **NOT READY: 1 error, 5 missing.** All 5 are paid-run approval fields, intentionally left blank:
  - error: `authorization.paid_execution_authorized` must be true;
  - missing: `authorization.authorized_by`, `authorized_at_utc`, `authorization_reference`, `budget.max_worker_runtime_hours`, `budget.max_cost_usd`.
- **Fixed:** `model.repository_commit`, `model.weights_revision` and `generation.precision` were missing; they are now set in the repo config and in the private copy.
- **Pins** (official upstream):
  - FlashHead code: `8ca0f753181ec972eb6eff8455638f0878a74317` (GitHub `main` HEAD).
  - Model: `74d81686a7bd750b276ec1ade295bc4077c5868a`.
  - wav2vec2: `22aad52d435eb6dbaf354bdad9b0da84ce7d6156`.
  - The worker now checks out and verifies the commit, and downloads only at these revisions.
- **Precision: bf16**, the `FlashHeadPipeline` default at the pinned commit, with no override in the launch path; lossy accel is off. A new worker step, `precision_evidence`, records the source lines, torch/CUDA, the GPU and bf16 support. The WSL synthetic dry run passed against the real pinned source.
- **Image preprocessing:** scale to cover 512×512, then centre-crop, with no distortion. Two private previews were made:
  - **A:** the original as the model sees it;
  - **B:** a derived 760 px square crop, about 2.7× the face width, which is inside upstream's 1.5–3.0 face-crop range.

  `presenter.png` is unchanged. The asset manifest waits for the user's choice.
- **Audio:** provenance unchanged (ElevenLabs "Maya – Friendly and Cheerful", Free plan). The listen-check is **pending the user's confirmation**. Commercial-use terms are a separate, open decision.
- **Bundle rebuilt:** `uav_tools.zip` sha256 `7e09de28bbb9b79b82bd98576505476c367d3947d3c16d1a9feb2d334f339555`.
- **Tests:** 55 OK.

## A02-en-long audio received; smoke-test inputs complete (2026-12-11, local only)
- **Format:** `A02-en-long.wav` is PCM 16-bit, **16 kHz mono, 16.93 s**, about 15 FlashHead chunks of 1.12 s. Mean level −22.5 dB, peak −1.7 dB (no clipping). Three natural pauses of about 0.4 s. `check-inputs`: OK.
- **Source:** TTS, ElevenLabs voice "Maya – Friendly and Cheerful", Free plan. The user states they are authorized to use it; that statement is recorded in the manifest.
  - **Flags:**
    - The provider's Free-plan terms (commercial use, attribution) were **not verified** in this step.
    - This is a **stock voice, not Nancy's own voice**. It is fine for a lip-sync smoke test, but it is not the final voice.
- **Content not machine-checked:** the cached local Whisper models are incomplete (vocabulary missing), and fetching them would be a download. The user should listen to confirm the script text.
- **Manifests:** the original was copied byte-identically into the private smoke folder, and an `audio` manifest was built against the corpus. `verify-manifest` is OK for both the audio and asset manifests.
- **Upload set:** all **5 files are ready** in the private folder: `uav_tools.zip`, `presenter.png`, `A02-en-long.wav`, `asset_manifest.json`, `audio_manifest.json`.
- **Readiness check:** `validate-config --mode execute` on a private config copy with the inputs filled in reports **NOT READY: 1 error, 8 missing**. The input fields are all satisfied. What remains:
  - authorization (4 fields) and run caps (2), which need the user's separate approval;
  - the FlashHead commit and weights revision, to be resolved by a read-only lookup before launch;
  - precision, which is left unset because it is unverified and will be recorded from the run logs.
- **Open decision:** 16:9 `presenter.png` vs a derived square crop.

## Sales-call inventory and presenter image preparation (2026-12-11, local only)

### Recordings: verified inventory
- **Extraction:** the three user-supplied ZIPs were extracted into a private folder **outside the repo**.
  - The extraction rejects unsafe paths, symlinks, nested folders, encrypted entries and duplicate names; none were found.
  - Every file size matched its archive entry.
  - Two extra Downloads copies with a "(1)" suffix were byte-identical and were not used.
- **Contents:** **12 WAV recordings (5 UK, 7 US) and 1 PDF.** Every PDF entry matches a WAV file name, and no file is missing or unreadable (checked with `ffprobe`).
  - **UK:** PCM 16-bit, **8 kHz mono**, 128–495 s.
  - **US:** PCM 16-bit, **48 kHz stereo**, 468–2,556 s. The PDF lists them as 8 kHz, so they may be upsampled; this is not verified.
  - All durations match the PDF within rounding. The total is about 2.6 h.
- **Flags:**
  - UK 001/002 (494.8 s / 494.9 s) and UK 003/004 (384.26 s / 384.24 s) have near-identical durations but different hashes. They may be variants of the same call; not checked, because the content has not been inspected.
- **The PDF** is a third-party data vendor's one-page metadata sheet: name, language, domain "CC", sample rate, channel layout, duration. **It states no usage terms, licence, consent basis or permitted purpose.** It also does not identify Nancy, the speakers' roles, or whether customers consented to AI analysis.
- A private inventory (hashes, format facts, PDF cross-check) is stored outside the repo. No recording was listened to, transcribed or analysed.

### Presenter image
- `presenter.png` is a valid PNG, **1672×941** RGB. The original in Downloads is unmodified (same SHA-256 before and after).
- A byte-identical copy and an `avatar_asset` manifest are in the private smoke-test folder. The manifest records the user's 2026-12-11 authorization statement as the consent reference, and notes that no separate consent document ID was supplied. `verify-manifest`: OK.
- **Suitability (visual check):** front-facing, centred, well lit, neutral expression; the face is about 17% of the image width.
- **Risk:** the image is 16:9, and FlashHead renders 512×512 with face crop off. How FlashHead fits a non-square image is not verified; it may squash or crop.
  - Option: a separate **derived** centred square crop (about 941×941) as a second, clearly labelled file. Not created without approval.
- `A02-en-long.wav` was **not found**. The single-speaker clip for the smoke test is still missing. The sales recordings are not substitutes for it.

### Sales-call pilot: BLOCKED
- **Blocker:** no stated clearance for internal AI analysis. The PDF has no terms, and none were supplied with the files.
- **Transcription:** local transcription is technically available without installs (`faster-whisper` 1.2.1 with cached `small.en` / `base.en` models), but it was **not run**.
- No playbook was created, because there is no evidence yet.

## Launch-readiness check (2026-12-11): NOT READY (inputs missing)
- **Option A chosen:** you deploy the Pod from the console and set the Jupyter password. Termination and paid execution each need your separate approval.
- **Read-only reads:**
  - RTX 5090 Secure costs $1.39/h; stock is MEDIUM overall and LOW per data centre.
  - Template `runpod-torch-v280`: image `…ubuntu2404`, 30 GB disk, 50 GB `/workspace` volume, ports 8888/http and 22/tcp, `startJupyter: true`.
  - **Expected cost:** T+85 ≈ $1.98; the T+105 backstop ≈ $2.45.
- **Upload files:** `benchmark/runs/fh-pro-smoke-01/upload/uav_tools.zip` was built (git-ignored), sha256 `c463bbbf2404a9707585f493808601cd5a703336b3d34eb8f34f729debd873d5`.
- **Blocked:** the photo path, consent reference, WAV path and audio source arrived as template placeholders. No input check was run, no manifests were built, and no private file was read.
- **Tests:** 55 unit tests OK.

## Final local preparation for the FlashHead Pro smoke test (2026-12-11)

### Completed (no spend, no Pod, no uploads)
- **Recording script:** the `A02-en-long` text is extracted from the corpus, and a local FFmpeg conversion command is given. The command was tested on a synthetic tone and produces mono 16-bit PCM WAV at 16 kHz with metadata stripped.
- **New `bench.py check-inputs`:** checks WAV format and duration, and photo type and size (from the file signature). It prints format facts only. A missing-file crash found in testing was fixed.
- **Transfer:** switched to the official template `runpod-torch-v280` (`…ubuntu2404`), because RunPod documents JupyterLab only for official PyTorch templates, and only when `JUPYTER_PASSWORD` is set. Upload and download lists are in [FIRST_GPU_RUN.md §4](FIRST_GPU_RUN.md#4-file-transfer-jupyterlab-browser-upload-and-download). The SSH alternative is described but not prepared.
- **Worker script:**
  - Labels: the two generations are now `run1_new_process_first` and `run2_new_process_repeat_cached_files`. No warm-model timing is claimed. Output is labelled "fixed-audio smoke test".
  - `CUTOFF_EPOCH` is enforced in the script, along with an operator `STOP` file and a `.sha256` written next to the archive.
  - Installs now use the preinstalled `uv`, because the Ubuntu 24.04 system Python is PEP-668 managed.
- **Schedule:** gates at T+15 (transfer), T+50 (setup), T+70 (work cutoff) and T+85 (terminate regardless). The 105-min / $3.00 limits are planned with 15 min of margin. The failure path puts shutdown first.
- **`make_bundle.py`:** builds a reproducible, code-only `uav_tools.zip` with LF line endings.
- **`.gitignore`:** now also covers `*.png`, `*.jpg`, `*.jpeg`, `*.webp`, `*.heic`, `*.tar.gz`, `*.tgz` and `*.zip`. `git check-ignore` confirmed that videos, private manifests, photos, archives and the bundle are all ignored.
- **Charges:** RunPod pricing docs (read 2026-12-11) give $0.10/GB/month for container and Pod-volume disk, and no ingress or egress fees.

### Evidence
- **Unit tests:** `python -W error::ResourceWarning -m unittest discover -s benchmark/tests` gives **55 tests OK**.
- **Worker script dry run:** a synthetic run in local WSL Ubuntu 22.04 (stubs only; no GPU, network or provider) exercised four paths:
  - full run: exit 0, both videos archived;
  - cutoff before `run1`: exit 3;
  - `STOP` file: exit 3;
  - failed step: exit 1.

  Every path produced a hashed archive. The timing figures in that dry run come from stubs and are not measurements.

### Not verified (only a paid run can do it)
Real installs, flash-attn wheel availability, JupyterLab on this Pod, GPU compatibility, output quality, and all timings.

### Blockers and next steps
Needed from the user:
- the recorded WAV, the photo path and the consent reference;
- approval of the plan, the limits, the deploy option and termination authority.

Then, before launch: validate the inputs, build the manifests and re-read the rate.

## Smoke-test planning and local preparation (2026-12-11)

### Decisions recorded
- The existing Pod and the 3 network volumes belong to the user's **other avatar project**. UAvatar-Live will not use, modify, stop or terminate them, or run commands in them.
- UAvatar-Live will use a **separate, short-lived Pod**, but only after the user approves the concrete plan.
- **Nothing was created or started.** The only provider calls were two read-only GPU catalog reads.

### Completed
- [FIRST_GPU_RUN.md](FIRST_GPU_RUN.md) was rewritten as a concrete plan:
  - **Hardware:** 1× RTX 5090 Secure at $1.39/h, 60 GB disk, no volume.
  - **Inputs:** clip `A02-en-long`, run twice (`run1`, `run2`), with `FLASHHEAD_LOSSY_ACCEL=0`.
  - **Time:** one-time setup vs per-test time, 27–95 min in total.
  - **Cost and caps:** $0.63–$2.20 estimated; caps proposed at 1.75 h / $3.00.
  - It also lists what to save, the inputs still needed, and the shutdown rules.
- `benchmark/pod/smoke_flashhead_pro.sh` (worker script):
  - It installs the pinned environment with a timeout on each step, downloads Pro-only weights with pinned revisions behind a licence guard, runs two generations, samples `nvidia-smi`, and packs a tarball.
  - It **has not run on any GPU.**
- `benchmark/pod/run_step.py` is the step timer. It records the upstream FlashHead chunk-log lines, labelled as upstream-reported.
- New `step_start`/`step_end`/`upstream_chunk_reported` events, with step, upstream and GPU sections in the summary.
- CLI: `verify-manifest` and `summarize --gpu-csv`.
- `benchmark/configs/flashhead_pro_smoke.json` is the proposed config. It contains no caps and no authorization.

### Evidence
- `python -W error::ResourceWarning -m unittest discover -s benchmark/tests`: **47 tests OK** (the 40 earlier tests plus 7 new ones: step success, failure, timeout, missing binary, chunk-log parsing, cross-clock step refusal, GPU CSV).
- `bash -n` passes on the worker script, and its embedded Python compiles.
- `validate-config`:
  - The smoke config is VALID for preparation.
  - `--mode execute` reports NOT READY: 1 error and 11 missing fields (authorization, caps, manifests, consent, pins, precision).
- `verify-manifest` returned OK on a matching synthetic file and MISMATCH (exit 1) on a tampered one. This used scratchpad data only.

### Blockers and next steps
- Waiting for user approval of the GPU, caps and scope.
- Needed from the user:
  - a consented photo and consent reference;
  - the frozen `A02-en-long` WAV;
  - a file-transfer method;
  - permission to create and terminate one Pod and run commands only inside it.

## Read-only RunPod inspection (2026-12-11, user-authorized)

### What was read
Pod list, Pod details, GPU catalog entry, account balance, network volumes, and pod/volume billing history. Only read tools were used. **No start, stop, create, modify or exec actions**, and nothing was downloaded or installed. Identifiers, IPs, SSH details and itemised billing are intentionally kept out of this file.

### Findings
- **Balance:** prepaid, consistent with the ~$105 reported.
- **One Pod, RUNNING when read:**
  - 1× RTX PRO 6000 Blackwell Server Edition (96 GB), Secure cloud, $2.69/h.
  - Image `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204`; 220 GB container disk; no volume attached.
  - Idle (0% GPU utilisation), no provider-scheduled stop.
  - **Later confirmed by the user to belong to the other avatar project.** Left untouched.
- **3 standard network volumes** (440 GB total, ≈$1.32/day), none attached to the Pod. Later confirmed as the other project's. Left untouched.
- **FlashHead Pro on this GPU:**
  - It is **not among FlashHead's documented GPUs** (those are the RTX 4090 and 5090).
  - It is the same Blackwell generation as the 5090, with ample VRAM.
  - Software compatibility (torch 2.7.1 pin vs the image's 2.8.0, flash-attn on this GPU, the FP8 path) and real-time speed are **untested**.
- **Licence wording corrected:** the earlier "legal sign-off" requirement had no basis in the project rules.
  - Evaluation of Pro is supported by its documented Apache-2.0 component terms.
  - Production use is flagged as not cleared, and no clearance process has been defined.

### Proposed (not authorized)
(Superseded by the smoke-test plan above: the existing Pod is not to be used.) The earlier proposal was 1.5 h / $5.00 on that Pod.

### Still needed from the user
- Which Pod (if any) UAvatar-Live may use.
- Run authorization and caps.
- A consented photo and consent reference.
- Frozen test audio.

---

## Prompt 03: Local benchmark tooling and evidence gaps (2026-12-11)

### Completed
- **Local benchmark tooling** in [`benchmark/uavbench/`](../benchmark/uavbench/), run as `python benchmark/bench.py`. It uses the Python standard library only.
  - Config validation in prepare and execute-readiness modes.
  - Corpus validation.
  - Avatar/audio manifests (SHA-256, size, stdlib WAV metadata; consent stays unknown until a reference is supplied).
  - A versioned JSONL event format (`uav.events/1`).
  - Metric summaries that refuse cross-clock subtraction, keep cold, warm, conversation and interruption metrics apart, apply the P95 sample-count policy, and compute cost only from a supplied rate and billable hours.
- **Tests:** `python -m unittest discover -s benchmark/tests -v` ran **40 tests, all passing** (CPU only, about 0.1 s).
  - A mutation check (disabling the same-clock rule) made a test fail, as intended. The code was then restored.
  - A CLI run on synthetic data, written to the session scratchpad and not the repo, produced the expected output.
- **Research re-verification** of FlashHead and Ditto. The corrections are in [MODEL_SCREENING.md §7](MODEL_SCREENING.md#7-corrections-made-in-prompt-03):
  - FlashHead **Lite is blocked**: the required LTX-Video 0.9 VAE is licensed for academic/research use only, excluding commercialization.
  - FlashHead **Pro** uses only components the model card documents as Apache-2.0. Those documented terms support internal evaluation. Production use is not cleared (see the ambiguities in MODEL_SCREENING §3.1). It remains the primary candidate.
  - **Ditto is blocked**: its required InsightFace detector is non-commercial only, and its checkpoint, landmark203 and HuBERT terms are undocumented. There is currently **no suitable fallback**.
  - FlashHead consumes **1.12 s (Pro) / 0.96 s (Lite)** of new audio per step. The "1.32 s" figure is the 33-frame window, and there is no lookahead beyond the current chunk.
  - Pro is published as real-time only on an **RTX 5090 with lossy FP8 acceleration**.
  - The H100 issue (#63) remains unresolved and undocumented.
- **[FIRST_GPU_RUN.md](FIRST_GPU_RUN.md)**: a handoff checklist for a bounded Stage 0 smoke test.
- The example config gained `authorization.authorization_reference` and `inputs.avatar_asset_manifest_file`. The P95 label "indicative" was renamed "exploratory" in the harness spec.

### Not done / not verified
- **No model integration.** No GPU adapter exists, and no fake adapter was written.
- **No live call and no GPU performance verified.** All PRD targets remain unverified.
- **No cloud actions, paid calls, downloads, repository clones or installations.** Only public web pages were read.

### Remaining blockers before the first GPU run
- From the user:
  - RunPod GPU type and count, Pod configuration, complete hourly rate and storage charges.
  - Runtime and USD caps.
  - Explicit authorization for the run.
  - A consented reference photo and consent reference.
  - Frozen fixed audio (at least `A01-en-short` and `A02-en-long`).
- GPU compatibility with Pro is unknown. Real-time has been published only on an RTX 5090.

### Next proposed step (Prompt 04, pending the inputs above)
Write the FlashHead Pro worker adapter with event instrumentation. Then, only with authorization and caps, run the Stage 0 smoke test from [FIRST_GPU_RUN.md](FIRST_GPU_RUN.md).

---

## Prompt 02 — Model screening and benchmark preparation (2026-12-11)

### Completed
- **Public web research** on the official repos, LICENSE files, Hugging Face model cards, papers and project pages.
  - **Shortlisted:** SoulX-FlashHead, Ditto, Live Avatar (Alibaba Quark), SoulX-FlashTalk and MuseTalk 1.5.
  - **Screened out:** AURA (non-commercial), AVTR-1 (non-commercial renderer and streamer), AvatarForcing (weight licence not stated), OmniMate and Omni-LiveAvatar (not released), and StreamAvatar (paper inaccessible).
  - Details are in [MODEL_SCREENING.md](MODEL_SCREENING.md).
- **Conditional recommendation:**
  - Primary: **SoulX-FlashHead** (Lite first, then Pro).
  - Fallback: **Ditto**.
  - Both depend on resolving the licence questions and on GPU compatibility.
  - Live Avatar and FlashTalk are quality references only. Each needs 5–8 high-end GPUs per stream.
- **Benchmark preparation:**
  - [`benchmark/corpus.json`](../benchmark/corpus.json) holds the text cases only.
  - [`benchmark/config.example.json`](../benchmark/config.example.json) holds the run contract, with unknowns set to `null`.
  - [BENCHMARK_HARNESS_SPEC.md](BENCHMARK_HARNESS_SPEC.md) covers result fields, timing correlation, stages and budget gates.
  - [BENCHMARK_PLAN.md](BENCHMARK_PLAN.md) and [ARCHITECTURE.md](ARCHITECTURE.md) now link to these.
- `.gitignore` now also covers `benchmark/runs/`, `benchmark/results/` and `benchmark/audio/`.

### Not done / not verified
- **No model or inference verified.**
  - Nothing has been cloned, installed or downloaded.
  - Nothing has been run on any GPU, local or cloud.
  - No audio has been generated.
- **No cloud or paid service activity.**
  - No RunPod access.
  - No voice or LLM APIs called.
- All upstream speed and quality figures are **published claims**, not our measurements.
- All PRD performance targets remain **unverified**.

### Unresolved evidence gaps
See [MODEL_SCREENING.md §6](MODEL_SCREENING.md#6-remaining-evidence-gaps). In short:
- Weight-licence clarifications: FlashHead #86/#88, Ditto ONNX components #97/#98, Live Avatar #61.
- FlashHead first-frame latency, audio buffering, A/V sync, and behaviour on Hopper GPUs.
- Ditto online-mode correctness and VRAM.
- Listening-state quality. No shortlisted model documents a listening state.
- Hindi and Hinglish behaviour.

### Missing prerequisites (block the first GPU run)
- RunPod GPU type and count, Pod configuration, the complete hourly rate, and storage charges.
- Explicit spend and runtime caps for the run, and authorization to execute.
- A consented avatar reference image (or video, for MuseTalk), with a consent record.
- A licence decision on whether evaluating FlashHead Lite/Pro and Ditto is acceptable.
- A decision on how the Suite A audio is produced (human recording vs TTS), plus confirmed pronunciation of UAvatar, Nancy, UBOSS and UCXO, and a native-speaker check of the Hindi and Hinglish text.

### Next proposed step (Prompt 03, pending authorization)
Implement the benchmark harness locally (worker-side timing, manifest hashing, result writer) without GPU spend, and freeze the Suite A audio once its source is decided. After that, a Stage 0 smoke test on a user-specified RunPod GPU, under explicit caps.

---

## Prompt 01 — Foundation (2026-12-11)

### Inspected
- Project root: `C:\Users\USER\Desktop\UAvatar-Live`. It was empty and not inside any Git repository.
- Local tools (read-only version checks):

| Tool | Result |
|---|---|
| OS | Windows 11 Pro 10.0.26300 (Git Bash / MSYS2 + PowerShell 5.1 available) |
| Git | 2.56.0.windows.4 |
| Python | 3.12.10 (`python`, `py`); `python3` alias not available |
| pip / uv | pip 25.0.1 / uv 0.13.10 |
| Node.js / npm | v26.13.0 / 11.20.0 |
| FFmpeg / ffprobe | 9.1 (gyan.dev full build) |
| Local GPU | NVIDIA GeForce RTX 3050, 8 GB, driver 610.88. **Local dev GPU only, not the RunPod GPU.** |
| Missing | pnpm, yarn, bun, conda, Docker, runpodctl (none installed; not required yet) |

### Created
`AGENTS.md`, `CLAUDE.md` (imports AGENTS.md for Claude Code), `README.md`, `checklist.md`, `.gitignore`, `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/BENCHMARK_PLAN.md`, `docs/BUDGET.md` and `docs/STATUS.md`. A local Git repository was initialized, with no commit and no remote. The Git author is unset.

### Not done
No cloud actions, no installs, no downloads and no inference. No live avatar output exists.

### Windows checkout follow-up (2026-12-21)
- Applied the verified patch directly to the clean local Windows UAvatar-Live checkout at 58edc16. No push, design changes, GPU or paid API use.
- Windows: 8 local pilot tests, 227 Sales assertions, 24 offline examples and frontend typecheck passed. Existing UI returned HTTP 200 on loopback and the voice backend health endpoint confirmed the CPU-only sales-pilot-local profile, video disabled.
- Verified both Kokoro files against the hashes of the upstream release files tested in the CPU baseline. Physical microphone/speaker interaction is pending; server health is not a browser audio or video result.

### Caller identity and dynamic-model preparation (2026-12-21)
- A laptop browser call produced two replies in the no-network rehearsal; the customer reported repetitive text. Recorded values for those two turns were 1.81–1.87 seconds to first playout, one reported stop at 244.5 ms. STT took 1.49–1.52 seconds. These are small-sample client telemetry, not a latency SLA or acoustic echo finding.
- The existing local UI now passes a validated display name only to a loopback voice call; the first greeting and exact name question are handled locally. The entered profile name is not put in the provider prompt or saved in reconnect state. Kokoro speaks UCXO as separate letters without altering captions.
- Added tests for named greeting, call isolation, name recall, pronunciation, and the Groq adapter with mocked HTTP. Four new tests, eight pilot tests, 227 Sales checks and frontend types passed. Rehearsal backend restarted on Windows; no physical post-fix result has been recorded.
- Groq adapter activation is ready behind the explicit local-only Free Plan configuration. No key or Free Plan declaration was configured when the server was restarted. No live API call or GPU use. See the local launcher instructions below.
- Final Windows loopback: named greeting playback completed and local name recall passed with a fictional caller and synthetic mic. The greeting is excluded from end-of-speech latency metrics because it precedes buyer speech.
### Phase 2: Groq Free Plan voice enabled (2026-12-21)
- The owner confirmed the Groq organization is on Free Plan. Saved that confirmation in the ignored local configuration; the key stayed on the machine. A harmless streaming query verified the key, then the existing localhost backend was restarted in groq-sales-local mode with CPU speech and video disabled.
- The synthetic voice smoke passed 5/5 on the running server: name greeting/recall stayed local; three different answers used the actual model; the call explained UCXO approvals, made no price or SAP commitment, and respected a meeting refusal. This is not full Sales regression on the live model or an external product approval.
- Simulated-playout timing for three Groq turns: 3.00-3.49 s from speech end; STT 613-727 ms, first Groq token 496-646 ms, first TTS chunk 1.56-1.86 s. The one-second target is not met; speech synthesis is the biggest measured delay on these turns. The separate deterministic CPU fixture passed five checks, including 181 ms simulated interruption. Do not compare that fixed-copy path directly to Groq latency.
- Four caller tests, eight pilot tests, 227 Sales checks, frontend TypeScript, and 55 offline benchmark-harness tests passed. No redesign, dataset changes, or paid GPU activity. No photo, raw recordings, or gesture clips sent as test input.
- Remaining voice acceptance: physical Chrome mic with headphones and speakers, repeat an accented English question, check echo and interrupt/recovery, then measure repeated latency. After that, freeze a cleared portrait, a short baseline WAV, and expected outputs before any separately approved video render; see FIRST_GPU_RUN.md. The 55 harness tests used fixtures, not a real device or render.
- Three-phrase CPU-only Kokoro comparison (identical text and voice): median about 2.91 s / 1.97 s / 2.01 s for 1 / 2 / 4 threads. Two and four were too close to justify a change on this small sample, so the existing four-thread launcher is retained.

### Phase 2 latency tuning and roadmap review (2026-12-21)
- The local Groq Sales voice prompt now asks for a short, complete opening that directly answers the caller, without filler. Kept the same voice, model, speech recognition and chunker. Added first-text-to-synthesis, first synthesis lock-wait, and sent-to-playout-ack metrics for the local mode.
- Isolated CPU speech comparison: three short natural openings synthesized about 0.23-0.40 seconds faster than their longer counterparts (two warm repeats each; not a playback test). The current prompt passed the five synthetic-call checks; the three generated turns were 3.98, 2.74 and 2.34 seconds vs 3.49, 3.23 and 3.00 before. Median 3.23 to 2.74 seconds; one reply regressed. One caller only, modeled playout, no P95 claim.
- A stricter alternate prompt was not retained: synthetic turns 2.87, 8.33 and 5.56 seconds, with both STT and TTS considerably slower on the last two. No wait for the TTS lock was measured in either one-call run; competing calls were not tested. First Groq token was under 0.6 seconds in the tuned runs, so speech generation is the first local component to optimize. Keep the one-second goal open. No change to GPU, public deployment, or datasets.
- The uploaded playbook's Phase 2 desktop + phone acceptance is not met yet. A narrow curated prompt is live, not a source-backed knowledge lookup. Finish mic/speaker QA, latency, source lookup and the consented video inputs before a separately approved Phase 3 video render.
### Phase 2: one-second path for standalone UCXO facts (2026-12-21)
- Added a narrow local route for the first standalone overview or approvals FAQ. It requires high-confidence recognition, no prior conversation or resumed/altered meeting state, and a complete known question. Uses the same Nancy Kokoro voice with startup-generated audio and the source ID on captions; no Groq request for those answers. Open-ended, compound, low-confidence and contextual questions do not match this route. No caller names/transcripts are retained in the cache. The source is pending owner review before any external pilot.
- Ran three fresh calls through the actual Windows localhost server with synthetic speech/playout: 1030, 997, 1045 ms from speech end to reported first audio. All three matched the local FAQ with its caption source and heard one substantive chunk. This is not evidence of a one-second general Groq turn or real browser acoustic timing.
- CPU A/B: original Kokoro median 1.19 s to synthesize four fixed opening lines. The smaller upstream model-files-v1.0 INT8 variant took 3.18 s median; not enabled. The newer model-files-v1.1 INT8 asset passed its published SHA-256 check but the pinned ONNX Runtime CPU provider cannot run its ConvInteger node; not enabled. The live voice and full-precision model remain unchanged.
- Six caller/route tests, eight rehearsal tests and 227 Sales checks passed. No GPU, RunPod, deployment or data change. Next: measure real browser latency, then test faster speech recognition/synthesis candidates for generated turns while preserving pronunciation and pauses.
- Follow-up regression on the running FAQ-enabled server: all five dynamic voice checks passed. Three generated turns took 3.64, 7.43 and 6.13 seconds in this small run; first Groq token was 0.49-0.57 seconds, while first synthesis took 2.05-4.52 seconds with no measured lock wait. Do not extrapolate the warm FAQ time to open-ended turns. Investigate the large CPU speech variance before any pilot or paid compute.
### Phase 2: prevent cancelled turns from taking the CPU (2026-12-21)
- Groq Sales local ASR/TTS now abandon a cancelled turn while it waits for the shared CPU lock, rather than starting expensive work after the earlier turn frees the lock. Already-running inference is not preempted. The local spoken-reply consumer also stops waiting for text after cancellation. Unchanged speech weights, voice, beam and endpoint settings; no change to the hosted or video providers.
- Verified both waiting stages exit while the inference lock is still held (two targeted concurrent fixtures). Also passed 6 caller/route, 8 rehearsal, 55 unit and 227 Sales checks. The 1-second FAQ route remains distinct from open-ended Groq speech.
- A/B on the laptop under simultaneous synthetic transcription: standard four-thread Kokoro median was 2.07 s then 2.86 s in two controls; four threads without spinning was 2.39 s, and two without spinning was 2.93 s. Control drift is too large to claim a tuning win. Standard settings retained. The laptop was on battery with the Balanced plan during this check; power settings were not changed.
- Phase 2 urgency: test a real interruption and a thinking pause on Chrome with headphones and speakers, repeat on phone, and establish stable open-ended median/tail before approving Phase 3. The curated fact allowlist still needs owner review and measured source-backed lookup. Phase 1 collection only is complete; Phase 3 preparation is offline, real render and video timing have not started; Phase 4 invite-only remains gated.
- After the restart, the Windows Groq speech smoke passed its five automated assertions and generated three turns in 3.34, 2.73 and 2.38 seconds (synthetic mic/playout, laptop remained on battery). First TTS took 0.89-1.69 s. This was not a controlled causal comparison, and the one-second dynamic target is still open. Human review also spotted that "pricing is not set yet" is stronger than the available evidence; the overclaim is a reminder to gate the pilot on approved facts and stricter wording checks.
### Phase 1 data experiment and Phase 2 source grounding (2026-12-21)
- Local archive metadata checked: Nancy_Sales_Master_Dataset_v1.zip has 55 files, including 27 PDFs and 17 WAVs, and zero video members. No unknown recordings or PDFs were extracted, indexed or transmitted. The newer Drive archive was not accessible from this session; do not infer its contents or consent from the local v1.
- Ran the CPU skill-router training probe on nine original English roleplays, then added ten selected English start/switch turns from four original DS30 scenarios. On ten separate held-out scenarios, both versions only matched one exact top label. English pilot excludes the Hinglish examples. The holdout includes live-turn-taking, an unsupported classifier label; overall this small test is a reliability gate, not a production accuracy estimate. The experiment is not enabled in Nancy; no private dialogue was sent to Groq.
- Added a small local topic-controlled facts lookup built from checked UBOSS first-party pages for UCXO, UAvatar and demo enquiries. Previous conversation only informs recognizable follow-ups. Missing facts do not fall back to invented claims. Unit checks verify price/SAP uncertainty and no source URL injected into spoken copy. External pilot approval and broad product corpus coverage remain open.
- Added a default-deny gesture-manifest verifier covering rights flags, matching media hashes, camera pairing and capture-group isolation, plus the pilot recording and evaluation plan. No approved capture was presented, local v1 has zero video, and no avatar weights were trained. The current portrait/audio renderer needs a separate hand/torso control path.
- Source/manifest tests 3 passed, caller 6, pilot 8, cancellation 2, core 55 and Sales 227. No RunPod/GPU, external deployment, uploader or sharing change. Phase 2 physical browser and phone acceptance remains open.
- Running Windows synthetic voice smoke (five existing assertion checks passed): three generated turns reached first audio in 2.60-2.92 s. An extra human review caught an unsupported reminders claim, so the local source rules were tightened, the server restarted, and two typed Groq spot checks passed for approval wording and price/SAP uncertainty. These are narrow checks, not a guarantee against unsupported product claims or a repeat physical-mic timing for the final prompt.
### Phase 2: local Nancy portrait, video-path audit, and source index (2026-12-21)
- Reviewed the avatar registry, join/call screens, WebSocket/conversation flow, local/hosted launchers, renderer capability flags, and FlashHead/InfiniteTalk benchmark workers. The current registry has one Nancy profile, not 20 wired profiles. The CPU Sales profile disables both real/live and delayed-video providers by design. FlashHead is the stream-capable benchmark path; InfiniteTalk handles separately rendered replies.
- Verified the private 1672x941 Nancy desk PNG against the project handoff manifest and served it only from the loopback pilot API, with private/no-store headers. The Vite frontend proxy served the exact bytes. TypeScript passed. Chrome automation timed out; no physical camera/mic call was claimed. This still does not animate Nancy or enable a real call.
- CPU-only fixture test with the local portrait and test-only FFmpeg/Pillow passed MP4 creation, token serving, playback states, abort and stale-clip checks and the fake worker contract. Upstream checkout tests stayed skipped. WAV duration is verified directly from WAV frame count and rate, without requiring ffprobe. No real avatar-model inference or training ran.
- Indexed all 27 v1 Sales PDFs locally: 1074 pages, 1072 text pages, 2225 text chunks. The two pages with no extracted text had no PDF images or paint operations. Validated retrieval for objection handling, negotiation, cold calling and closing. A synthetic input said "Find local sales notes about objection handling" and Nancy spoke the page reference DS08 page 14 without a Groq request. The corpus stays on-device; no PDF, CSV excerpt, recordings or holdout cases were sent to a provider. A queryable document index does not fine-tune Groq.
- Existing public-source cards remain Nancy's only upstream product facts. It is not safe to insert arbitrary books, synthetic sales claims, or raw third-party material into customer answers. Gesture training is explicitly deferred until a real visible avatar and appropriate footage/approval. Real video needs the chosen compatible renderer, animation-use consent, quality checks and separate compute approval.
- Full local text indexing finished: 100,000 synthetic Sales conversations and 44,884 retail examples indexed (alongside the 27 PDFs), 152,715 total searchable chunks, no CSV errors. SQLite quick_check passed and all three collections returned search results. Raw recordings, embeddings and holdouts remain excluded; no full-corpus source text is sent to Groq.

## Dec 21 - Local Sales answers with sources
Two additional high-confidence first-turn FAQs now use cited local audio: UCXO forms and UAvatar AI. The same synthetic speech measured 3.95 to 1.01 seconds and 3.62 to 0.96 seconds to first simulated playout. The mixed SAP/price turn still used Groq and stated neither is confirmed (2.74 seconds). Buyer prompts take selected first-party facts and brief sales technique only; a mocked regression verified no private index access from the buyer path. The raw dataset stays local, not fine-tuned. External fact review and physical mic/browser validation are pending; renderer, gesture work and GPU spend remain paused.

## Dec 21 - Nancy portrait and voice continuity
The call-room still now fits without cropping at different aspect ratios. The local Groq voice path preserves split user speech before playout but does not merge an audible reply's original utterance into a new interruption. An exact everyday avatar definition can be answered locally even as a follow-up; other everyday definitions do not require a product match to answer directly. Local synthesis prefers a complete short opening or a substantial clause rather than forcing a cut at 48 characters. No renderer or GPU was used. Physical speaker and microphone verification remains pending.

Synthetic call evidence: the interrupted product reply stopped in 203 ms, and the stand-alone general definition began in 933 ms with one audio chunk. The open-ended document-control answer began in 4.19 s with one 154 ms playout gap. It still inferred unverified document management behavior, so this is not an approved product-answer regression pass. Review or constrain those longer answers before the invite-only pilot. 26 focused regressions and the frontend build passed.

## Dec 21 - Phase 2 local Sales acceptance
The roadmap's implementation and acceptance steps are tracked in [NANCY_PHASE2_LOCAL_ACCEPTANCE.md](NANCY_PHASE2_LOCAL_ACCEPTANCE.md). The former unverified document-control response is replaced by a directly cited local answer. The six local turns in the full synthetic Sales call had a 1.02 s median; the open Groq control remained 4.79 s. Five invite checks, HTTP gate integration, 32 targeted tests and the frontend build passed. The Phase 3 preflight froze a 5.44 s 16 kHz original audio sample and a local hash manifest; no permission-to-animate confirmation, cloud run or GPU spend. Phase 2 engineering is in place for the narrow local Sales flow, not signed off: real desktop and phone rehearsal and owner source review remain outstanding.

## Dec 21 - Phase 2 from-start Chrome recheck
Expanded local reply coverage to all eight Sales coaching skills and added explicit reference-only search for synthetic and retail examples. Verified on-device rows and separate source IDs for PDFs, synthetic and retail. Real Chromium desktop and mobile-sized runs passed with synthetic mic, covering join, still portrait, voice/captions/source, refusal of invented prices/SAP, coaching, caller name and end-call cleanup. Measured replies started in 1.13-1.52 s; desktop interruption stopped in 216 ms. No new GPU, RunPod, deployment, dataset upload or model fine-tune. Pending acceptance: real mic/speakers and physical phone plus fact owner sign-off.

## Dec 21 - Full-frame Nancy still and Phase 2 acceptance recheck
Voice call now uses the entire 1672 x 941 Nancy portrait as a centered, uncropped foreground, with a blurred same-image fill behind it at the full call-frame width. Main image is unaltered. Verified both layers and the clickable source in real Chrome desktop and mobile-sized layouts with synthetic mic, including call controls. Local replies measured 1.07-1.33 seconds over six turns and desktop barge-in stopped at 214 ms. Frontend build passed. Public source pages were rechecked and the exact card scopes listed for owner review. Real microphone/speaker and separate physical phone tests plus owner sign-off remain; no deployment, network sharing, gesture training, or GPU changes.

## Dec 21 - Local live video protocol rehearsal and name
Loopback Sales now offers a CPU-only Local video rehearsal. Spoken greeting and name recall use the entered, sanitized session name without adding it to Groq prompts or retained Sales conversation history. Video mode greets only once the browser paints the first frame. The labelled non-human graphic exercises the existing live renderer protocol and is neither a real likeness nor a trained gesture model. In desktop Chrome with synthetic mic: named welcome, first video frame, 542 relayed fixture frames, sourced replies, interruption, name recall and End Call all passed. Rehearsal replies began in 2.67-3.51 s in that run; barge-in stopped at 277 ms, not a release pass against 250 ms. 31 targeted tests and frontend build passed. Local Sales ZIP eligibility check: zero video entries and zero cleared paired takes. See NANCY_LOCAL_VIDEO_REHEARSAL.md for 12 recording/test scenarios and the missing rights/renderer gates. No GPU or RunPod action.

## Dec 21 - Square Nancy call window
Voice and local video rehearsal now use a large responsive square with the intact centered photo. A blurred copy fills the borders; captions sit below rather than covering the portrait. In rehearsal the actual CPU transport canvas is an inset Stream test tile above the foreground, so it no longer replaces Nancy's still. Validated desktop rehearsal (590 x 590; 537 fixture frames), mobile-sized voice (364 x 364), no cropping, name/source/captions, and End Call. No change to the real renderer, motion training, camera permissions or GPU.

## Dec 21 - Meet-inspired call room
Widened the local Spotlight stage from a 590 px square to a 1336 x 512 px frame on the same 1366 px laptop browser. Added a real side-by-side layout control with optional self-view; the full uncropped original, compact bottom controls and separate fixture tile remain. Chrome desktop video rehearsal and mobile-sized voice passed; both exercised layout switching, simulated camera on/off, captions, sourced answers and End Call. Build passed. No new gesture ZIP was available for inspection; GPU and publishing off.

## Dec 21 - Reference-image call room
Updated the local call interface to the supplied dark theater reference, with an uncropped large still, lower-right self-view/camera-off tile, and centered circular mic/camera/end controls. Controls and caption/source links remain functional; real animation and gesture training are unchanged. The knowledge/gesture ZIP handoff is intentionally deferred until the user reviews the look.

## Dec 21 - v4 combined dataset audit
Verified the supplied archive index and reused the unchanged v1 KB inputs. 119 MP4 entries: 102 reference and 17 synthetic/test entries; no cleared human gesture training. Read only selected original text/metadata and the six synthetic paired clips, verified 1,425 frame-label ticks per camera, and ran a CPU Sales router trial (2/8 held-out, disabled). No private source content sent to Groq, UI unchanged, no GPU. Phase 2's actual-device/owner acceptance and gesture rights/renderer gates remain explicit.

## Dec 21 - Actual local CPU fine-tuning trial
Trained a separate SmolLM2-135M LoRA Sales behavior adapter. 36 updates, 38 bounded original examples, eight unseen reference checks (loss 3.4810 to 3.2165). Generated safety/reliability edge cases are not pilot-ready, so the local call still uses its existing provider and knowledge set. A separate learned five-signal synthetic gesture experiment did not improve real gesture capability and is off. Human rights reconciliation remains pending; no real clips used, no paid/cloud/GPU training. Read NANCY_CPU_FINE_TUNE.md for reproducibility.

## Dec 21 - Second local CPU fine-tune and Phase 2 limits
V2 ran on local CPU. Strict generation regression improved 0/14 to 5/14; nine failed, including an invented Oracle limitation and unclear refusal/booking. Saved as a separate experimental adapter; the current Nancy source-grounded local flow and Groq fallback are unchanged and reachable. Re-verified the exact 5.44 s test WAV and Nancy still by hash for the optional first render; motion/likeness approval and the separate GPU authorization remain open. Physical browser call acceptance and approval of outgoing fact cards are still pending. No GPU or RunPod, and no uncleared human footage.

## Dec 21 - Phase 2 training and live-render verification
- Rechecked both private SQLite indexes in read-only mode: 27 PDFs, 2,225 PDF chunks; 152,715 chunks in the full reference index. This index includes 100,000 synthetic Sales source rows and 44,884 retail rows; not the entire raw CSV and not model-weight training.
- The previously approved Qwen3-8B job was a 20-step QLoRA smoke on 24 fictional conversations; it is neither the active Nancy model nor product-accuracy evidence. Added a local-only paired evaluation tool, verified the 26 frozen holdout prompts, and tested rejection of modified, duplicate and training-overlapping cases. Generation and grading have not run on the adapter. The tool separates blind review sheets from the model/timing key and does not report its generation timing as call latency.
- The local laptop has Intel Iris Xe and about 15.7 GiB system RAM, no detected CUDA device. No new paid compute, uploads, deployment, or renderer activation. The FlashHead worker is portrait/audio-driven; it does not receive learned hand/torso controls. The combined archive audit contains 119 MP4s, with 102 human reference entries and 17 synthetic/QA clips; the local source review does not record clip-level authorizations clearing the reference-only entries for training.
- The existing video path remains a labelled CPU transport rehearsal. The full-motion live acceptance and a real manager recording remain open. Before training, reconcile archive-source scope, identify a renderer with explicit hand/torso control, then test an untouched listening/objection/interruption/refusal take in a real call. Do not promote an adapter until a blind base-vs-adapter review passes held-out relevance and hard-fail limits.

- Latest verification: 46 backend tests and frontend build passed. Desktop synthetic Chrome video rehearsal passed after fixing a timing race in the test (wait for metrics for the matching coaching reply). 1,686 fixture frames; 12 grounded/coaching replies at 1.099-1.534 s to first audio (median 1.182 s); interruption 192.9 ms; no gaps reported on completed measured replies. Mobile-size synthetic voice passed, not a physical phone. No new paid compute.

## Dec 21 - Verified pricing and closed gaps exposed by the text benchmark
- UBoss's public homepage, UCXO.ai homepage, and the official UCXO and UAvatar product pages were reachable. No numeric product rates were found on the checked pages. Use an owner-approved price sheet or quote as the source, not the 8B adapter, archived sales examples, or an assumed price.
- The 26-prompt text-only comparison rejected promotion: the base scored 7 strict passes / 6 hard failures, and the adapter 6 strict passes / 5 hard failures. The approved disposable Pod was terminated; this was not additional fine-tuning and real gesture training did not run.
- The local grounded route now handles fixed-rate commitments, billing currency/tax, trial sign-in, audit access, camera handling and revision sign-off without sending these test prompts to a language provider. The checks also leave general definitions available. No new GPU or paid API run.

## Dec 21 - Phase 2 step-by-step closeout and motion interface
- Saved NANCY_PHASE2_CLOSEOUT_PLAN.md. The local Sales playback pipeline can now include a bounded, turn-scoped gesture cue when a non-rehearsal worker declares full motion capability. Existing fixture and portrait/audio workers keep their previous message. No live rig/configuration, weights, public deployment, or camera permissions changed.
- The tested worker-side reference drops a canceled or superseded turn; the evidence checker rejects rehearsal, insufficient samples, rights/identity gaps, and missed timing/FPS/lip-sync thresholds. 54 automated backend tests passed, including actual turn routing to a mocked rig, capability negotiation, non-replay, and negative acceptance cases.
- Next dependency is the authorized Nancy face/body rig on an accessible workstation or renderer, then cleared first-party takes and the actual live clip. Model-weight and motion training are not marked complete. No paid compute was started.

## Dec 21 - Open-source face-first correction
- Replaced the rig-first requirement with the opt-in face profile, pinned to one exact portrait for listening and speech. The FlashHead worker recognizes LivePortrait idle/listening/thinking segments by state, uses forward playback for the new state library, and does not claim trainable hands or torso. Speech rate uses the same Kokoro voice; on the test lines, ordinary versus styled audio was 3.691 vs 3.776 seconds and 2.069 vs 2.133 seconds. This is audio-only duration evidence and not quality or live latency.
- The renderer work and synthetic protocol tests are implemented. No real face weights were trained or live Nancy animation rendered: the portrait-use record still says pending, the checked laptop has no CUDA, and no new RunPod workload is approved under a specific cap. The updated acceptance gate requires real held-out facial and speaking evidence, plus natural visible hands and torso, without requiring separate upper-body training.

## Dec 21 - Actual local face expression proof
Animated the approved frozen Nancy portrait with pinned LivePortrait on CPU; full silent one-second video decoded (25 frames, 1672x940). Blink and slight nod/smile visible, no changes outside the face mask in raw frames, endpoints identical. Actual generation was only 0.12 fps, not live. Added an opt-in FlashHead Pro setup/boot variant with its matching Wan VAE while preserving Lite defaults; shell syntax checked, not run on GPU. Scoped local likeness approval saved privately. No live speech renderer, gesture fine-tune, paid workload, or media upload.
