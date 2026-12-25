# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next prompt:** 3

| Prompt | State | Tried on | Evidence |
|---|---|---|---|
| 1 The foundation | **done** | desktop, Linux, GitHub | a fresh clone on a PC without Python: one command, 47 s, all 37 tests pass, the pages open; [checks on GitHub](https://github.com/utkarsh0336/UAvatar-Live/actions/runs/51766562464) green on Windows and Linux |
| 2 The service | **done** | desktop, Linux, GitHub | every call of the contract has tests, 76 in all, and each line of "Done when" too; 500 MB out and in again with at most 81 MB of memory, every file identical; started with the real sample Eitan |
| 3 Jobs, costs and the practice run | open | | a first version works in `trainer/first`: queue, limit in rupees, a clip made again, a GPU lost. Missing: a job as a folder, the worker as a process of its own, `go-on` and `verdict`. Until then these calls of the service answer "comes with prompt 3" |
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
| All tests: 76, each file a program of its own, side by side | 29 s on Windows, 32 s on Linux | desktop, 25 December 2026 |
| Export "everything" of an avatar with 500 MB, and the import into a second data folder | 4.4 s out, 10.9 s in; memory of the service 77 MB before, at most 81 MB during it | desktop, 25 December 2026 |
| `python -m trainer` until service and website answer | 1.2 to 2.1 s | desktop, 25 December 2026 |
| Checks on GitHub after a push: Windows, Linux and website side by side | 1 min 24 s | GitHub, 25 December 2026 |
| Practice run from the upload to `ready`, with a stop at the limit in between | 66 s | desktop, 25 December 2026 |
| Whole training of 110 jobs without waiting: work of the service itself | 4 s | desktop, 25 December 2026 |
| Face finder YuNet on the 27 pictures of the kit | one face on 24, none on the 3 without a face; 20 ms each | desktop, 25 December 2026 |

## Good to know

- **Two services until prompt 4.** `python -m trainer` starts the real one, `trainer/service`, and the pages beside it are still the preview. `python -m trainer try` and `practice` use the first
  version, `trainer/first`, with a contract of its own. Prompt 4 puts the pages on the real one; then `trainer/first`, `tests/test_first.py` and `fastjsonschema` go.
- Everything on the pages is practice: still pictures, stand-in voices, example rupees.
- At its first start the service brings Eitan's `avatar.json` from the form of the kit into the form of the contract. The old file stays beside it as `kit.json`: only it knows the points of the stylus.
- **For prompt 3:** `states.py` knows the changes of the jobs already (`good`, `again`, `everything is made`, `limit`, `failed`). `Service` in `avatars.py` answers the calls of the jobs with a 501 after it has looked at the state.
- **For prompt 4:** the places come with a call of their own, a moment after the title "Time and cost". For this moment the page shows nothing and says nothing.
- **For prompt 5:** the eight sample photos of the preview (`site-media/studio`) are 720 pixels wide, so the real check calls them too small. Practice uses the photos of the kit, 1,024 pixels.
  Still to do there: colours with a profile (an iPhone's Display P3) into sRGB; `pi-heif` instead of `pillow-heif`, it only reads and brings no GPL part; the line with the date after a delete.
- **For prompt 6:** cut-outs of Eitan: `ready`, `listen` and `point` have 1536 x 864 pixels, `write` and `look_back` 1536 x 1024. The tip of the stylus is at 766, 275 in `write` and
  631, 277 in `look_back`. In `point` he points with his finger, without a stylus: its tip is at 915, 481.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.
- `verify-studio.mjs` needs an answer on `/api/access`: start the backend first, or its four checks "no errors" fail.

## Money

Spent so far: 0 rupees. Loaded for free: Python packages (110 MB), YuNet (0.2 MB, MIT), and Python 3.12 (22 MB) where it is missing.

## Sessions

- 25 December 2026, desktop: prompt 2 done, the service. Found on the way and repaired: a deleted avatar left empty read-only folders on Windows; names that are too long gave a 500 on Linux; the setup waited for ever when a download hung.
- 25 December 2026, desktop: prompt 1 done, with the new kit. The first checks on GitHub had failed on Linux: a file name like `C:/x` was not refused there. Repaired. Last code commit `955e0ae`.
- 25 December 2026, desktop: with the first kit, first versions of the service, the practice run and the pages; signs and strokes of the board. Last commit `b3e4689`.
