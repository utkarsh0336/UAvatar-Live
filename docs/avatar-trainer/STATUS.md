# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next prompt:** 4

| Prompt | State | Tried on | Evidence |
|---|---|---|---|
| 1 The foundation | **done** | desktop, Linux, GitHub | a fresh clone on a PC without Python: one command, 47 s, all 37 tests pass, the pages open; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51766562464) green on Windows and Linux |
| 2 The service | **done** | desktop, Linux, GitHub | every call of the contract has tests, 76 in all, and each line of "Done when" too; 500 MB out and in again with at most 81 MB of memory, every file identical; started with the real sample Eitan; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51773294986) |
| 3 Jobs, costs and the practice run | **done** | desktop, Linux | through the calls alone from the upload to `ready` in 60 s; service and worker killed hard at three moments, then each of them alone: the run goes on, and `logs/jobs.log` proves that nothing that was finished was made twice; a limit of ₹300 stops below ₹300 and goes on with a higher one; two avatars at once do not mix. 113 tests in all |
| 4 The pages use the service | open | | a first version works with the first service: from the photos to "ready" in the browser. Missing: the calls of prompts 2 and 3, types made from `openapi.json`, `.env.local` |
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
| All tests: 113, each class a program of its own, side by side | 85 s on Windows, 80 s on Linux; with only four processors 122 s and 101 s | desktop, 25 December 2026 |
| Practice run through the calls: upload, check, both approvals, 110 parts on 6 machines that do not exist | 60 s; as an example 16 GPU hours and ₹2,063, estimated ₹2,518 with a quarter as a reserve | desktop, 25 December 2026 |
| Limit of ₹300 in practice mode | stops at ₹276, with 11 of 110 parts | desktop, 25 December 2026 |
| One practice clip: 81 pictures of 480 x 960, drawn, written as H.264 and checked | 0.8 s, about 0.1 MB | desktop, 25 December 2026 |
| Export "everything" of an avatar with 500 MB, and the import into a second data folder | 4.4 s out, 10.9 s in; memory of the service 77 MB before, at most 81 MB during it | desktop, 25 December 2026 |
| `python -m trainer` until service and website answer | 1.2 to 2.1 s | desktop, 25 December 2026 |
| Checks on GitHub after a push: Windows, Linux and website side by side | 1 min 24 s | GitHub, 25 December 2026 |
| `python -m trainer practice`: the same with the files of the kit, a bad photo and a stop at the limit in between | 65 s | desktop, 25 December 2026 |
| Face finder YuNet on the 27 pictures of the kit | one face on 24, none on the 3 without a face; 20 ms each | desktop, 25 December 2026 |

## Good to know

- **Two services until prompt 4.** `python -m trainer` starts the real one, `trainer/service`, and the pages beside it are still the preview. `python -m trainer practice` uses the real one too.
  Only `python -m trainer try` still has the first version, `trainer/first`, with a contract of its own. Prompt 4 puts the pages on the real one; then `trainer/first`, `tests/test_first.py` and `fastjsonschema` go.
- Everything on the pages is practice: still pictures, stand-in voices, example rupees.
- At its first start the service brings Eitan's `avatar.json` from the form of the kit into the form of the contract. The old file stays beside it as `kit.json`: only it knows the points of the stylus.
- **Decided in prompt 3:** clips are written by ffmpeg, a program of its own from the package `imageio-ffmpeg`: H.264 plays in every browser. "Again" makes only this part new. A part that shares clips with it (writing is also in the movements) waits for my word again.
  With another voice, the voice part and the sample lesson are made again. A result of practice mode never counts at a real place: there everything is made for real, beginning with the check.
- **For prompt 9:** `plan.SECONDS` and `MEMORY_GB` are the numbers of the plan, for an RTX 5090. The desktop needs its own. A new place is one class in `gpu/`, and one function in `steps/` for each kind of job.
- **For prompt 10:** `clip.finish` is in the contract but is not planned yet: in practice `clip.make` draws the finished clip. Eight tries of a clip in a row, then it is given up; the new pose picture and the new text after that are still to do.
- **For prompt 11:** the sample lesson stays as it is when only the voice part is made again. Think about it when the lesson speaks with the real voice.
- **For prompt 13:** after a start of the service every run goes on by itself. For rented machines: only on the device that began it, and first look which of its machines are still there. `limits.run_hours` is not used yet.
- **For prompt 4:** the places come with a call of their own, a moment after the title "Time and cost". For this moment the page shows nothing and says nothing.
- **For prompt 5:** the eight sample photos of the preview (`site-media/studio`) are 720 pixels wide, so the real check calls them too small. Practice uses the photos of the kit, 1,024 pixels.
  Still to do there: colours with a profile (an iPhone's Display P3) into sRGB; `pi-heif` instead of `pillow-heif`, it only reads and brings no GPL part; the line with the date after a delete.
- **For prompt 6:** cut-outs of Eitan: `ready`, `listen` and `point` have 1536 x 864 pixels, `write` and `look_back` 1536 x 1024. The tip of the stylus is at 766, 275 in `write` and
  631, 277 in `look_back`. In `point` he points with his finger, without a stylus: its tip is at 915, 481.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.
- `verify-studio.mjs` needs an answer on `/api/access`: start the backend first, or its four checks "no errors" fail.

## Money

Spent so far: 0 rupees. Loaded for free: Python packages (180 MB), YuNet (0.2 MB, MIT), and Python 3.12 (22 MB) where it is missing.
`imageio-ffmpeg` is BSD-2-Clause. The ffmpeg inside is GPL: it runs only as a program of its own and is never copied into this repository. Before the module goes to other people as one package, look at this again.

## Sessions

- 25 December 2026, desktop: prompt 3 done, jobs and the practice run. Found on the way and repaired: a machine that dropped out gave its job free again and again, so three made the same clip; a worker that could not start left the run hanging; a delete that was refused during a training left it without its run; with four processors only, as on GitHub, some tests were too slow; an answer in the middle of an upload got lost on Linux.
- 25 December 2026, desktop: prompt 2 done, the service. Found on the way and repaired: a deleted avatar left empty read-only folders on Windows; names that are too long gave a 500 on Linux; the setup waited for ever when a download hung.
- 25 December 2026, desktop: prompt 1 done, with the new kit. The first checks on GitHub had failed on Linux: a file name like `C:/x` was not refused there. Repaired. Last code commit `955e0ae`.
- 25 December 2026, desktop: with the first kit, first versions of the service, the practice run and the pages; signs and strokes of the board. Last commit `b3e4689`.
