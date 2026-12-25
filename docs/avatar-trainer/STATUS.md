# Avatar Trainer: status

Read this in every session, after [worklog/START-HERE.md](../../worklog/START-HERE.md). Keep it short: facts, not stories.

**Next prompt: 1**, begun on the desktop on 25 December 2026. The [18 prompts](prompts/README.md) replace the eight stages of the first kit.

| Prompt | State | What is there | What is missing |
|---|---|---|---|
| 1 The foundation | **begun** | rules, the 18 prompts, plan and lists of the first kit; a contract as JSON Schema; checks on GitHub (never run yet) | own environment `envs/service`, setup with one command, `settings.py`, `lists.py`, contract as pydantic models with `openapi.json`, checks on Windows and Linux |
| 2 The service | open | a first version from stage 1 on Python's own web server: avatars, photos, files, events | FastAPI, ranges, Last-Event-ID, export and import, table of the states, delete with the name, the log |
| 3 Jobs, costs, practice run | open | a first version from stage 1: queue inside the service, limit in rupees, practice run in 66 s, one clip made again, one GPU lost | a job as a folder, a worker as a process of its own with a lease, `go-on` and `verdict` as calls |
| 4 The pages use the service | open | a first version from stage 2: the whole way in the browser, 47 checks in Chrome and Edge | the calls of prompts 2 and 3, types made from `openapi.json`, `.env.local` |
| 5 Photos and checks | open | size, light, one person (YuNet) | everything else |
| 6 Smart board, player, timeline | open | all signs as strokes, looked at: `frontend/src/teacher/board` (not in git yet) | everything else |
| 7 Movement decisions, live session | open | | |
| 8 Questions | open, desktop | | |
| 9 Pictures and poses on the RTX 3050 | open, desktop | | |
| 10 Movements | open, desktop | | |
| 11 The voice | open, desktop | | |
| 12 Face and lips | open, desktop | | |
| 13 AMD, Modal, RunPod, not used | open | | |
| 14 First test on a rented GPU | needs my yes and a limit | | |
| 15 The full training of Eitan | needs my yes and a limit | | |
| 16 The live lesson, end to end | needs my yes and a limit | | |
| 17 Online: classes on the website | needs my yes, for the server | | |
| 18 The last check | open, desktop | | |

## Waits for the desktop

Nothing yet.

## Open questions for me

1. **The repository is public:** https://github.com/utkarsh0336/uavatar-live opens without a login (checked again on 25 December 2026, 14:50 IST). Nothing of this module is pushed until I
   have answered: make it private (GitHub, Settings, General, Danger Zone), or public is fine.
2. **The new kit is missing.** The PDF with the 18 prompts speaks of a new `avatar-trainer-kit.zip` with `RULES.md`, the prompts, a new `PLAN.md` (14 sections) and `picture_texts.json`.
   In Downloads lies only the first one (25 December, 13:44 IST). Until it is there: the prompts come from the PDF, the rules from the prompt of the first kit, and PLAN.md is the old one.

## Measured

| What | Number | Device, date |
|---|---|---|
| Practice run from the upload to `ready`, with a stop at the limit in between | 66 s | desktop, 25 December 2026 |
| Whole training of 110 jobs without waiting: work of the service itself | 4 s | desktop, 25 December 2026 |
| Face finder YuNet on the 27 pictures of the kit | one face on 24, none on the 3 without a face; 20 ms each | desktop, 25 December 2026 |

## Good to know

- See the pages: `python -m trainer` with my avatars, `python -m trainer try` with a copy of Eitan to play with. Everything there is practice: still pictures, stand-in voices, example rupees.
- The website uses the service only when it is started this way. The build for the public website does not contain these pages.
- `verify-studio.mjs` needs an answer on `/api/access`: start the backend first, or its four checks "no errors" fail.
- `trainer/data/pictures.json` is new: the 27 names and texts of Eitan's `avatar.json`, so that the code does not need a private file for them.
- The eight sample photos of the preview (`site-media/studio`) are 720 pixels wide, so the real check calls them too small. Practice uses the photos of the kit, 1,024 pixels.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.

## Money

Spent so far: ₹0. Loaded for free: Python packages (about 130 MB) and YuNet (0.2 MB, MIT).

## Sessions

What was done on which day stands in [worklog](../../worklog/START-HERE.md). Found on 25 December by the test with three visitors at once, both repaired and with a test of their own: the
face finder broke when two avatars were checked at the same moment, and the service refused some of many pictures asked for at once.
