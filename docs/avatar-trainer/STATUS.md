# Avatar Trainer: status

Read this first in every session. Keep it short: facts, not stories. Newest on top.

**Next step:** Stage 2, step 1 (the switch `VITE_TRAINER=1` and the path `/trainer`).

| Stage | State | Tried on | Evidence |
|---|---|---|---|
| 1 Service and practice mode | done on the desktop; the run on GitHub waits for the first push | desktop | `python -m trainer test`: 20 tests, 19 to 25 s. `python -m trainer practice`: from the upload to `ready` in 66 s |
| 2 The pages use the service | open | | |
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

- `trainer/data/pictures.json` is new: the 27 names and texts of Eitan's `avatar.json`, so that the code does not need a private file for them.
- The eight sample photos of the preview (`site-media/studio`) are 720 pixels wide, so the real check calls them too small. Practice uses the photos of the kit, 1,024 pixels.
- The estimate counts with four tries of 90 seconds for a clip and 25 seconds beside each try. That gives 15.6 GPU hours, as in `costs.json`.

## Money

Spent so far: ₹0. Loaded for free: Python packages (about 130 MB) and YuNet (0.2 MB, MIT).

## Sessions

- 25 December 2026, desktop: kit unpacked, stage 1 built and tried.
