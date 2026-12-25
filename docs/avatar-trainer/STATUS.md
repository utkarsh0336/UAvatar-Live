# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next prompt:** 2

| Prompt | State | Tried on | Evidence |
|---|---|---|---|
| 1 The foundation | **done** | desktop, Linux, GitHub | a fresh clone on a PC without Python: one command, 47 s, all 37 tests pass, the pages open; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51766562464) green on Windows and Linux |
| 2 The service | open | | a first version works, on Python's own web server: avatars, photos, files, events. Missing: FastAPI and the calls of `trainer/contract`, ranges, Last-Event-ID, export and import, delete with the name, the log |
| 3 Jobs, costs and the practice run | open | | a first version works inside the service: queue, limit in rupees, a clip made again, a GPU lost. Missing: a job as a folder, the worker as a process of its own, `go-on` and `verdict` |
| 4 The pages use the service | open | | a first version works: from the photos to "ready" in the browser. Missing: the calls of prompts 2 and 3, types made from `openapi.json`, `.env.local` |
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
| All tests | 31 to 34 s on Windows, 22 s on Linux | desktop, 25 December 2026 |
| Checks on GitHub after a push: Windows, Linux and website side by side | 1 min 24 s | GitHub, 25 December 2026 |
| Practice run from the upload to `ready`, with a stop at the limit in between | 66 s | desktop, 25 December 2026 |
| Whole training of 110 jobs without waiting: work of the service itself | 4 s | desktop, 25 December 2026 |
| Face finder YuNet on the 27 pictures of the kit | one face on 24, none on the 3 without a face; 20 ms each | desktop, 25 December 2026 |

## Good to know

- Pages: `python -m trainer` with my avatars, `python -m trainer try` to play with a copy. Everything there is practice: still pictures, stand-in voices, example rupees.
- **For prompt 2:** `trainer/contract/calls.py` has every call without a body. The service is right when `trainer.contract.schema.openapi(app)` gives the same for both. The first
  service and the pages still speak `trainer/service/first_contract.json`; it goes with prompts 2 and 4, and `fastjsonschema` with it.
- **For prompt 5:** the eight sample photos of the preview (`site-media/studio`) are 720 pixels wide, so the real check calls them too small. Practice uses the photos of the kit, 1,024 pixels.
- **For prompt 6:** cut-outs of Eitan: `ready`, `listen` and `point` have 1536 x 864 pixels, `write` and `look_back` 1536 x 1024. The tip of the stylus is at 766, 275 in `write` and
  631, 277 in `look_back`. In `point` he points with his finger, without a stylus: its tip is at 915, 481.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.
- `verify-studio.mjs` needs an answer on `/api/access`: start the backend first, or its four checks "no errors" fail.

## Money

Spent so far: 0 rupees. Loaded for free: Python packages (110 MB), YuNet (0.2 MB, MIT), and Python 3.12 (22 MB) where it is missing.

## Sessions

- 25 December 2026, desktop: prompt 1 done, with the new kit. The first checks on GitHub had failed on Linux: a file name like `C:/x` was not refused there. Repaired. Last code commit `955e0ae`.
- 25 December 2026, desktop: with the first kit, first versions of the service, the practice run and the pages; signs and strokes of the board. Last commit `b3e4689`.
