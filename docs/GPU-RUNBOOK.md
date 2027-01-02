# From “credit added” to “the teacher is live”

One command leads through everything that needs a rented card. Credit alone starts nothing: each stage that costs asks for **your limit** and **your yes**.
Written 2 January 2027. All of it was tried with a made-up Modal and stand-ins; **no stage of this list has run with this command on a real card**.

**First:** open PowerShell in the folder of the repository.

**Does `python` only open a shop, or say nothing?** On the laptop it is not installed under that name. Then put the trainer's own one in its place, in every line below: `& "$HOME\Documents\UAvatar-private\avatar-trainer\envs\python\python.exe" -m trainer gpu all`.

| | You type | What happens |
|---|---|---|
| 1 | `python -m trainer gpu all` | the list: what is done, what is next, how long, what it needs. Free, asks nobody |
| 2 | `python -m trainer gpu all --next` | does the **one** stage that is due. It checks everything first, then asks for your limit and your yes |
| 3 | the same again | until the list says “Everything is done” |

For another teacher than Eitan: add `--avatar <id>`. Want to see it first without cost? `python -m trainer gpu all --practise` (about 2 minutes on this PC).

## The stages

| Stage | Card time | You do |
|---|---|---|
| setup, key, limits | none | say yes to Modal's program; type the key (hidden); type this month's limits. They count at once, also while the trainer is open |
| call (can be left out) | about 46 min with Nancy, 34 without her, estimated; 9 more when the face compiles again. **Never more than 60** | type the limit: **4.30 dollars** are about 55 minutes at January's price; with less it ends earlier, and the same command goes on later with what is missing. First Eitan's picture (made by AI) and our own copies of the small ears go to Modal, and the software is put together there, without a card. `all --next` names that before its one yes; `gpu call` alone asks for each of these steps, and then for the card. It measures the live call of Nancy, Jarvis and Eitan (all three pictures are made by AI; fewer with `gpu call --who jarvis`), also in a browser on this PC; then a talk in Spanish, in Hindi and in Hebrew with the better ear for all four languages, five computer voices that hum over his answer, and the ears side by side. VoxCPM2 has to lie on the Volume: `python -m trainer gpu fill voice`. Table: `python -m trainer gpu call --table` |
| models | none; up to 3 h to load | say yes if something is missing |
| clip | estimate: 10 min; at most 20, then it ends by itself | look at one movement, the turn to the board: `all --good clip` or `all --bad clip "why"`. Two orders for this turn were refused in December; this is a third one, made in one piece, and it has not run yet |
| class | estimate: 23 min, 15 when the face was compiled before; at most 45, then it ends by itself | nothing. Its software is put together at Modal first, without a card. Then ten minutes of a live class are measured: what the card draws, and apart from it what arrives on this PC. The pictures need about 5 megabits a second; a slower line makes the trial bad, and the sentence says that it was the line |
| pictures | not measured | open the trainer before (`python -m trainer`). Then choose one of four voices on its page |
| train | 2 to 8 h, calculated from December | mark each movement *good* or *again*; then your second yes |
| lesson | one lesson | in the school: *Teaching machines*, place *Modal*, your limits. Start a lesson. Then `all --good lesson` |
| beside, load, tongues (can be left out: `all --skip <stage>`) | estimates: 19, 2 × 23 and 15 min; at most twice as long, then each ends by itself | listen to the Hebrew and Arabic sentences |

**When a check says no, it stops there** and nothing dearer begins. After a repair: `all --again <stage>`. A stage that broke off goes on with the same command; finished parts are not paid again.

Every single word behind `python -m trainer gpu` that starts something (`call`, `clip`, `step a`, `fill`, `prove-stop` ...) asks for your yes too, each time, and names the most that it can cost.

**On the first day of a month, begin after 5:30 in the morning (India).** Modal probably counts a month by the clock of London (UTC; not checked). A start before that takes the bill of the old month into the new one: then the new month allows less, never more.

**One word alone, with its own limit:** `python -m trainer gpu limits --month <dollars> --step t_call=<dollars>`, then `python -m trainer gpu call --who jarvis,eitan`. The month has to have room for that limit, for what its bill says already, and for the limits of December that are kept aside (`gpu limits --step e=0` frees the largest); else the run becomes shorter, and it says so before the yes.

**To spend as little as possible:** the owner's own call from the laptop's page comes first. A call of two minutes costs about 0.31 to 0.36 dollars (measured at the end of December), and with `UAV_INTERACTION_LOG=1` the server writes its times into the log: first attentive picture, each reaction, the last sound after an interruption. The measuring run is needed for 20 tries of each thing; `--who jarvis` alone is estimated at 29 minutes and 1.99 dollars.

**During a run:** mains plugged in, lid open, near the router, the window stays open. Windows is asked not to sleep meanwhile; a closed lid still ends the run. After a break: `stop-all`, then the same command soon; what was measured is kept.

## Stop

- Everything, at once: `python -m trainer gpu stop-all`. Only a look: `python -m trainer gpu proof`.
- It also stops by itself: at your limit, at the time of the stage, when this PC is silent, and when the work is done.
- If nothing helps: modal.com, *Apps*, *Stop*. Set a budget there too; it is the last net.

## What it cannot promise

- **How good he looks.** In December the judges refused all nine speaking films and ten of the twelve movements. That is why one movement comes first.
- **The exact time.** Measured are: one clip 2.6 to 6.3 min, compiling 9.3 min, the live face 29 pictures a second, a live call ready after about 3.5 min. Everything else is an estimate.
- **Whether a caller is understood.** In the run `call` no person is heard. The Spanish and Hindi are spoken by Kokoro; **every Hebrew sound, of the caller and of the avatar, is made by VoxCPM2**. The sentences were written by an AI, and nobody who speaks these languages has read them.
- Hebrew and Arabic: two models for listening are missing and need your yes. Online classes with LiveKit are not written.

More detail: [avatar-trainer/FIRST-RUN.md](avatar-trainer/FIRST-RUN.md).
