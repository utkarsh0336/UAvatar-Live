# Reactions: an avatar who listens

A nod, a smile or a serious look comes from **what was said and when**, not from chance. Chance only makes two nods a little different.
Off by default. One switch for the calls of Jarvis and Nancy: `UAV_REACTIONS=1`. Without it every message and every picture is as before.

One reaction is one small message. The calls and the classroom use the same words; each draws them in its own way.

## The message

| Field | What it says | If it is wrong |
|---|---|---|
| `v` | 1 | another number: dropped |
| `session_id` | which call or class | missing, or of another call: dropped |
| `turn_id`, `clause_id` | which answer, which part of it | no whole number from 0: dropped |
| `phase` | `listening`, `thinking`, `speaking` | unknown: taken from the clock |
| `reaction` | `nod`, `double_nod`, `slow_lids`, `brow_raise`, `warm_smile`, `soft_concern`, `brief_surprise`, `head_tilt`, `still`, `firm` | unknown: `still` |
| `emotion` | the avatar's **own manner**: `neutral`, `glad`, `serious`, `surprised`, `curious`. Never a statement about how the visitor or the student feels | unknown: `neutral` |
| `intensity` | 0 to 1 | clamped; no number: 0.4 |
| `attack_ms`, `hold_ms`, `release_ms` | how long it comes, stays and goes | clamped to 60–1500, 0–8000, 80–3000; no number: 200, 300, 400 |
| `clock` | `input`: the sound of the person who is listened to. `output`: the sound of the avatar that is really heard | unknown: dropped |
| `offset_samples`, `sample_rate` | when it begins, counted on that clock. `input`: from the start of the line. `output`: from the first sample of **this answer** | no number: dropped; else clamped (rate 8000–48000) |
| `expires_ms` | so long after that moment it is still good | clamped to 100–5000; no number: 1200 |
| `confidence` | 0 to 1 | clamped; no number: 0.5 |
| `source` | `words`, `pause`, `opt_in_sign`, `lesson`, `answer_text` | unknown: `words` |

Listening and thinking run on `input`, speaking on `output`. The other way round: dropped. Fields that nobody knows are ignored.
No words, no name, no sound and no picture is in it.

## The rules for whoever shows it

1. The time of arrival does not count, only the clock. Too early: it waits. Later than `expires_ms`: dropped.
2. The same one twice (turn, clause, phase, reaction): shown once. In the wrong order: sorted by their time.
3. A turn that is cancelled takes everything of it along, also what comes after the cancelling. A newer turn ends what still waits of an older one.
4. One large movement at a time (`nod`, `double_nod`, `head_tilt`, `brief_surprise`).
5. `still` is always allowed. In doubt: `still`.

## What fits when

| What was said | Fits | Never |
|---|---|---|
| good news | smile, brows, nod | concern, firm |
| thanks, hello, goodbye | small smile, nod | concern, firm, surprise |
| bad news, a trouble, both together | concern, slow lids, one nod | smile, surprise, double nod |
| a trouble that is denied ("no problem") or only thought of ("what if it breaks?") | nod, slow lids | concern, surprise |
| something unexpected | surprise, brows | concern, firm |
| a question | nod, head to the side, brows | smile, concern |
| half a sentence | small nod, or nothing: he waits | everything large |
| a story | nods, slow lids, brows | concern, firm |
| "I don't agree" | nod, slow lids, head to the side | smile, double nod |
| an insult | firm, still | smile, nod |
| silence | slow lids, still | nod, smile |
| the same news again | nod, slow lids | the same large reaction again |

The turns after bad news are calmer: no smile for "thank you" two seconds after a death.

All of it as cases that a program reads: [reactions/cases.json](reactions/cases.json), `cases` (listening), `spoken` (while he speaks), `messages` (what becomes of a right or wrong message).
Every test on both sides reads this file.

## In a call of Jarvis or Nancy

Switch it on: `UAV_REACTIONS=1` in the environment of the website's server (`backend/`). Off again: take it away and start the server anew. Nothing is saved, so nothing has to be undone.

1. **The line.** The server's first message (`ready`) gets one more field: `"reactions": {"v": 1, "session_id": "..."}`. A page that can show them answers `{"type": "reactions", "v": 1}`, and only then the server sends messages `{"type": "reaction", ...}`. A page from before reads over the field, answers nothing and gets every byte as before, words and sound.
2. **He listens** (`backend/uav_backend/reactions.py`). Fixed rules on the words, the same ones that already tell glad from serious (`mood.py`, `patience.py`, `safety.py`), and on the last lines. Chance with a seed only chooses between what fits. At least 1.6 s of rest between two small ones; news breaks the rest. The same way never twice in a row, a single nod at most twice. His camera counts only after his yes (`seeing.py`), and only for two things: a smile and a nod are answered, seldom, and never after serious words.
3. **He speaks.** At most one reaction in 3.5 s, at the sample where the sentence or its second half really begins. It is seen where only his voice is heard (the still picture). Over the live picture nothing is drawn: there the model makes the whole face.
4. **The page** (`frontend/src/session/reactions.ts`, `frontend/src/visit/alive.ts`). It keeps the two clocks, drops what is late, double or cancelled, and lets each reaction come, stay and go. By itself it now only nods or closes the eyes slowly, and only if nothing came of the words within 0.6 s; the smile and the brows come from the words alone.
5. **The voice.** The same manner changes how the same voice says a sentence: after bad news 6 % slower, 0.12 s more breath, 1 dB softer; glad 3 % faster, half a dB louder. Never beyond 0.92 to 1.06 in pace, 0.3 s, and −2 to +1 dB. The pace stands in the name of every sentence that is kept. Where a card lies ready only at the usual pace, that one is said: nobody waits for a nuance. The speech program on a rented card takes the pace only if it says `"paces": true`; the one of today does not, and goes on as before.
6. **The face server** (`benchmark/flashhead/pod/fh_stream_server.py`). A listening clip may say in its `index.json` for what it is made: `"fits": ["warm_smile"]`. Then the server says `"can_react": true`, gets the letter `R` with the reaction, and takes that clip next, when the clip before has ended and it is not too late. Clips are never cut. A long clip before it therefore often makes it too late: such clips should be short. **There are no marked clips yet**, so today this does nothing.

### A voice with more feeling: only the way for it

`VOICE_EITAN=expressive:stand-in` puts a tone in the place of the voice, to try the way through a call (`backend/uav_backend/expressive.py`). It speaks the same JSON lines as `trainer/steps/voice_program.py`, which runs VoxCPM2. One voice says a whole answer: if one of its sentences is not made within 1.2 s, the usual voice says all of it. `expressive:voxcpm2` is refused with a line in the log: a model in a call needs the owner's yes first. It lies on the desktop already (5.0 GB, Apache 2.0, [VOICE_CANDIDATES.md](VOICE_CANDIDATES.md)) and takes about 5.5 GB of the graphics card while it works.

## What is known, and what is not

`python docs/reactions/measure.py` plays five made-up calls of ten minutes, off and on, through the rules and through the class that moves the picture. 2 January 2027:

| | off | on |
|---|---|---|
| reactions in a minute of listening | 16.5 | 9.0 |
| reactions after a line that fit it | 57 % (257 of 451) | 100 % (235 of 236) |
| reactions after a line that never fit it | 24 % (106 of 451) | 0 % (0 of 236) |
| lines with a reaction before the answer | 99 % (214 of 217) | 87 % (188 of 217) |
| smiles at bad news, a trouble or soon after | 20 % (16 of 81) | 0 % (0 of 81) |
| longest stillness while he listens | 3.6 s | 3.6 s |
| the same reaction three times in a row | 3 | 1 |

Read it with care: the lines are those of `cases.json`, and the rules were written for these lines. So the table says that rules and picture do together what the table above asks for. It does **not** say that the rules understand every sentence of a real caller. Words that no rule knows give a small nod or nothing.

- **Proven by tests:** the message and its clocks, all cases with 40 seeds each, late, double, cancelled, two calls at once; off and an old page byte for byte; the movement of the face number for number as before when it is off.
- **Only the way, with a stand-in:** the marked listening clips, the pace at a rented speech program, the voice with more feeling.
- **Judged by no human:** whether it looks and sounds like somebody who listens. No real call was made with it.

## Needs a yes

Nothing here is started, rented or loaded. Each of these waits for the owner:

1. **VoxCPM2 as the voice of a call** (`expressive:voxcpm2`): on the desktop already, 5.0 GB, Apache 2.0, about 5.5 GB of the graphics card while it works. Why: it can be told the manner of a sentence in words, Kokoro cannot.
2. **Short listening clips made for a reaction** (two to three seconds each, marked with `"fits"`), for the live face: they have to be made with FlashHead on a graphics card.
3. **A call that a human judges**, switch off against switch on, with the same words.
