# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next prompt:** 5, on the laptop. The owner decided on 25 December 2026: the desktop stops after prompt 4. The laptop does 5, 6 and 7. After them the desktop is needed: 8 to 12 want its GPU, and 13 wants the numbers measured in 9 to 12.

| Prompt | State | Tried on | Evidence |
|---|---|---|---|
| 1 The foundation | **done** | desktop, Linux, GitHub | a fresh clone on a PC without Python: one command, 47 s, all 37 tests pass, the pages open; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51766562464) green on Windows and Linux |
| 2 The service | **done** | desktop, Linux, GitHub | every call of the contract has tests, 76 in all, and each line of "Done when" too; 500 MB out and in again with at most 81 MB of memory, every file identical; started with the real sample Eitan; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51773294986) |
| 3 Jobs, costs and the practice run | **done** | desktop, Linux, GitHub | through the calls alone from the upload to `ready` in 60 s; service and worker killed hard at three moments, then each of them alone: the run goes on, and `logs/jobs.log` proves that nothing that was finished was made twice; a limit of ₹300 stops below ₹300 and goes on with a higher one; two avatars at once do not mix. 113 tests in all; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51781505175) |
| 4 The pages use the service | **done** | desktop, Linux, GitHub | `verify-trainer.mjs` in Chrome and Edge: 84 checks. The whole way with the mouse, the whole way with the keyboard alone, a real person with a form in two windows, a phone, and a service that is not there, goes away and comes back. All pages looked at, 1440 and 390 pixels wide. Without the switch `verify-studio.mjs` passes as before, and a build is the preview even on a PC with the switch. 106 Python tests; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51787773911) |
| 5 Photos and checks | open | | begun: size, light, one person |
| 6 Smart board, player and timeline | open | | begun: all signs as strokes, `frontend/src/teacher/board` |
| 7 Movement decisions and the live session | open | | |
| 8 Questions: listen, answer, go on | open, desktop | | |
| 9 The desktop's own GPU: pictures and poses | open, desktop | | |
| 10 Movements: from two pictures to a finished clip | open, desktop | | |
| 11 The voice | open, desktop | | |
| 12 Face and lips | open, desktop | | |
| 13 AMD, Modal and RunPod, ready but not used | open | | |
| 14 First test on a rented GPU | needs my yes | | |
| 15 The full training of Eitan | needs my yes | | |
| 16 The live lesson, end to end | needs my yes | | |
| 17 Online: classes on the website | needs my yes | | |
| 18 The last check: everything end to end | open, desktop | | |

## Waits for the desktop

Nothing yet.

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
- **For prompt 5:** until then only the name of the file says which place a photo has; without a hint the page asks me. The eight sample photos of the preview (`site-media/studio`) are 720 pixels wide, so the real check calls them too small. Practice uses the photos of the kit, 1,024 pixels.
  Still to do there: colours with a profile (an iPhone's Display P3) into sRGB; `pi-heif` instead of `pillow-heif`, it only reads and brings no GPL part; the line with the date after a delete.
- **For prompt 6:** cut-outs of Eitan: `ready`, `listen` and `point` have 1536 x 864 pixels, `write` and `look_back` 1536 x 1024. The tip of the stylus is at 766, 275 in `write` and
  631, 277 in `look_back`. In `point` he points with his finger, without a stylus: its tip is at 915, 481.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.
- `verify-studio.mjs` checks the preview: start the website with `VITE_TRAINER=0` for it. It also needs the answers of the backend to `/api/access` and `/api/local-pilot/portrait.png`, or its checks "no errors" fail.

## Money

Spent so far: 0 rupees. Loaded for free: Python packages (180 MB), YuNet (0.2 MB, MIT), and Python 3.12 (22 MB) where it is missing.
`imageio-ffmpeg` is BSD-2-Clause. The ffmpeg inside is GPL: it runs only as a program of its own and is never copied into this repository. Before the module goes to other people as one package, look at this again.

## Sessions

- 25 December 2026, desktop: prompt 4 done, the pages use the service. Found on the way and repaired: when the service ended, an open page never noticed it, because the proxy of the website kept the connection open; "Replace" put the new photo beside the old one, and with 27 photos there was no room for it; a page left open in a second window jumped back to the photos after a run; a photo that was deleted while it was on its way filled the window of the service with an error text.
- 25 December 2026, desktop: prompt 3 done, jobs and the practice run. Found on the way and repaired: a machine that dropped out gave its job free again and again, so three made the same clip; a worker that could not start left the run hanging; a delete that was refused during a training left it without its run; with four processors only, as on GitHub, some tests were too slow; an answer in the middle of an upload got lost on Linux.
- 25 December 2026, desktop: prompt 2 done, the service. Found on the way and repaired: a deleted avatar left empty read-only folders on Windows; names that are too long gave a 500 on Linux; the setup waited for ever when a download hung.
- 25 December 2026, desktop: prompt 1 done, with the new kit. The first checks on GitHub had failed on Linux: a file name like `C:/x` was not refused there. Repaired. Last code commit `955e0ae`.
- 25 December 2026, desktop: with the first kit, first versions of the service, the practice run and the pages; signs and strokes of the board. Last commit `b3e4689`.
