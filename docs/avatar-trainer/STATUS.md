# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next step:** Stage 3, step 1 (the strokes of the smart board).

| Stage | State | Tried on | Evidence |
|---|---|---|---|
| 1 Service and practice mode | done on the desktop; the run on GitHub waits for the first push | desktop | `python -m trainer test`: 22 tests, 20 to 30 s. `python -m trainer practice`: from the upload to `ready` in 66 s |
| 2 The pages use the service | done on the desktop | desktop, Chrome and Edge | `verify-trainer.mjs`: 47 checks in one minute, three visitors at once, both browsers. `verify-studio.mjs` with the switch off: 62 of 62, and 30 screenshots without a visible difference to the website before this module. `npm run build` passes |
| 3 Smart board and teacher | open | | |
| 4 Decisions and questions | open | | |
| 5 First real parts on the desktop | open | | |
| 6 Modal and RunPod, ready but not used | open | | |
| 7 First test on a rented GPU | needs my yes | | |
| 8 Full training of Eitan | needs my yes | | |

## Waits for the desktop

Nothing yet.

## Open questions for me

1. **The repository is public:** https://github.com/utkarsh0336/uavatar-live opens without a login (checked on 25 December 2026). Nothing of this module is pushed until I have
   answered: make it private (GitHub, Settings, General, Danger Zone), or public is fine.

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

- 25 December 2026, desktop: kit unpacked, stages 1 and 2 built and tried. The test with three visitors at once found two real faults, both repaired and with a test of their
  own: the face finder broke when two avatars were checked at the same moment, and the service refused some of many pictures asked for at once.
