# The first real run

What the owner presses and types when there is GPU credit. Written on 1 January 2027. Everything here was tried with stand-ins only: a made-up Modal on the laptop, no card, no cost. What was never tried for real is named at the end.

**The short way since 2 January 2027:** [../GPU-RUNBOOK.md](../GPU-RUNBOOK.md). `python -m trainer gpu all` shows every stage and `all --next` does the one that is due, the cheapest proof first. This page is the longer one: the same button, pressed by hand in the school.

All commands: in the folder of the repository, in PowerShell. A command that costs something says so here.

## 1. Once, before the first run (about 10 minutes, no cost)

| | Press or type | What it proves | Good, if |
|---|---|---|---|
| 1 | On modal.com, *Settings → Usage*: look at the credit. Set the budget of the workspace there | Modal itself stops at this amount. It is the last net, outside of our program | the credit is shown, and the budget is not higher than you want to pay |
| 2 | `python -m trainer gpu limits`. They count at once, also while the trainer is open | Your limits for **this month**: dollars for everything at Modal, for practice without a card, and rupees for one run. Old limits never count in a new month | it repeats your numbers |
| 3 | `python -m trainer gpu ready` | Key, limits, models, licences, the right Python for each kind of work, and that nothing runs now. It only reads lists | the last line says “It may begin” |

Each line with **NO** says what to do. The usual ones:

- The key is missing: `python -m trainer gpu key modal` (the typing is hidden; it goes into the key store of Windows).
- A model is missing: `python -m trainer gpu fill <name>`. **This costs a little** (a machine without a card, inside the limit for practice), and the stored gigabytes cost every day.
- Something of ours still runs: if a run has just ended, wait a minute. Else `python -m trainer gpu stop-all`.

## 2. One try of the whole way for cents (about half an hour, recommended)

The same button, the same Modal, but without a card: every job is done by its stand-in. It proves the line, the key, the image, the books, the stop and the way home. It proves nothing about the quality.

1. Close the trainer. Then type `$env:TRAINER_STAND_IN = "1"` and, in the same window, `python -m trainer`.
2. Make a **new** avatar with an AI-made picture, for example “Try”. Press *Start the check*, place *Modal*, a small limit in rupees.
3. While it works: press *Stop*, wait a minute, press *Go on*. What was finished is not made again.
4. At the end: `python -m trainer gpu proof` has to say that nothing runs. Delete the avatar “Try” and close the window. The next window is without the word again.

The image is built at the first start; that alone can take some minutes.

## 3. The first real avatar (this costs)

Start the trainer (`python -m trainer`) and the school (`python -m school`).

| | Who | Press or type | What happens | Where it stops by itself |
|---|---|---|---|---|
| 1 | Teacher, *UAvatar* | *New avatar*, one picture, *Train* | practice, free. Then *Ask for a real training* | nothing is rented |
| 2 | UAvatar's admin, *UAvatar → Real trainings* | *Look at the pictures*, tick that you looked, place *Modal*, *What a class needs*, type the limit in rupees, *Yes, start it* | one card starts and makes the missing pictures and four voices | at the limit; at your hours; after 5 minutes without work |
| 3 | Teacher | listens to the four voices, chooses one, *Take this voice and train* | poses, then the twelve movements that matter most, then the rest, the voice, the lips, the sample lesson | the same limit for all together |
| 4 | Teacher | *Good, or again?*: every movement beside the others, good or again with a reason | only what is marked is made again | the same limit |
| 5 | Teacher | approve; then the switch *Classes of my school may choose it* | the avatar stands in the list for a class | – |
| 6 | Owner | `python -m trainer gpu proof`, `python -m trainer gpu spent` | nothing runs; our book beside the bill of Modal | – |

**Choose *What a class needs* for the first one.** These are 18 of the 80 movements and the calm face; the avatar is ready with them. From the measured time of December (377 seconds for one try of a clip) one try of each is about 2 card hours; if only one in four is good, about 8. All 96 would be about 10 hours and 40 hours. Calculated, not measured. Pictures, poses, voice and lips were never timed on this card; they come on top. The page shows an estimate in rupees before the yes.

## 4. How it is stopped

- In the school: *Real trainings → Stop* (it can go on) or *End it* (the yes is over). The teacher can stop it too.
- In the trainer: *Stop*.
- In PowerShell: `python -m trainer gpu stop-all`. It ends everything of ours and shows Modal's own list.
- If all of that fails: modal.com, *Apps*, *Stop*.

The PC may break down or lose the internet: the card finishes its job, waits 5 minutes for the next one and ends. What it finished lies at Modal until the PC takes it home.

## 5. When it stopped before the end

| It says | Do |
|---|---|
| Your limit is used up | *Real trainings*: type a new limit for everything together, *Go on*. Finished parts are not paid again |
| The limits were given for another month | `python -m trainer gpu limits` |
| No card was free | nothing was paid. *Go on* later |
| Some parts did not succeed (a movement gets eight tries) | *Go on* tries them again. *Go on without them*: the avatar becomes ready without these movements, and for a turn its way back is made as a movement of its own |
| Anything else | `python -m trainer gpu ready` names it. The log: `<private>/rented/modal/log.txt` |

## 6. A movement that a person shows (only later, and only as a test)

The large movements (turning, raising the arm) looked like a robot in December. There is now a second way: an adult makes the movement in a film of a few seconds, and the avatar follows it. **It was never tried with the real model.**

1. *UAvatar → Movements shown by a person*: print the form, let the person sign it, choose the film and the form. Only the points of the joints are kept, never the film.
2. `python -m trainer gpu fill clips-led` loads the model (69 GB, Apache 2.0). **This costs**, and it is stored until `python -m trainer gpu clean led`.
3. Switch on **one** movement, for example *Turning to the board*, and mark only this one *again*. Compare it with the old one before you switch on others.

## 7. What was never tried for real

- The button at the real Modal. In December only the commands `gpu step …` ran there.
- Poses, pictures, the voice add-on and the film of the lips on this card, with this button.
- The time and the price of everything except the clips.
- A real card for a live class (`trainer/gpu/class_card.py`), the faster way of its face in a lesson, and an expressive voice beside that face. The school can choose *Modal* for its classes only after `python -m trainer gpu class` was good; the voice stays off until `python -m trainer gpu beside` was good.
- The movement shown by a person (section 6), and the program of its model: not even its tiny stand-in ran, because its Python is not on the laptop.
- The check of a Hebrew or Arabic voice. It needs ears for these languages, which are not on this PC: `ivrit-ai/whisper-large-v3-turbo-ct2` (Hebrew, 1.6 GB, Apache 2.0) and `deepdml/faster-whisper-large-v3-turbo-ct2` (Arabic, 1.6 GB, MIT). They are loaded only with your yes. Until then the page says “not checked”: listen yourself.
- AMD, AceCloud and RunPod. They cannot be chosen, because no limit would end their cost.
