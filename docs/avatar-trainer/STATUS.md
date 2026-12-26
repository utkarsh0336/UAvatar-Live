# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next prompt:** 13, only when the owner says so. 8 to 12 were done on the desktop on 26 December 2026; the owner said to stop after 12. The owner decided on 25 December 2026: the desktop stops after prompt 4. The laptop did 5, 6 and 7. Now the desktop is needed: 8 to 12 want its GPU, and 13 wants the numbers measured in 9 to 12. Prompts 14 to 17 never start without the owner's yes and a limit in rupees.

| Prompt | State | Tried on | Evidence |
|---|---|---|---|
| 1 The foundation | **done** | desktop, Linux, GitHub | a fresh clone on a PC without Python: one command, 47 s, all 37 tests pass, the pages open; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51766562464) green on Windows and Linux |
| 2 The service | **done** | desktop, Linux, GitHub | every call of the contract has tests, 76 in all, and each line of "Done when" too; 500 MB out and in again with at most 81 MB of memory, every file identical; started with the real sample Eitan; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51773294986) |
| 3 Jobs, costs and the practice run | **done** | desktop, Linux, GitHub | through the calls alone from the upload to `ready` in 60 s; service and worker killed hard at three moments, then each of them alone: the run goes on, and `logs/jobs.log` proves that nothing that was finished was made twice; a limit of ₹300 stops below ₹300 and goes on with a higher one; two avatars at once do not mix. 113 tests in all; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51781505175) |
| 4 The pages use the service | **done** | desktop, Linux, GitHub | `verify-trainer.mjs` in Chrome and Edge: 84 checks. The whole way with the mouse, the whole way with the keyboard alone, a real person with a form in two windows, a phone, and a service that is not there, goes away and comes back. All pages looked at, 1440 and 390 pixels wide. Without the switch `verify-studio.mjs` passes as before, and a build is the preview even on a PC with the switch. 106 Python tests; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51787773911) |
| 5 Photos and checks | **done** | laptop, GitHub | Eitan's 27 pictures pass, each at its place; Noa's 19 pictures with a face are "another person" against his front photo; each of seven drawn clips is judged right (one good, six with one mistake each); the practice run uses every check without a GPU. Values below. 121 Python tests; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51828499213) green. `verify-trainer.mjs` on the laptop: all 85 checks green, five visitors at once. The voice check ran on the desktop with the real faster-whisper, see below |
| 6 Smart board, player and timeline | **done** | laptop, GitHub | `#teacher/eitan` teaches the sample lesson in 99 s, captions, pause, one step back, pages, close-up and board, full screen. `verify-teacher.mjs`: 17 of 17 checks in Chrome. The tip lies on the stroke at ten moments (0 px each, 6 allowed); no silence over a second except after the three questions to the class; the face never leaves the picture and every finished line can be read once; 20 random stops in real time: 57 strokes, none lost or doubled; phone width; clips mode with drawn practice clips cut out by their masks. Six screenshots and the phone looked at, compared with `look_like_this.jpg`. 127 Python tests (200 random lessons among them), 9 node tests (`npm test`, now also on GitHub); [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51863063279) green |
| 7 Movement decisions and the live session | **done** | laptop, GitHub | 200 random lessons, cheerful and serious: no nod, smile or praise before an answer is checked, no jump, no second without a plan, nothing cheerful in a serious lesson, the limits of repeating kept. `verify-teacher.mjs` with 300 ms on each way of the line, 20 of 20: the sample lesson through WS `/avatars/{id}/live` from the first to the last stroke (57 of 57, 100 s for 99 s); the connection cut ten times, back each time after 0.3 to 1.2 s at the right stroke; "stop" in 38 ms. `python -m trainer.live.rehearse` writes the whole plan. 136 Python tests, 9 node tests; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51866791084) green. On the desktop the lesson ran once more, with the small model: 21 of 21 checks. The model was not better than random for an independent blind judge, so the random choice stays, see below |
| 8 Questions: listen, answer, go on | **done** | desktop, GitHub | `verify-questions.mjs` in Chrome with the real voice, ear and language model: 20 of 20 questions right or honestly “not sure”, each time on at the same stroke; a spoken question, “Not yet” up to the human teacher, two questions at once. With the stand-in behind an address the same, without another change. Values below; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51897637749) green on Windows and Linux |
| 9 The desktop's own GPU: pictures and poses | **done** | desktop | From Eitan's front photo alone five other sides that pass every check; all eight poses pass: where he faces the class the head differs by 0.24 % in size and 0.5 px in place at most. A pose takes 2 to 3.5 min for four tries, with 5.6 GB. Every picture looked at enlarged, beside the real photos. `verify-trainer.mjs` 105 of 105 checks in Chrome. Values below; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51926752632) green on Windows and Linux |
| 10 Movements: from two pictures to a finished clip | **code ready, clips wait for the owner** | desktop | not done yet: the owner has to accept all twelve clips of `first_test`. On 26 December 2026 the owner accepted seven as final: `wait_1`, `talk_open`, `listen_3`, `write2_1`, `back_2`, `up_2`, `down_2`. The other five were made again in the evening, pass every check, and wait for the owner's look: `to_board_1`, `to_class_1`, `step_aside`, `point_2`, `ask_1`. The owner decided the same evening: what is not final is made better later, on a free cloud GPU; until then no more clips. A clip of 81 pictures takes 8.3 to 11.3 minutes in the model and 2 to 3 more for finishing, with 6.26 GB at most. Joins in the sample lesson with all twelve clips: 69, none left out, the largest 0.81 of the usual change from picture to picture (1.0 allowed); a leap of 12 pixels put in on purpose was found at all 44. The code, its tests and the player are complete. Values below |
| 11 The voice | **done** | desktop | the owner let Claude choose one of the four voices: “calm”. The 20 test sentences are understood completely, each at its first try (95 % wanted); the whole sample lesson is spoken in this voice, 23 of 23 parts at their stroke. After a question the ready sentence comes in 0.009 s at most, but the first word of the answer itself takes 6.2 s in the middle and 13.5 s at most: too slow on this card, a number for the rented GPU. Values below |
| 12 Face and lips | **done** | desktop | with the stand-in, the lesson and five questions in both views and both settings; the lips at most 52 ms from the voice (100 allowed), measured on recordings of the page. `verify-face.mjs` 21 of 21 checks, with the smart board over the whole picture. The real face made a film of 18.5 s on this card, 25 times slower than live. Expressions: none of the 16 is made yet, all stand in the queue of the desktop. Values below |
| 13 AMD, Modal and RunPod, ready but not used | **Modal ready (code, key store, Volume, practice); RunPod, AMD, AceCloud: code with stand-ins** | laptop | see “Prompt 14 on Modal: the plan” below; `trainer/tests/test_modal.py` |
| 14 First test on a rented GPU | **the owner's yes for Modal (27 December 2026); the lead session starts each GPU step** | | |
| 15 The full training of Eitan | needs my yes | | |
| 16 The live lesson, end to end | needs my yes | | |
| 17 Online: classes on the website | needs my yes | | |
| 18 The last check: everything end to end | open, desktop | | |

## Prompt 14 on Modal: the plan (laptop, 27 December 2026)

**The owner's decision of 27 December 2026:** some of the twelve clips of prompt 10 look robotic, so none is final. All twelve are made again on a rented GPU with the whole Wan 2.2 model: not 4 bit, 20 steps with guidance instead of four. The old ones stay; the owner chooses in the end. No clip is made on the laptop. The new ones wait in `<private>/rented/modal/runs/<run>/came/`, not in the avatar.

**Place:** Modal, one RTX-PRO-6000 (96 GB) at a time, 4 processor cores, at most 48 GiB memory, no region chosen. **Key:** in the key store of Windows (`keyring`), no longer in `~/.modal.toml`; every Modal command goes through the module: `python -m trainer gpu modal app list`, `python -m trainer gpu modal billing summary`. The live bridge asks for a proxy token, also in the key store.

**Three nets, each enough by itself:** (1) `trainer/gpu/cloud.py`: a step that its wall cannot pay does not begin; after every step, also after an error or Ctrl+C, everything of ours is stopped and Modal's own lists (`app list`, `container list`) must show that nothing runs. (2) In the container (`modal_app.Watch`): the seconds that the wall pays are counted in the Volume, over every restart, and the work ends a minute before. (3) Modal: every function has a time limit, at most one container, `scaledown_window` 2 s, no warm container, no retries. Never Model APIs, Shared Endpoints or `modal endpoint` (`test_modal.py` checks the code).

**The steps.** The walls and the dollars of each step are in the private plan (`<private>/rented/modal/plan.md`, made again by `python -m trainer gpu plan` from today's prices): prices stay out of git. What a step leaves goes to the next; the wall of the month always keeps the share of e. Seconds are estimates from the size of the work, not measured on this card yet.

| Step | What | Seconds on the card (estimate) | Command of the lead session |
|---|---|---|---|
| a | the clip `up_2` (17 pictures, 20 steps) and the live face for half a minute (not compiled), two answers; the film comes in c | about 760 | `python -m trainer gpu step a` |
| b | all twelve clips, 581 pictures made by the model; `to_class_1` is the new `to_board_1` backwards; three clips first need a picture of their middle, so the video model is loaded four times | about 4,600 | `python -m trainer gpu step b` (again with the same word: what is done stays done) |
| c | ten minutes of the live face in his own voice, ten answers (first word), the same face after ten minutes, the 20 second film; then the live bridge for the recording with two questions and one interruption | about 1,100 + 960 | `python -m trainer gpu step c --record <command of the recording>` |
| d | new tries of the clips that the judges sent back, at most two rounds | about 1,500 | `python -m trainer gpu step d --clips wait_1,ask_1 [--changes file.json]` |
| e | “Talk with Eitan”, at most 20 minutes, only after `python -m trainer gpu judge c good` | at most 1,440 | the page: `python -m trainer gpu talk`, then http://127.0.0.1:8797 |
| f | 100 steps of the look and the voice add-on | 0: **waits**, the look add-on has no trainer yet (prompt 15) and Eitan has no voice text | `python -m trainer gpu step f` says so |

After each step: `python -m trainer gpu fetch <run>` (a-clip, a-live, b-twelve, c-live, d1-again, d2-again) and `python -m trainer gpu proof`. After d: `python -m trainer gpu clean wan` (117.5 GB stored cost every day). At the end: `python -m trainer gpu clean all`.

**Practised without a GPU (27 December, 00:30 to 03:00, by the builder of M01; no GPU second).** Every way of steps a to e ran on Modal with processors only and the stand-ins: the models were put into the Volume by functions without a card (all of them, 117.5 GB of Wan 2.2 among them); the drawn face of the measure ran for half a minute; the live bridge answered through the tunnel on this PC (the list of avatars came back from the service in the container); the clip way ran with a tiny model of random numbers through the program of the whole model up to the finishing (cut-out, RIFE, SAM 2), which on 4 processor cores did not end within the wall of 25 minutes, twice, and was stopped by it; on the desktop card the same finishing took 1 to 2 minutes a clip (prompt 10). What the stand-ins made was deleted afterwards (`python -m trainer gpu clean practice`); Eitan's folder was only read, never written. Each run and its cost is in the private plan; together they stayed under 0.60 of the dollar for practice, and after each one Modal's own lists showed that nothing ran. Found and repaired on the way: a new proxy token opens nothing until it is allowed for the environment (now done when it is made); `modal app stop` asks a question and stops nothing without `--yes` (now with `--yes`, and a test); the sample lesson was missing in the container (now sent with the avatar); failed jobs are now tried again; the wall of a function counts per start.

**Waits for:** step f (the look add-on has no trainer yet, prompt 15; Eitan has no voice text). The recording of step c needs a recorder command from the lead or builder 20 (`--record <command>`); without it c measures without the recording. The 20 second film of c is the face only; turn and writing are joined later. AceCloud: code and tests only (`trainer/gpu/byhand.py`, `trainer/tests/test_byhand.py`), no machine: the account is under review. RunPod and AMD: unchanged from prompt 13.

## Waits for the desktop

Nothing.

## Open questions for me

None. Answered on 25 December 2026: the repository may stay public, and nothing private goes into it. The checks on GitHub always have to be green.

## Measured

| What | Number | Device, date |
|---|---|---|
| Setup of a Windows PC without Python: everything loaded, kit unpacked | 47 s | desktop, fresh clone, 25 December 2026 |
| Setup of a Linux computer without Python, without kit and website | 19 s | WSL on the desktop, 25 December 2026 |
| All tests: 106, each class a program of its own, side by side | 74 s on Windows, 77 s on Linux; the 113 of prompt 3 with only four processors 122 s and 101 s | desktop, 25 December 2026 |
| `verify-trainer.mjs`: 84 checks in the browser, five visitors at the same time | 64 s | desktop, 25 December 2026 |
| Practice run through the calls: upload, check, both approvals, 110 parts on 6 machines that do not exist | 60 s; as an example 16 GPU hours and ₹2,063, estimated ₹2,518 with a quarter as a reserve | desktop, 25 December 2026 |
| Limit of ₹300 in practice mode | stops at ₹276, with 11 of 110 parts | desktop, 25 December 2026 |
| One practice clip: 81 pictures of 480 x 960, drawn, written as H.264 and checked | 0.8 s, about 0.1 MB | desktop, 25 December 2026 |
| Export "everything" of an avatar with 500 MB, and the import into a second data folder | 4.4 s out, 10.9 s in; memory of the service 77 MB before, at most 81 MB during it | desktop, 25 December 2026 |
| `python -m trainer` until service and website answer | 1.2 to 2.1 s | desktop, 25 December 2026 |
| Checks on GitHub after a push: Windows, Linux and website side by side | 3 min 25 s; Windows is the slowest | GitHub, 25 December 2026 |
| `python -m trainer practice`: the same with the files of the kit, a bad photo and a stop at the limit in between | 65 s | desktop, 25 December 2026 |
| Face finder YuNet on the 27 pictures of the kit | one face on 24, none on the 3 without a face; 20 ms each | desktop, 25 December 2026 |
| Setup of the laptop, first time: Python, packages, kit | 91 s | laptop, 25 December 2026 |
| All checks of one photo with the seven small models | 0.29 s | laptop, 25 December 2026 |
| Checks of one drawn clip, 33 pictures of 960 x 1920 | 1.2 s | laptop, 25 December 2026 |
| All tests: 121; the one that counts the seconds of a run first and alone, then the others side by side | about 5 min; the run alone 71 s (the limit is 90 s; on the old code 60 s) | laptop on battery, 25 December 2026 |
| `python -m trainer practice` with every check that needs no GPU | 81 s; clips take 97 s of work on six machines, 1 s each | laptop on battery, 25 December 2026 |
| `verify-trainer.mjs`, five visitors at once | 85 of 85 checks, 139 s (the way 139 s, keys 134 s, phone 126 s, real 66 s, service 52 s). It waits up to 4 minutes for a whole training: a wait, not a measure | laptop on mains power, 25 December 2026 |

## Prompt 5: what was measured (laptop, 25 December 2026)

Photos, each against Eitan's `head_front` (SFace, cosine; 1 is the same picture):

| Pictures | Face score | Side of the head (mesh, degrees; minus is the left of the picture) |
|---|---|---|
| Eitan from the front and at 45° | 0.546 to 0.942: lowest `body_45_left` 0.546, `body_45_right` 0.566, `board_listening` 0.602 | `head_45` −28.3 / 25.1, `body_45` −43.6 / 39.3 |
| Eitan from the side (90°) | 0.526 to 0.574 | `head_90` −58.8 / 46.2, `body_90` −54.0 / 46.2 |
| Eitan from behind and at 135° | no score | `head_135` ±65.5 is seen as 90°, allowed: the two are close from the side |
| Noa from the front and at 45° | at most 0.456 (`head_front`), next 0.433 | |
| Noa from the side | at most 0.341 | |

So: **same face** at least **0.50** (the official SFace limit 0.363 would take Noa for Eitan), **same face from the side** at least **0.43**, a line of its own in `checks.json`. Noa's preview photos are 720 to 960 pixels: an upload of them is refused as too small.
Doubles: a 32 × 32 grey copy; the same photo smaller or saved again differs by at most 0.66, two different photos by at least 4.67: limit 2.

Clips drawn from Eitan's cut-outs (`trainer/tests/drawn_clips.py`), 33 pictures each, every value the worst of the clip:

| Clip | first and last | same face | hands | background | edge | jump | Refused for |
|---|---|---|---|---|---|---|---|
| good | 1.5 | 0.541 | 2 | 1.0 | 0 | 1.7 | passes |
| ends in another pose | **18.3** | 0.51 | 2 | 1.0 | 0 | 1.9 | first and last picture |
| Noa's head on him | 1.5 | **0.47** | 2 | 1.0 | 0 | 2.7 | same face |
| two more hands | 1.5 | 0.547 | **4** | 1.0 | 0 | 5.2 | hands |
| jumps 90 pixels | 1.5 | 0.542 | 2 | 1.0 | 0 | **24.0** | no jump |
| grey spot in the green | 1.5 | 0.543 | 2 | **0.958** | 0 | 1.9 | background |
| rises out of the frame | 1.5 | 0.565 | 2 | 1.0 | **6.5 %** | 1.1 | inside the frame |

Faces and hands are looked for in every eighth picture, background and edge in every fourth.
Start values set again (`checks.json`): clip **same face 0.45 → 0.50** (his cut-out 0.54 and more, Noa's head 0.46 to 0.47). Kept, now with a source: first and last picture 6, no jump 4.0 (now against the changes just before and after too: a slow change of pose looked like a jump), background 0.995, inside the frame 0.5 % of the edge that the poses do not touch already (a close-up touches the sides with its shoulders).
Still start values: stylus and tip on the line, for prompts 6 and 10.

## Good to know

- Everything on the pages is practice: still pictures, stand-in voices, example rupees. The first version of the service, `trainer/first`, is gone.
- **Decided in prompt 4:** `python -m trainer contract` makes the types of the pages with `openapi-typescript` 7.13.0 and its own TypeScript 5.9.3, both through `npx`, so nothing is added to the website.
  "Make again" marks first (`start: false` in the verdict), and the next start makes all marked parts in one run. A photo for one place (`place`) replaces what is there, also when there are 27 already.
  Of the text files of an avatar only `lesson.json` goes out, because the sample lesson is played from it. A new page gets the last 20 sentences of what happened.
- At its first start the service brings Eitan's `avatar.json` from the form of the kit into the form of the contract. The old file stays beside it as `kit.json`: only it knows the points of the stylus.
- **Decided in prompt 3:** clips are written by ffmpeg, a program of its own from the package `imageio-ffmpeg`: H.264 plays in every browser. "Again" makes only this part new. A part that shares clips with it (writing is also in the movements) waits for my word again.
  With another voice, the voice part and the sample lesson are made again. A result of practice mode never counts at a real place: there everything is made for real, beginning with the check.
- **For prompt 9:** `plan.SECONDS` and `MEMORY_GB` are the numbers of the plan, for an RTX 5090. The desktop needs its own. A new place is one class in `gpu/`, and one function in `steps/` for each kind of job.
- **For prompt 10:** `clip.finish` is in the contract but is not planned yet: in practice `clip.make` draws the finished clip. Eight tries of a clip in a row, then it is given up; the new pose picture and the new text after that are still to do.
- **For prompt 11:** the sample lesson stays as it is when only the voice part is made again. Think about it when the lesson speaks with the real voice.
- **For prompt 13:** after a start of the service every run goes on by itself. For rented machines: only on the device that began it, and first look which of its machines are still there. `limits.run_hours` is not used yet.
- **For prompt 6:** the lesson on the pages (`frontend/src/studio/trainer/Lesson.tsx`) is a simple player: still pictures, plain letters on the board, the sounds of the sample. The real board and player take its place.
- **For prompt 12:** the first yes has a place for the first live version. Until the face speaks, it says that this part is not built yet.
- **Decided in prompt 5:** a drawn practice clip fades one pose into the other, and halfway two faces lie over each other: the face check rightly called that another person (face score 0.26) and Eitan's training stopped at 98 %. So practice mode looks for faces and hands only in the first and the last picture of a drawn clip; a real clip keeps every 8th picture. Background, edges and jumps stay as they are.
- **Decided in prompt 5:** "New avatar" takes again only an empty draft that this window made itself (kept in the tab's session). Before, two windows that started at the same moment got the same draft, and the photos of both went into one avatar.
- **Decided in prompt 5:** MediaPipe's own package cannot load on the laptop (Windows blocks its library), so the networks of MediaPipe run with OpenCV: the face mesh from Google's `face_landmarker.task`, person, pose, palm and hand from opencv_zoo. Seven small models, 69 MB, all Apache 2.0 or MIT, loaded by the setup with a checksum (`trainer/small_models.py`) and checked again when they are opened.
  The program finds the place of a photo; a name of the file or my choice comes first. Left and right are the sides of the picture. A photo that is too small, or one that is there already, is not taken in. `pi-heif` reads HEIC; colours with a profile become sRGB. After a delete `deleted.txt` keeps one line with the date, without the name.
  Practice: a stand-in picture is checked as what it really shows, so every check runs for real. `python -m trainer practice` now takes about two minutes on the laptop.
- **For prompt 6:** cut-outs of Eitan: `ready`, `listen` and `point` have 1536 x 864 pixels, `write` and `look_back` 1536 x 1024. The tip of the stylus is at 766, 275 in `write` and
  631, 277 in `look_back`. In `point` he points with his finger, without a stylus: its tip is at 915, 481.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.
- `verify-studio.mjs` checks the preview: start the website with `VITE_TRAINER=0` for it. It also needs the answers of the backend to `/api/access` and `/api/local-pilot/portrait.png`, or its checks "no errors" fail.

## Prompt 6: what was decided (laptop, 26 December 2026)

- **The timeline** (`trainer/live/timeline.py`) is worked out by the service each time the page asks for `timeline.json` beside the lesson; it is never stored. `python -m trainer.live.timeline` prints it as a table. The way between two poses is the shortest one in movements.json. Turn, walk and stylus may run 1.3 times faster; a hand writes at most 1.6 times faster when the words are short.
- **No time to point:** when walking to the side and back would leave the voice silent for more than a second, the part glows instead (the cue `glow`), and an underline is drawn with the stylus where he stands.
- **Still pictures cannot point high:** the finger of `point` reaches the board only from line 4 down. Above it he stays in `ready` while the part glows. With real clips (prompt 10) this goes away.
- **Where he stands:** the stand-ins of practice mode are the whole cut-outs of the kit (1536 x 864 or x 1024), with the tips of avatar.json. He moves at most 60 pixels up or down from the height of the pose and at most 150 to the left; when he underlines with still pictures the writing pose of that height is shown.
- **The classroom** is drawn by the page (wall, board, glass); the picture `classroom.png` of the kit is not used yet. The ink glows a little more than in `look_like_this.jpg`, as the prompt asks for a soft glow.
- **The last line** of the sample is white with a yellow underline, as `sample_lesson.json` says; in `look_like_this.jpg` it is yellow. The lesson was not changed.
- **Sounds and clips:** only the sentences of the next five seconds load early, and a clip is fetched whole and played from memory. Thirty sounds that loaded at once held every connection of the browser, and then a paused clip could not jump. With three lesson pages open in one browser a clip still waited; one page works.

## Prompt 7: what was decided (laptop, 26 December 2026)

- **Every second planned:** `trainer/live/rules.py` fills every time between the movements of the timeline with movements that start and end in the present pose: a rule with a meaning first (talk_equal with its sentence, ask_* with a question, back_* after a line when a question follows, write*_* one version after the other while writing), else a neutral one from the chooser. A clip of 81 pictures lasts 5.06 s; a longer time gets several, a shorter one the beginning of one. Every cue has its reason.
- **Repeating:** never the same twice in a row, and not within the last three, where the pose has enough others; where it has only one (`wait_6` when turned, `wait_5` aside), that one may come again. "A meaning not within 20 s" is kept for talk, ask and feel; pointing, underlining and writing are what the lesson asks for and are not replaced.
- **The session** (`trainer/live/session.py`): on every "ready" of the browser (twice a second) the server sends the next 8 seconds when fewer than 3 are left. The plan got a new field `until`: up to there everything is planned, and the browser waits there if no newer plan has come (contract changed, types made again). The same lesson gives the same plan, so after a lost connection it goes on with the same cues; the browser says hello with the last stroke.
- **The service needs `wsproto`** (MIT, plain Python) for WebSocket: uvicorn has none of its own, and the packages with compiled parts are a risk on the laptop (Smart App Control).
- Answers of students (`rules.react`) are ready: nothing that nods or praises before the answer is checked. The questions themselves come with prompt 8; until then the session says so.

## Prompts 5 and 7: what waited for the desktop (26 December 2026)

- **The voice check:** faster-whisper base.en understands all words of the four voices of the kit and of the 22 sounds of the lesson (0.8 s for each voice). A wrong text gives 0 %, a word too much is named.
  Found with the real hearing: it writes "3x plus 5 equals 20" where the voice says "three x plus five equals twenty", so right sounds failed with 90 %. Now figures and signs are compared as words, and a name may be written in another way ("Aton" for Eitan) when something is heard in its place.
  It runs in a Python of its own, `envs/speech`. faster-whisper 1.2.1 cannot open a file with `av` 19: `av` 16.1.0.
- **The small model:** Qwen3.5-0.8B, 1,053 examples written by hand as patterns (`trainer/live/examples.py`; 200 read, odd ones repaired), 14 minutes beside another program on the card, 2.2 GB. 79 of 80 examples that were kept back are right, but they have the same patterns.
  Blind comparison with 110 new sentences by another model (Gemma 3 4B): 33 times the same choice as random, 77 pairs. Claude, who also wrote the examples, chose the model in 47 of 54 pairs while speaking and 7 of 16 while waiting. Gemma 4 12B, independent, each pair in both orders: 23 of 47 and 5 of 14, no better than luck.
  **Not shown to be better, so it is not used:** the chooser stays random. `TRAINER_CHOOSER=model` turns it on for the next comparison, with real clips (prompt 10) and best with the owner as the judge.

## Prompt 8: questions (desktop, 26 December 2026)

| Measured 20 times in the browser on the desktop | Middle | Longest |
|---|---|---|
| Silence after the question is sent (17 times he was speaking at that moment; allowed 0.25 s) | under 0.01 s | under 0.01 s |
| Until a second picture shows that the pen stands still, in a test browser without a graphics card | 0.09 s | 0.38 s |
| First word, the ready sentence ("Let me see."; allowed 1.5 s) | 0.01 s | 0.02 s |
| First word of the answer itself | 1.96 s | 2.87 s |

All on this PC, without a network in between. The very first question after a start took 10 s, because voice and model were still loading; both load when a lesson opens.
A spoken question (a sound file stood for the microphone): first word 0.02 s after the release, answer 2.6 s. Through the address: middle 1.96 s, longest 2.85 s.

- **The answers were read, not only counted.** The first version passed the check with two bad ones ("like one plus one plus one" for 3x). Now the model also gets what the lesson will still say and the prepared answers of the author. One of the 20 questions is prepared there.
- Weak: "another way" uses a new example from daily life, but Qwen3.5-4B does not always lead it back to the question (why we divide by three). A better knowledge base or model goes behind the same door.
- "Why is it called x?" gets "not sure": it is honest, but a person would answer it.
- The time of each word is estimated from its length: Kokoro does not tell it. Prompt 11 needs the real ones, prompt 12 too.
- The side note stands in blue on the first free line, or on a clean page. When the lesson goes on, it is gone and the board is as before.
- While a student speaks at the board he looks back over the shoulder; with still pictures he only stands still. His face does not move during an answer: prompt 12.
- Questions that he could not answer: `for-the-teacher.jsonl` in the folder of the avatar, `GET /avatars/{id}/questions`. Nothing in the studio pages shows the list yet.
- Voice and ear are in an environment of their own (`python -m trainer voice`, 1.3 GB). Kokoro needs `phonemizer` and `espeak-ng` (GPL): they run only in that separate program. Prompt 11 replaces them.
- Not tried: a real microphone with a real person, and the voice setup on a fresh PC.

## Prompt 9: pictures and poses (desktop, 26 December 2026)

| Measured on the RTX 3050 with 8 GB | Time | Memory of the card |
|---|---|---|
| One picture of 1024 x 1024 from one photo | 24 to 28 s; the first after a start 51 to 64 s | 5.5 GB |
| One picture from two or three photos | 43 to 72 s | up to 6.9 GB |
| One missing side: four tries with all checks | 105 to 195 s | 5.5 GB |
| One pose: four tries with all checks | 110 to 212 s | 5.6 GB |
| All eight poses, through the service | 26 min, with one pose at 472 s because another program used the card | 5.6 GB |

- **The model:** FLUX.2 [klein] 4B, 16.0 GB, Apache 2.0 (read again on its page), both large parts in 4 bit. The part that reads the text goes to the main memory while the picture is made. `python -m trainer.store list|get|check`; the version and every checksum are fixed.
- **It changes a picture well and starts a new one badly.** With the text of a whole pose it makes another, smaller person in the middle. "Change only the wall ..." on a photo keeps the face, the size and the place. So each pose begins with a photo that shows nearly this pose, already put into the frame. The other heights of writing begin with the finished writing pose: the arm is cut out and turned until the tip has the right height, and the model makes one real arm of it.
- **The cut-outs of the kit are not used at a real place.** The photos alone gave the same quality, so there is only one way, for Eitan as for everybody.
- **One frame, one light:** where he faces the class, the size of the head differs by 0.24 % at most and its place by 0.5 px; from behind by 0.04 px. The tip of the stylus is at most 1 px away from the height that it should have. Each photo has a light of its own, so the skin and the clothes each get the colour of the first pose; without that the skin differed by 36 of 255. From behind only a hand, an ear and the neck are bare: with the light of the blue shirt the hand turned green, which I saw and no check did. Now it gets the colour of the skin, and the check "light" looks at the hand too.
- **The sides from the front photo alone:** five of five pass. From the side the mesh finds −64° and +56° (his real photos −59° and +46°), half to the side −34° and +36° (−28° and +25°), turned away −84° (−66°). Face score 0.55 and 0.52 from the side, 0.72 half to the side. Beside the real photos it is the same man.
- **The program passed a pose that my eyes did not.** The close-up had only a thin beard, with a face score of 0.83; a try with his full beard had 0.81. So there is a check of its own now, "beard": how dark the lower face is against the cheeks, compared with the photo (right 0 to 0.13, thin 0.15, gone 0.30).
- **A sleeve that hangs down** lay on the back like a flap, and the model kept the flap. It gets narrow at the armpit now, as cloth does, before the model sees it.
- **The green wall shines on a person.** The colours are taken back from the photo, place by place where both show the same folds. The edge is as soft as in the picture and has the colour from just inside; before there were dots, black stairs in the hair and a dark line around him. White dots that the model scatters in dark hair go.
- **Changed in `trainer/data`:** `checks.json` has 16 new lines for "pose". `picture_texts.json`: four texts turned the head only half way. Old values: `head_90_left` "Head and shoulders exactly from the side: the nose points to the left side of the picture. One ear is visible."; `head_135_left` "Head and shoulders from behind at an angle: the nose points away from the camera to the left. Only the cheek and one ear are visible."; the same with "right" for the other two.
- **My own look:** "Look at every picture in large" on the pages, before the first yes for the sides and after the poses for them: eyes and hands enlarged, the front photo beside it, one click for good or a reason. "Again" makes only this one new.
- **This PC:** nothing stays on the card after a stop. With 4.5 GB taken by another program the page said so and nothing started; it needs 6 GB. Another program on the card at the same time makes a job three times slower (one pose 472 s, one side 410 s). So a job has the card alone: the answer model of a lesson leaves it, and answers from the processor until the job is done. The night hours are tried only in the tests.
- **Two photos at the same moment:** OpenCV cannot read two networks side by side. In one of many test runs a photo check failed that way; now they are read one after the other.
- **The power went away in the middle of the run**, after two poses. After the start the run went on with the missing six; nothing was lost and nothing made twice.
- **How the final eight were made:** the run through the service made all eight. After it the finishing became better, so `ready`, `aside`, `face`, `write1` and `write2` are finished again from the same pictures of the model, and `turned`, `write3` and `write4` are made again by the same step, called directly, because the sleeve is new. All eight pass, and I looked at each one enlarged.
- **Weak:** the program does not always find the hand from behind and says so; then I look myself. Clothes in the green of the wall cannot be cut out.
- **Not tried:** a real person, a woman, other clothes; the installation of `envs/pictures` through `store get` on a fresh PC (here it was made by hand with the same list); all eight poses through the service in one go with the final program.

## Prompt 10: movements (desktop, 26 December 2026)

| Clip | Pictures | Try | Model, s | Masks, s | Finishing, s | Memory, GB | Result | What is to be seen |
|---|---|---|---|---|---|---|---|---|
| `wait_1` | 81 | 1 | 464 | 32 | 177 | 5.15 | passed |  |
| `to_board_1` | 33 | 1 | 205 | 39 | 100 | 5.57 | refused by the owner | round lump on the shoulder (pose turned); passed on every eighth picture (0.503); over all pictures the lowest is 0.386: not proven by the check |
| `to_class_1` | 33 | 1 | 438 | 68 | 59 | 5.57 | refused by the owner | “same face” 0.464 of 0.5: refused by the check; round lump on the shoulder (pose turned) |
| `up_2` | 17 | 1 | 165 | 23 | 130 | 5.17 | refused by the owner | round lump on the shoulder (pose turned); first refused (background 0.993): fault of the program, cured, same raw clip |
| `back_2` | 81 | 1 | 544 | 76 | stopped after 600 | 5.78 | refused by eye | the face was invented |
| `down_2` | 17 | 1 | 113 | 27 | 160 | 5.8 | refused by the owner | round lump on the shoulder (pose turned) |
| `step_aside` | 33 | 1 | 184 | 43 | 68 | 5.35 | passed | stylus frays for 0.25 s, one button too many |
| `talk_open` | 81 | 1 | 522 | 54 | 141 | 5.66 | passed | the whole clip was refused: a hand left the picture. Shortened, the middle left out; the fingers are smeared while he rests |
| `write2_1` | 81 | 1 | 607 | 74 | 175 | 5.78 | passed | dark scribbles painted by the video model beside the tip: taken away, one that touches the tip stays in a few pictures |
| `ask_1` | 81 | 1 | 500 | 45 | 153 | 5.76 | passed | by eye the face, fingers and stylus are very good, but the flat palm held towards the camera means 'stop' and not 'a question'; seed 2 in the night queue |
| `back_2` | 81 | 2 | 295 | 55 | 142 | 5.8 | refused by the owner | “same face” 0.394 of 0.5: refused by the check; only the head turns on a back view, no human can do that |
| `listen_3` | 81 | 1 | 453 | 64 | 173 | 4.96 | passed |  |
| `point_2` | 49 | 1 | 314 | 44 | not finished | 6.26 | refused by eye | black and orange pencil instead of the white stylus, arm not stretched, points at himself |
| `up_2` | 17 | 2 | 144 | 66 | 37 | 5.17 | refused, with `down_2` | after the new pose; the shoulder first sinks and then rises again by up to 14 of 640 pixels, because the new pose `turned` has it too high: the pose is made again |
| `down_2` | 17 | 2 | 101 | 28 | 26 | 5.17 | refused by the owner | after the new pose; the same |
| `back_2` | 81 | 3 | 237 | 50 | 173 | 5.94 | passed (0.524) | over a middle picture made from his own photo: the whole upper body turns; a thin white line at the jaw, the shirt grows a little lighter in the turn |
| `point_2` | 49 | 2 | | | | | refused by eye | over such a middle picture too; the pointing is good, but on its way up and down the hand is a smear without fingers |
| `to_board_1` | 33 | 2 | 193 | 43 | 52 | 5.98 | refused by “same face” 0.468 of 0.5, only in the turn | the whole body turns well; the pose is made again, so this clip too |
| `to_class_1` | 33 | 2 | 183 | 24 | 50 | 5.98 | passed (0.509), not trusted | the check looks at every eighth picture and stepped over 0.31 in the turn; the stylus frays for half a second |
| `up_2` | 17 | 3 | 113 | 16 | 55 | 5.17 | accepted by the owner | new pose, the shoulder sinks and stays |
| `down_2` | 17 | 3 | 288 | 31 | 35 | 5.17 | accepted by the owner | the same; Unreal used the card beside it, so the time is too long |
| `to_board_1` | 33 | 3 | 194 | 27 | 61 | 5.98 | refused | “inside the frame”; the stylus is torn |
| `to_class_1` | 33 | 3 | 198 | 27 | - | - | refused by eye | the stylus is torn |
| `point_2` | 81 | 3 | 270 | 40 | - | 6.26 | refused by eye | hand cut at the right edge, elbow at the left |
| `point_2` | 65 | 4 | 224 | 39 | - | 6.26 | refused by eye | over a picture with a bent arm in one run: the light jumps |
| `to_board_1` | 33 | 4 | 245 | 29 | 164 | 5.37 | passed, waits for the owner | two halves over the half turned picture; the stylus was missing in pictures 2 to 12: the module draws it again by its own rule (in the version shown first its places were set by hand); the light of the shirt flashed in the turn, seen by the owner: 62.6 to 78.6 of 100 before, 63.8 to 66.9 now |
| `to_class_1` | 33 | 4 | - | - | 164 | - | passed, waits for the owner | the same raw clip backwards |
| `step_aside` | 33 | 2 | 162 | 26 | 88 | 5.44 | passed, not used | even light, finished again with the new pose `aside`; he laughs with open teeth for half a second, the sentence said closed |
| `point_2` | 65 | 5 | 287 | 36 | - | 6.25 | second part again | over the pose `ready`: the first natural pointing; the elbow is cut at the left edge |
| `point_2` | 65 | 6 | 171 | 58 | 108 | 6.03 | passed, waits for the owner | the second part again, he 24 pixels further to the right: elbow and stylus whole, but the fingertip was cut in two pictures; the hand of the next picture was laid on **by hand, only in this clip**. First “light of the face” was 4.84 of 4; one cheek of the pose `aside` was too light and was taken down from 79 to 75 of 100, and pictures in which he turns his head a little are not compared any more: 3.74 |
| `point_2` | 65 | 7 | 122 | 41 | - | 6.03 | refused by eye | the second part once more, he a little smaller: while he looks at his finger the hair gets scales and the face changes |
| `ask_1` | 81 | 2 | 514 | 61 | - | 5.66 | refused by eye | the flat hand says “stop” again: not the chance of the try, but the sentence |
| `ask_1` | 81 | 3 | 534 | 46 | - | 5.76 | refused by eye | new sentence: palm up and low, a real question; the fingers end at the edge of the narrower picture window |
| `ask_1` | 81 | 4 | 587 | 46 | 226 | 6.21 | passed, waits for the owner | the whole width: an open hand with the palm up, a real question. The longest finger ran a little over the right edge in 45 pictures and got a round end, now a rule of the module. “Same face” 0.479 of 0.5 against the photo of the head alone, 0.537 against the middle of two photos, see “Two photos from the front” below |
| `step_aside` | 33 | 3 | 200 | 36 | 78 | 5.48 | refused | mouth closed as asked; “light of the face” 4.31 of 4; the stylus is a grey wedge for half a second |
| `step_aside` | 33 | 4 | 241 | 46 | 61 | 5.48 | passed, waits for the owner | a new sentence: he lowers his hands and shifts his weight, no step. Mouth closed, calm; in pictures 5 to 9 (0.2 s) the stylus is still a half transparent wedge |

- **The way:** Wan2.2 I2V A14B gets the first and the last pose, one sentence and four steps. In 4 bit (GGUF), with the four-step add-on of LightX2V, 25.9 GB in all; every page says Apache 2.0, read on that day. An own program drives it with `diffusers`: the 40 layers of each half come one by one from the disk to the card, so the card holds one layer and the clip, and the main memory stays free. LightX2V's own program, the first choice of the prompt, needs two other files of 15 GB each for a card with 8 GB; its settings are used, not its program. ComfyUI was not needed and nothing of it is copied.
- **Memory:** the first try of a clip with 81 pictures failed: the library keeps several copies of the whole clip in 32 bit. The same calculation now goes piece by piece, compared with the original and equal. And only the part of the picture in which he moves is made, 74 to 92 % of it; the green wall around it is filled up.
- **Finishing:** colours so that both ends are the pose pictures, cut-out from the green wall together with BiRefNet, 16 to 25 pictures a second with RIFE 4.25, the tip of the stylus with SAM 2.1 small, place, size and angle of the head, one MP4 with the picture above and the mask below, a preview. What the video model gave stays beside it without any loss (`raw.mkv`, about 18 MB for 5 seconds): a clip can be finished again without making it again.
- **Why five clips were made again:** `to_board_1` and `to_class_1`: in three tries each the stylus tears or vanishes in the turn; now a picture of him half turned, made from his own photo, stands in the middle, and the way back is the same clip backwards. `step_aside`: the owner saw the light on the face change (57, 60, 54 of 100; other clips change by 1.5 to 2.7); the pose `aside` was lit from the other side. `point_2`: four tries, the hand swings out of the picture or smears; more pictures and a bent arm on the way did not help, the way through the pose `ready` did. `ask_1`: the old sentence, “opens the left hand towards the camera”, made a flat hand that says “stop” in both tries; the new one asks for an open hand with the palm up, low and beside the body.
- **New rules of the evening of 26 December, all in the module, so every later avatar gets them:**
  - *A lost stylus* (`trainer/steps/held.py`): when the hand rises in a turn, the video model loses the stylus for some pictures. It is drawn again from his own stylus, with its light and shade, along what is left of it, and the opening hand uncovers it bit by bit. Compared with places set by eye in the same clip: at most 4.8 of 640 pixels and 1.7 degrees apart. The rule was improved on this very clip, so that is no independent proof. If it finds no whole stylus, no hand, a hand at the edge, or if the stylus is lost for more than 14 pictures, the check “stylus” says no and a new try is made.
  - *Even light in a turn* (`trainer/steps/light.py`): clothes, skin and hair go evenly from the light of one pose to that of the other. Shirt in `to_board_1`: 62.6 to 78.6 before, 63.8 to 66.9 now, largest step from picture to picture 3.2 before, 0.6 now.
  - *Two checks of the light:* “light of the clothes” is new (limit 5.5; good clips 0.7 to 4.3, those in which the owner saw the light change 6.8 and more). “Light of the face” compares only pictures in which he looks as straight as in the first one (0.025 instead of 0.035); the limit of 4 stays, and the clip that the owner refused is still refused with 5.42.
  - *Hand, elbow and finger at the edge* (`trainer/steps/clips.py`): where a sleeve stands near the left edge, he is a little smaller for the video model and gets his size back afterwards; a sleeve that touches the edge for a moment gets room and a round outline. A question gets the whole width of the picture, like pointing. A hand that ends at the window of the video model is refused by “inside the frame”; before, only part of such cuts was seen. Only a fingertip, at most 3 percent of the side, that runs over the edge of the whole picture gets a round end; anything higher there stays a fault.
  - *A face half turned* is compared with his own photos from there. From 30 degrees on, the photo from the front is the wrong yardstick: his good turns have 0.44 to 0.47 with it, another person (Noa) 0.43. With the middle of his two half turned photos he has 0.656 and more, Noa 0.535 at most (her mirrored photos too), refused turns 0.50 to 0.60; the limit is 0.60, a line of its own in `checks.json`. With the better of the two photos Noa came to 0.592, too close. In the afternoon a rule with one such photo and the limit 0.5 had failed for the same reason. Faces are looked at in every fourth picture now, not in every eighth. **Only these two people were measured.** Eitan's second `back_2`, refused because only the head turned, passes this check: its fault was the body, not the face.
  - *Two photos from the front:* his face was compared with the photo of his head alone. While he raises the eyebrows in the new `ask_1`, 7 of 127 pictures fall under 0.5 there, the lowest to 0.455, and other people reach 0.456: that yardstick was too weak. Against the middle of the photos of head and body all 127 pictures have 0.509 and more, and other people (one woman and the pictures of the website, mirrored too) 0.42 at most. The limit of 0.5 stays. Said openly: this was changed after that clip had failed. Of three turns that had been refused because of the face, two are still refused (0.496 and 0.596 of 0.60, half turned); the third, the first `to_class_1`, would pass now with 0.502. The owner had refused it for its shoulder too.
  - *Pointing in a lesson* (`trainer/live/timeline.py`): in the new clips his hands come together first, so they take 65 pictures (4.06 s) and not 49, and the arm rises 1.2 s after the beginning. The clip therefore begins 1.5 s before the word that it belongs to. Two pointings in a row, and a short sentence after one, leave no silence any more: of 3000 random lessons 18 had a silence of more than a second without a reason before, now 8 have one (a new page right after a line on the board, among others).
  - *The voice in the lesson* (`frontend/src/teacher/Teacher.tsx`): a sentence whose sound is a little shorter than its time in the plan was said again and again, and the lesson stood still at sentence `s04`. The stand-in sounds fit exactly, so it was never seen; it was found with his own voice in the browser. Now a sound that has ended is not played again.
- **Still open in the module:** no check sees a frayed stylus outside a turn; `go_to_board` turns the same way and does not use the half turned picture yet; the limit for half turned faces needs more people; one cheek of the pose `aside` was still 4 of 100 lighter than in `ready` and was corrected with a script for this one picture, the module does not do that by itself yet; reddish or brown clothes cannot be told from skin by their colour; the lost stylus was tried with one real clip only, and its hand is found by its warm colour against the shirt: with beige or red clothes the rule may refuse a turn although the stylus is whole; `step_aside` also runs while he speaks, so his mouth should be closed in it.
- **Fast hands:** where something moves too far between two pictures of the video model, the finished clip shows the real pictures and no mixture of two hands.
- **The board (wish of the owner for the time of the knowledge base):** most things appear on the smart board by themselves, pictures and diagrams too; he writes with the stylus only where writing is needed. Today the board shows only what is written with the stylus.
- **The shoulder goes one way (after the second refusal of 26 December):** the owner saw that at the end of `down_2` the shoulder comes up again. Measured: 11.8 of 640 pixels, and in `up_2` 6.7 the other way round. The poses with a low arm (`turned`, `write4`, `write3`) had the line of the shoulder too high. Now every person's line sinks with the arm: from the end of the collar by 2.35 percent of the side of the picture, and by 0.62 degrees for each degree of the upper arm, 22 at most. These numbers come from one clip of Eitan and have not been tried on another person. A new check, “shoulder”, refuses `up_*` and `down_*` that go back by more than 3 pixels; it refuses all four old tries.
- **My eyes found, no check did:** **(0)** The owner looked at the clips on 26 December 2026 and refused two things that I had passed: the shoulder in `turned`, `write4` and `write3` was still the round one of the raised arm, and in the second `back_2` only the head turned to the class while the back stayed to us, which no human can do. The cure is in the module: the old shoulder is wiped out and painted new after his photo with a low arm, and looking back begins with a picture in which the upper body turns too, from his photo `board_looking_back`. A known risk: in `turned` and in `write4` two of the four new pictures took the man or his head out of the second photo; they were not chosen, but if it happens in all four the pose fails. **(1)** The first “looking back” (`back_2`) showed another man in the middle: both ends show him from behind, so the video model invented a face. It was refused, although no check had said so. The way now: a picture for the middle from his own photo, one clip to it, and the same clip backwards. The second one, with only a new head on the old back, is the one that the owner refused; now the whole upper body comes from the photo. **(2)** “Same face” measures the angle more than the person when the head is turned. A rule with his own photo from half the side was tried and refused: another teacher (Noa) reached 0.555 and 0.592 with it, he himself 0.490 and 0.484. In the evening of the same day it was solved another way: see “A face half turned” above. **(3)** A fine net in hair and beard in the pictures of a turn. It is in the raw pictures; decoding in 32 bit changed nothing. The finishing now takes it down to the level of the hair in his poses (lines of 3 to 5.5 pixels: 110 to 60 and 118 to 61), a faint rest stays. **(4)** In `step_aside` the stylus frays for a quarter of a second while the hand drops, in `to_class_1` it is gone for some pictures of the turn, in `to_board_1` one eye has coloured dots in one raw picture, and in `write2_1` a small dark scribble of the video model touches the tip in a few pictures (loose ones beside it are taken away). `up_2` had a pale shred on the wall that no check saw; it is cured.
- **The player** takes a real clip where there is one and a still picture for the rest. His hand makes the strokes: a small program on the graphics card of the device moves only hand and stylus, and his body follows the line calmly. The tip lies on the stroke in every moment, also in a clip.
- **Joins:** in the sample lesson with all twelve clips, and still pictures for the movements that are not made yet: 69 joins, none left out, the largest 0.81 of the usual change from picture to picture (1.0 allowed). A leap of 12 pixels put in on purpose was found at every join of the first measurement (44).
- **Order of the night:** the twelve of `first_test`, then what the sample lesson needs, then the rest and the 16 expressions.
- **Changed in `trainer/data`:** `checks.json` has one new line, "join". In it a clip in which he hardly moves counts as 0.7 of 255. It was 0.5 first and was changed after a join had failed with 1.05 times: measured, the video file alone changes a still pose by up to 0.67. The limit of 1.0 was not changed. With the old 0.5 three joins from a clip to a still pose would be over the limit (1.13, 1.12, 1.01), from clip to clip none (0.95 at most). `movements.json`: new texts for `back_1` to `back_4` and `point_1` to `point_4`, each with the new mark `there_and_back` (made as far as the middle, then the same backwards). Old, `back_*`: “The tip of the stylus stays where it is. {Who} turns only the head over the shoulder, looks into the camera for two seconds and turns the head back.” Old, `point_*`: “{Who} stretches the arm to the right and points with the stylus at the height of the head / the chin / the chest / the belly, holds it for a second and lowers the arm.” By the rule a new text comes only after eight tries; here it came earlier, because the owner refused what the old text asks for (only the head turns), and because a hand that is not in the first picture was invented together with a black pencil. In the evening: `checks.json` has the new lines “same face half turned” (0.60) and “light of the clothes”. `movements.json`: `point_1` to `point_4` have 65 pictures, before 49. New texts for `ask_1` and `ask_4`; by the rule a new text comes after eight tries, here it came after two of `ask_1`, because both made the same wrong hand and the sentence asked for it; `ask_4` has the same sentence and was not tried. Old, `ask_1`: “{Who} opens the left hand towards the camera, raises the eyebrows and waits with interest.” Old, `ask_4`: “{Who} stands beside the board, opens the left hand towards the camera and waits for an answer.” The room to the right of him for a question is the whole width, before 0.22 of the side. New text for `step_aside`, after three tries: in all three the stylus broke while he walked. Old: “{Who} takes one step to the left edge of the picture and turns half to the right.” `checks.json`, “same face” of a clip: only the words changed, the limit is 0.5 as before.
- **How the twelve were made:** by the code of the service on a copy of the avatar, one after the other. The owner asked for prompts 9 to 12 on one day, so the raw clip was made on the card while the clip before it was finished on the processor; in the product one job does both.
- **Not tried:** a woman, other clothes, the 68 other movements; at the time of the push no clip had been made with the new pictures of the middle; the wiping of the shoulder was made a little narrower after the approved poses, its start pictures look the same; the finger that is followed in `point_*` in a real clip (only in drawn pictures); `back_*` and `point_*` at the other three heights; “same face” against more than one other person; how fast the page draws with real clips on the owner's screen; the long way of the night, all clips one after the other in the service itself.

## Prompt 11: the voice (desktop, 26 December 2026)

| What | Result |
|---|---|
| The four voices | calm 116 Hz, british 132 Hz, lively 188 Hz, soft 98 Hz; every word understood; 2.1 to 2.6 s of work for 3.6 to 4.5 s of sound |
| 20 test sentences in “calm” | 100 % of the words understood, each at its first try (95 % wanted); 52.5 s of sound in 33.5 s |
| The whole sample lesson in “calm” | 42 sentences with the ready ones and the prepared answers: 119.9 s of sound in 76.1 s; no word missing, no second try |
| Every part at the right moment | 23 parts of 6 lines on the board: each begins with its stroke and is understood when it is played alone |
| Loading | 6.5 s from the memory of Windows, up to 118 s from the disk of a busy PC |
| Memory of the card | 5.73 GB at most in jobs, 6.06 GB in the training of the add-on |
| The ready sentence (“Let me see.”) after a question, 20 times | 0.002 s in the middle, 0.009 s at most (1.5 s allowed) |
| Text of the answer | 1.67 s in the middle, 3.51 s at most |
| **First word of the answer itself, in his own voice** | **6.2 s in the middle, 13.5 s at most: too slow on this card.** With the stand-in voice in prompt 8 it was 1.96 and 2.87 s |
| Answer sentences that took more than 8 s | 4 of 48; the stand-in spoke them, so the voice changes inside these answers |
| Memory of the card in a live lesson, both models | 7.92 of 8.0 GB at most |

- **The model:** VoxCPM2, 5.0 GB, Apache 2.0 (page, package and code read on that day), `python -m trainer.store get voice`. The page asks for "about 8 GB"; it needs 5.3 GB here, 5.5 GB when it follows a voice, and 3.6 GB in its smaller form for the live lesson (the language part in 8 bit).
- **Faster than the sound:** the loop of the model is recorded once as one piece of work for the card. For the same seed it gives exactly the numbers of the maker's loop (difference 0.0), and one second of sound takes 0.6 s; before that 2.5 to 3 s.
- **The four voices** say the same sentences, are equally loud (−18 dB) and have silent pauses. The owner asked Claude to take the one that suits Eitan best (26 December 2026): "calm", a warm man's voice of middle height (116 Hz), 3.3 words a second. One click takes another one.
- **Every sentence is heard before it counts:** faster-whisper writes down what it hears, and a sentence with a missing word is made again, three times at most. What was made once is kept; text, voice and tone are the key.
- **Names, numbers and units** are spelled out for the voice by `trainer/data/spoken.json`: of twelve spellings of his name, “Eight-ahn” is nearest to ay-TAHN, measured against sounds made from phonemes. Only an ear can say whether it is good enough.
- **In the lesson:** all its sentences, the prepared answers and the sentences that always come are made and checked before it starts. Only the sentences of a new answer are made live. Too slow, no room on the card or a word missing: Kokoro speaks this one sentence, a stand-in with another voice.
- **First word:** a ready sentence from the store covers the first moment, then the class waits about 6 s for the answer. The full card is probably a reason, that is not proven. It is measured again on the rented GPU (prompt 14). `LIVE_GB` is 3.2 now, was 3.6: beside the answer model only 3.4 GB are free, and the voice was measured with less.
- **The add-on for the voice** (voice.read, voice.train): the 135 sentences, the list of sounds, the configuration and the choice of the best state are ready. Tried with four steps: 29 s, at most 6.06 GB, and the loss of the sentences kept back went from 0.9008 to 0.8953. So the full add-on fits on this PC, about 18 minutes; it is only worth it if the test stays at 100 % and an ear hears no difference.
- **Not tried:** the full add-on; other languages than English; an ear of a person for all sounds. Changed in `trainer/data`: `voice.json` has a fixed “seed” for each voice, no old value was changed; `spoken.json` is new.

## Prompt 12: face and lips (desktop, 26 December 2026)

| What | Result |
|---|---|
| Lips against the voice, stand-in, on recordings of the page (minus: the lips come first; 100 ms allowed) | setting “Face on the body”: -17 ms; setting “Close-up”: -25 ms in the close-up, -52 ms on the body |
| Pictures of the face, ten answers and two lessons | 7,939 came, 8 too late and dropped, none shown more than 14 ms after its sound; 0 % of the lesson without the live face |
| Mood of the face against the rules | 0 of 8,255 pictures of the page differ |
| Five questions in the lesson, both settings | five of five answers with the live face, he goes on at most 0.03 s beside his place |
| No picture for a second | the calm picture comes; back in full 0.15 s after the pictures come again |
| Film of the real face on the RTX 3050 | 18.5 s of film, 463 pictures of 512 x 512, in 461 s and 42 s of loading: 25 times slower than live; 6.75 GB, 13.2 GB of main memory while loading |
| Lips of the real face at the 15 sounds m, b, p | closed (0.006 open, 0.056 on average while he speaks), 10 to 30 ms before the voice |
| Light of the film from picture to picture | the wall changes by 0.4 of 255 in the middle, 2.9 at most; before the repair 5.9 |

- **One interface** (`trainer/live/face.py`): starting pictures in, one sentence of sound in, pictures with their time out, another expression at any moment, stop, state. Behind it stands SoulX-FlashHead with Model_Pro on a large card (`TRAINER_FACE` names the address of its face server, `trainer/gpu/face_server`, copied from `benchmark/flashhead` and changed), or a stand-in everywhere else.
- **The stand-in, "Practice face",** moves only the mouth of the still picture with the loudness. The page says so beside his name.
- **The sound leads.** The browser shows the picture that belongs to the second of the sound; one that comes too late is dropped, and after a second without one the clip of his mood takes over.
- **In the board view** the live face lies on the moving body: place, size and angle from both heads, the light and the colour of the skin from the body, a soft edge inside the hair and the ears. The setting "While he speaks" chooses between "Face on the body" and "Close-up; the board view only to write and point".
- **The real one on this card:** 18.5 s of film in 461 s, so 25 times slower than live. For a film yes, live it needs a larger card (prompt 14). `python -m trainer.steps.face film` makes it.
- **Found on the way:** FlashHead matches its colours in 16 bit; an even wall turned greener by up to 6 steps of 255 and the light on his skin flickered. In 32 bit nothing moves. The glow of every finished stroke was painted again for each picture: a full page came down to 1 or 2 pictures a second, now 60.
- **The licence:** the page of the weights says "other"; below it says that the Pro variant with VAE_WAN is Apache 2.0 as a whole. Model_Lite is never loaded. A lawyer checks this before the first sale.
- **Expressions:** the 16 clips are planned with the code of prompt 10 and stand in the queue of the desktop; none is made yet. Until then a calm picture stands in. The finished ones are looked at by a person.
- **Not tried:** the face server with the real face in a live lesson (it needs a large card, prompt 14); the 16 expressions as real clips; other languages than English; a real phone (only its width was tried); the contrast of the words under him was not measured

**The look, changed on the owner's word (26 December 2026).** Like a class on YouTube: he stands as half body in front, and the black smart board fills the whole picture behind him, with a soft light behind his place so that dark hair can be seen. The grey wall and his reflection are gone. The large face comes only when it is chosen; the plan no longer switches to it by itself. Writing, stylus and poses are where they were. `WALL` in `trainer/live/face.py` was (217, 216, 211) and is (55, 64, 75).

**What the owner wants in the end (26 December 2026), and what is still missing for it.**

1. One uploaded photo, and three hours later a teacher with all gestures. The way from one photo is built, but no avatar has gone all of it for real. This PC needs about 16.5 hours for the 96 clips if every first try is good, so three hours need several rented cards: prompts 13 to 15, with the owner's yes and limit.
2. An avatar is trained once and stays as a card; for a new subject it is not trained again. This is how it is built.
3. Later a knowledge base, not now. A subject in it is divided into classes and lectures by the system, and on the card of an avatar one chooses the subject. The lecture comes with its timing: what to say, when to write, when to ask. No prompt has this yet: `KNOWLEDGE.md` has the door for a finished lesson, not the making of one. Today one address serves the whole module.

## Money

Spent so far: 0 rupees. Loaded for free: Python packages (180 MB), the small models of the checks (69 MB, MIT and Apache 2.0), Python 3.12 (22 MB) where it is missing, for prompt 9 FLUX.2 [klein] 4B (16.0 GB, Apache 2.0), and for prompt 10 Wan2.2 I2V A14B in 4 bit with its add-ons (25.9 GB, Apache 2.0), BiRefNet (0.44 GB, MIT), RIFE 4.25 (23 MB, MIT) and SAM 2.1 small (0.18 GB, Apache 2.0); each group has about 3 GB of Python packages; for prompt 11 VoxCPM2 (5.0 GB, Apache 2.0); for prompt 12 SoulX-FlashHead Pro with its ear (6.9 GB; the page says “other”, a lawyer checks it before a sale).
`imageio-ffmpeg` is BSD-2-Clause. The ffmpeg inside is GPL: it runs only as a program of its own and is never copied into this repository. Before the module goes to other people as one package, look at this again.

## Sessions

- 26 December 2026, desktop: prompt 12. Face and lips. Found on the way and repaired: the light of the real face flickered (its colours were matched in 16 bit); the glow of every finished stroke was painted again for each picture; the real head moves by up to 5.7 % of the picture, and the face would have trembled on the body; a picture that had come in time could still be shown up to a second later when no newer one was there. On the owner's word the smart board now fills the whole picture.
- 26 December 2026, desktop: prompt 11. The voice with VoxCPM2 on the desktop's own card. Found on the way and repaired: two words of lines on the board were cut in the middle, because the ear is up to 0.6 s wrong at the beginning of a word; the answer model stayed on the processor for half an hour after a job (19 to 25 s for an answer). The stand-in voice was heard by the ear although nobody uses the times of its words: without it a sentence takes 1.19 s instead of 2.36 s in the middle.
- 26 December 2026, desktop: prompt 10. Movements with Wan2.2 I2V on the desktop's own card. Found on the way and repaired: a double hand and a half transparent shirt in fast pictures; a hand that was green for one picture; a wall with a wrong green at the edge of the window; he stopped dead at the end of a clip; tiny jerks of somebody who only breathes. After a power cut a clip now goes on at its last finished step.
- 26 December 2026, desktop: prompt 9, pictures and poses. Found on the way and repaired: an avatar.json from an older version gave a 500 at the check; the page of a real run said “Practice mode”; an ear counted as an eye in the enlarged pictures; hair in the green light had black stairs at its edge.
- 26 December 2026, desktop: prompt 8, questions.
- 26 December 2026, desktop: what waited from prompts 5 and 7: the voice check and the small model.
- 26 December 2026, laptop: prompt 7 done without the small model, movement decisions and the live session. Found on the way and repaired: the service had no WebSocket library at all; a line just looked back at the class twice in a row; a movement of no length between two others.

- 26 December 2026, laptop: prompt 6 done, smart board, player and timeline. Found on the way and repaired: the teacher vanished while he pointed with still pictures; his picture covered the line he had just underlined; a paused clip never found its picture, because thirty sounds loading at once used every connection.

- 25 December 2026, laptop: prompt 5 done, photos and checks. Found on the way and repaired: the test of git complained about the laptop's own Sofia recordings, which git ignores on purpose; a test that waited for ever when the same photo came twice; the test window broke on the sign ₹.
- 25 December 2026, desktop: prompt 4 done, the pages use the service. Found on the way and repaired: when the service ended, an open page never noticed it, because the proxy of the website kept the connection open; "Replace" put the new photo beside the old one, and with 27 photos there was no room for it; a page left open in a second window jumped back to the photos after a run; a photo that was deleted while it was on its way filled the window of the service with an error text.
- 25 December 2026, desktop: prompt 3 done, jobs and the practice run. Found on the way and repaired: a machine that dropped out gave its job free again and again, so three made the same clip; a worker that could not start left the run hanging; a delete that was refused during a training left it without its run; with four processors only, as on GitHub, some tests were too slow; an answer in the middle of an upload got lost on Linux.
- 25 December 2026, desktop: prompt 2 done, the service. Found on the way and repaired: a deleted avatar left empty read-only folders on Windows; names that are too long gave a 500 on Linux; the setup waited for ever when a download hung.
- 25 December 2026, desktop: prompt 1 done, with the new kit. The first checks on GitHub had failed on Linux: a file name like `C:/x` was not refused there. Repaired. Last code commit `955e0ae`.
- 25 December 2026, desktop: with the first kit, first versions of the service, the practice run and the pages; signs and strokes of the board. Last commit `b3e4689`.
