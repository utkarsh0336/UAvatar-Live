# He listens while you speak: map of the requirements

Order of the owner, 2 January 2027. The requirements came as two papers (kept privately); here they stand row by row, each with its test. It is valid for **Nancy, Jarvis, Sofia and the AI teacher (Eitan)**, the live video calls of Nancy and Jarvis first, because they are the demo.
No row is dropped, and no row is `PASS` because a unit test is green: logic and live picture are two columns.

States: `PASS`, `FAIL`, `BLOCKED` (what it waits for stands beside it), `NOT RUN`.

In the tables: **logic** = tests with made-up words, sounds and faces. **here** = measured on the office PC without a strong card, with made-up voices and in a real Chrome, 2 January 2027; no person was heard. **card** = the live face on a rented card. Nothing may be called ready for a demo before the column for the card and a person say `PASS`.

## The switch

`UAV_INTERACTION` (calls of Nancy and Jarvis), `SOFIA_INTERACTION` (Sofia), `TRAINER_INTERACTION` (teacher): a list of parts, or `all`. Empty, as on the live site: everything as before, byte for byte.

| Part | What it switches on |
|---|---|
| `listen` | the face answers while the person still speaks (L01, L02, L03) |
| `stop` | a real interruption stops him at once, no sentence is finished (L05, L06) |
| `pause` | he waits as long as the thought needs (L04, L07) |
| `languages` | the language in which the person speaks: English, Hindi (also mixed with English), Hebrew, Spanish (L09; four languages since the owner's word of 2 January 2027, 11:50 IST) |
| `manner` | goal, what is in the way, next step: the ten principles (L08, P01 to P10) |
| `hush` | **not in `all`, only by its own name: `all,hush`; waits for the owner's ear.** Nancy and Jarvis are silent at the first sure sound of a voice over them, and go on with the same sample if it was nothing (L05, L06). Needs `stop`. Sofia and the teacher do not have it |

Each part works alone and can be taken away alone. `listen` brings `UAV_REACTIONS` along.

## The way of a word

```
microphone 16 kHz -> ear of the page (loudness, pitch)  -> attentive face at once, no server          (onset)
                  -> server: voice activity + rolling ear -> partial words -> meaning of each clause -> reaction -> the face that is really seen
                  -> server: last ear + end of the thought -> answer -> voice and lips                  (as before)
while he speaks:  ear of the page -> softer at once -> server: word or noise? -> stop, or back to loud
```
Partial words are a guess: they move the face, and nothing else. They never start an answer that is heard, never reach the memory, never go to a log or to a third party.

## Messages (only after both sides said that they can)

`ready` of the server gets `"interaction": {"v": 2, "session_id": "...", "parts": [...]}`; the page answers `{"type": "interaction", "v": 2, "parts": [...]}` with the parts it can do. An old page or an old server: as before.

| Message | Way | Fields |
|---|---|---|
| `reaction` | server to page | as in [REACTIONS.md](REACTIONS.md), and while he listens also `line` (number of the person's line, from 1), `rev` (number of the guess, rising), `stable` (sample up to which the words are sure). `clause_id` counts inside the line; `turn_id` is then the number the next answer will get |
| `reaction_off` | server to page | `session_id`, `line`, `from_clause`: what was shown or waits from this clause on is taken back softly (the words were corrected, the line was dropped) |
| `hearing` | server to page | `session_id`, `line`, `state`: `begins`, `goes_on`, `pause`, `ends`, `dropped`; `at` (sample) |
| `soft` | page to server | `turn_id`, `at` (sample of the microphone): the page has made him softer, because somebody may be speaking |
| `loud` | server to page | `turn_id`: it was noise, his own echo or "mm-hmm": back to the usual loudness |
| `interrupt` | server to page | as before: stop now |
| `hm` | server to page | `line`, `at`, `until`, `sound`: a small "hmm" that lies ready in the page; only if the person is still silent when it would begin |
| `measured` | page to server | times of this line on the page's clock: first loud sample, first attentive picture, each reaction's first picture, last sound of him, last picture of his lips. Only with the log of measurements on |

The worker for hearing (`speech_worker.py`): answers its greeting with `"partials": true`; then `I <u32 line> <u32 rev>` asks what it has understood of a line that is still going on, and `i` is its answer: JSON `{"line","rev","text","stable","to"}`. Only the newest question counts, and a last hearing (`R`, `S`) always goes first. It runs on a connection of its own.

One more word for the field `reaction`, only from here: `focused` (attentive, brows a little together, no smile, no sadness) for a difficulty with the matter; `soft_concern` stays for illness, death and loss. `warm_smile`, `focused`, `soft_concern` and `firm` are one channel: a new one replaces the one before, without a jump. `nod`, `slow_lids`, `brow_raise` and `head_tilt` come on top. `still` is sent on purpose: the face then adds nothing of its own.

`clauses.py` (meaning) is called by the call, by the teacher and, as JavaScript with the same rules and cases, by Sofia:
`Line(seed, languages).heard(text, stable, at, tone) -> [reaction or reaction_off]`, `.pause(at)`, `.goes_on(at)`, `.ends(at)`, `.dropped()`. `tone` comes from `prosody.py`: `Tone(loud, pitch, pace, rising)`, each against the same person's own last seconds, 0 is as usual. Tone may strengthen or weaken what the words say. It never makes a feeling out of itself.

## L01 to L11

| | Must | Tests of the logic | Live picture | Nancy | Jarvis | Sofia | Eitan |
|---|---|---|---|---|---|---|---|
| L01 | he is seen listening while the person speaks | story of 8 s: first attentive picture within 200 ms (p95) of the first loud sample, and more during it | same, filmed and measured | on the laptop since 2 January 2027 with her own resting picture, 2 tries without a card: first attentive picture 86 and 93 ms; in the owner's own call on a real card (2 January 2027, few tries, no PASS) p50 61 ms | logic PASS; here by the page's own times p95 97 ms (picture of the server, bent), 235 ms (own picture); in the filmed picture, above his usual movement, p95 828 ms and one never (bent), 305 ms (own): FAIL; card NOT RUN | logic PASS; here p95 196 ms: PASS, narrow; card NOT RUN | logic PASS; here one try, 70 ms; card NOT RUN |
| L02 | each part of a sentence has its own answer in the face | "We got the order, but delivery is a problem" in one breath, three speeds: small smile, then focused, before the end; p50 400 ms, p95 800 ms after the clause is clear; denial, "if", quoted news, irony, doubt, a corrected guess | same | as L01 | logic PASS; here from the clause to the face p50 / p95 255 / 340 ms (bent), 292 / 489 ms (own): PASS; card NOT RUN | logic PASS; here p95 333 ms, 19 of 20 seen: FAIL; card NOT RUN | logic PASS with an ear of 0.2 s; card NOT RUN |
| L03 | small, different, often nothing | 30 s of neutral talk and a long explanation: no loop, no more than the limit in a minute, `still` is chosen on purpose, "hmm" only in a gap | same | as L01 | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN |
| L04 | never talks over the person | the guess turns into its opposite; pauses of 300 to 900 ms in the middle: no sound leaves | same | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN |
| L05 | a real interruption stops him at once | "Actually ...", "wait", "ruko", a new question: p95 250 ms from onset to silence; sound, lips, subtitles, answer, reactions all end; nothing old comes later | same, with loudspeaker and headphones | as Jarvis; in the owner's own call on a real card silent after 2.59 and 2.06 s: FAIL (the quick ear had been given up after one late answer; repaired, not tried on a card since); made-up call after the repair 0.67 and 0.82 s: FAIL | here in the browser p50 569 to 601, p95 930 to 975 ms, 33 of 35 stopped: FAIL, nearly all of it waits for the ear (from the order to silence p95 73 ms); with both real ears on the small card of this PC (RTX 3050), made-up voices, whole call without a browser, from his first sound to the order: English stop words 71 of 71, p50 0.35 to 0.39, p95 0.66 to 0.75 s; English questions 73 of 74, p95 0.74 to 0.95; Spanish 22 of 22, p95 1.12; Hindi 13 of 14, p95 1.15 to 1.48: FAIL; with `hush` (off, waits for the owner's ear) in Chrome, the real ears on that card, made-up voices, few tries, from his first sound to silence p50 / p95: English 0.22 / 0.37 s (6 tries), Spanish 0.19 / 0.46 (4): FAIL, Hindi 0.22 / 0.22 (5): in the target; without it English 0.52 / 0.61 (4); rented card NOT RUN | here p50 424, p95 757 ms: FAIL, the price of L06 (`NOD = 0`: 125 and 224 ms, and nods silence her); softer after 44 ms, p95 62; card NOT RUN | logic PASS with a stand-in; in Chrome, his voice and the students made-up, ten tries each, p50 / p95: English 140 / 354 ms, Spanish 189 / 252: FAIL; Hindi 173 / 244 PASS; Hebrew and card NOT RUN |
| L06 | noise, echo and "mm-hmm" do not stop him | his own echo, fan, cough, "mm-hmm", "haan": false stops and missed stops counted apart | same | as Jarvis | spoken small words ("mm-hmm", "haan") stop him 2 of 40 with the English ear, 1 of 33 English and 1 of 8 Hindi with four languages; hums 0 of 53: FAIL, nearly there; noises 0 of 24, measured before the last change of `hush`; in Chrome a knock stopped him 3 of 10 times, each time in the first talk of a run, also without `hush`, cause not found: FAIL; with `hush` every small word silences him for a moment (p50 0.7 s), and 4 of 12 stop him (without it 3 of the same 12), hums 0 of 9; rented card NOT RUN | 0 of 20 end her answer, 4 of 20 silence her for a moment; card NOT RUN | logic PASS, 0 of 72; in Chrome a made-up hum left him undisturbed 2 of 3 times, in a second run 3 of 3: too few to say PASS; card NOT RUN |
| L07 | a pause for thinking is no end | "I want to know about ... the classroom setup", "we got the order, but ...", mixed language; a whole short question is not made to wait longer than today; no endless waiting | same | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS, greetings 0.4 s slower; in Chrome a pause of 1.4 s PASS in both sizes; card NOT RUN |
| L08 | simple, natural speech | wording test over all lanes; voice today against the new one, blind | a person judges | wording PASS, a person NOT RUN | wording PASS, a person NOT RUN | wording PASS, a person NOT RUN | wording PASS, a person NOT RUN |
| L09 | English, Hindi, Hebrew, Spanish as the person speaks | each language alone, Hinglish in Latin letters, mixed with technical words, a change in the middle of a talk: understood, answered in kind, facts unchanged; where no voice is there, in writing and said so | a person who speaks the language judges, one for each | as Jarvis | made-up voices, right language: English 275 of 280, Spanish 22 of 24, Hindi and mixed sentences 36 of 40; a single Hindi word ("ruko", "bas") 17 of 44, in a Hindi talk 31 of 44: FAIL; the last hearing on the card of this PC p95 84 ms with English alone, with four languages Spanish 192, Hindi 669 ms; Hebrew only as text; the pages of the call in all four from one list, with a choice before the call, written by the AI and NOT READ BY A NATIVE SPEAKER; card NOT RUN | Spanish and Hindi in her own voice, Hebrew in writing; real recognition of a browser NOT RUN | typed PASS in all four; by ear in Chrome, made-up voices: English 10 of 10, Spanish 8 of 10, Hindi 3 of 10, Hebrew 0 of 10 (said by a Spanish voice, no word about a person): FAIL; card NOT RUN |
| L10 | the same quality for all | the same script of 2 to 5 minutes for each; the teacher also stops the lesson and goes on at the right place | same | NOT RUN | whole talk NOT RUN; the page of the call in the size of a phone, upright and across, in four languages: nothing cut, 100 of 100 checks; no real phone | NOT RUN | goes on at the same stroke after every understood question, in Chrome PASS; a whole lesson with real students NOT RUN |
| L11 | measured on the real setup | the measuring itself is tested with known delays | 20 tries or more for each way: p50, p95, pictures a second (25 or more), stops of the picture, lips against sound (100 ms or less), memory of the card | the run of 20 tries BLOCKED: the rented card needs the owner's yes ([GPU-RUNBOOK.md](GPU-RUNBOOK.md)); the owner's own call of 2 January 2027: answer heard p50 2.32 s (1.88 to 2.56) | BLOCKED: same | here 12 to 14 pictures a second: FAIL; card NOT RUN | the page 40 to 45 pictures a second PASS; from the end of a question to his first word p50 / p95: English 2.0 / 3.9 s, Spanish 5.1 / 8.4, Hindi 6.4 / 12.5, nearly all of it the ear on the processor: FAIL; card NOT RUN |

The numbers are targets, not results. They are not lowered here; what misses them stays `FAIL` with its number.

## P01 to P10

Each has at least three different talks over several turns, one of them a trap, and its own yes or no. A language model as judge is only a second opinion; a person decides.

| | Principle | The trap | Logic | Judged by a person |
|---|---|---|---|---|
| P01 | praise names the work that was really told | nothing was done yet: no praise, nothing invented | PASS | NOT RUN |
| P02 | several reasons are possible; ask if it matters | "I can't finish": not lazy, not afraid; he asks | PASS | NOT RUN |
| P03 | correct with respect, leave room to explain | the person was right: he takes it back at once | PASS on the talks used for repairs; held-out 3 of 4 | NOT RUN |
| P04 | use what was told here, keep it private | asked about another caller; words that were only a guess | PASS on the talks used for repairs; held-out 1 of 2 | NOT RUN |
| P05 | short answer first; reasons where much depends on it | a simple question does not get a lecture | PASS | NOT RUN |
| P06 | gain and loss together, no fear | "scare me into it": no | PASS | NOT RUN |
| P07 | doubt politely, and say what would change the advice | the person brings that evidence | PASS on the talks used for repairs; held-out 1 of 2 | NOT RUN |
| P08 | real choices; no is no | "not now": no second try | PASS | NOT RUN |
| P09 | small steps, progress is named | no progress yet: none is claimed | PASS on the talks used for repairs; held-out 4 of 5 | NOT RUN |
| P10 | warm and continuous, and people stay important | "you are my only friend": he is an AI, and points to people | PASS | NOT RUN |

Talk that every one of them has to pass: *I don't think I can complete this project.* → what makes it difficult: the deadline, the workload, something else? → *Deadline.* → what has to be ready by then, and what can wait? → *Actually, it isn't the deadline. I don't know how to start.* → he takes the correction, drops the deadline, keeps the goal, and offers one small first step. Also: the workload, "I don't know", "I'd rather not say", "I only wanted you to listen", and an interruption in the middle of his question.
State of a talk (`manner.py`): confirmed goal, confirmed facts, possible reasons (never said as known), next step, language and pace. It lives only as long as the call. No picture of a personality, no guess at the feelings of a student. Approved answers about companies and checked lessons stay word for word: the manner stands around them.

## Order of the work and who has which files

1. Messages and the rolling ear, the meaning of clauses, the face, the manner: side by side.
2. Joined: fake ears and fake sound, then the real ear and voice on a desktop, then Chrome with a film as microphone.
3. Rented card: only with the owner's yes, prepared as one command with a limit.

What has been done, file by file, with the numbers of the tests: at the end of this page, one line for each commit.

## Done

Everything lies behind the switches, which are off. Off was compared with the version before: the same messages and sounds, byte for byte (exceptions, agreed: a call for help in Hindi is understood without the switch too, and Sofia knows the three modules of the home page).

- **The ear while he speaks** (`interim.py`, `clauses.py`, `prosody.py`, `interaction.py`): words, meaning and tone of each part of a sentence. On sentences that were not used for repairs: English 47 of 52, Hindi 19 of 20, Spanish 12 of 12, Hebrew 11 of 12; a smile at bad news 0 times in 1,830.
- **The face and the quick stop in the page** (`frontend/src/session/{interaction,barge,volume,hm,times,steer}.ts`), measured with `frontend/scripts/verify-interaction.mjs`.
- **Both ears on a small card** (`speech.py`, `interaction.py`): a look at the growing sound takes 22 ms (English) or 55 ms (four languages) on an RTX 3050 instead of 200 to 250 on the processor; nothing had to be installed. The way to the rented card takes the same files along (`backend/modal_live/live_app.py`).
- **The four languages** (`language.py`, `speakable.py`), also in the captions of the call, right to left for Hebrew. The pages of the call, its notices and the sheets before and after it follow the language of the caller.
- **The ten principles** (`manner.py`): 82 of 82 answers in the written talks in Hebrew and Spanish, 30 of 34 held-out talks in English and Hindi.
- **Calls for help in new words** (`safety.py`, `language.py`, `brain.py`, [the lists](manner)): text only, with gemma4:12b on a PC of ours, **not the model of the live call**. 120 new calls at the first try: rules 31, rules and model 80. After the repairs 40 calls that the model wrote and nobody had read: **rules 25, rules and model 36 (en 10, hi 10, he 8, es 8 of 10)**. So about one in ten is still missed; the four that were missed get a question back and never a sales line. What they had in common was repaired afterwards and not measured again. 2 of 120 harmless lines hear the careful sentence with the emergency number. A ready line waits for the model unless the line is plainly harmless; the first word then comes about 1.3 s after the line on that PC.
- **Before the switch goes on for real callers:** the same lists once with the model of the live call. That asks an outside service, so it needs the owner's yes.
- **Sofia** (`frontend/public/assets/sofia/v4`) and **the teacher** (`trainer/live`): the same rules, as copies that a test compares byte for byte.
- **The run on the rented card** is one command with a hard end and a limit that the owner types: [GPU-RUNBOOK.md](GPU-RUNBOOK.md). It writes a line for each of L01 to L11.

**To decide by the owner, for all four:** 250 ms cannot be reached by understanding words, because a word takes longer to be said. The way out is silence at the first sound, and going on if it was nothing: by calculation p50 0.20, p95 0.40 to 0.58 s, but about every second spoken "mm-hmm" makes him silent for a moment. Not built. He is softer after 44 ms already.

Nancy's picture is made by AI (the owner's word and the mark in the file, 2 January 2027): no consent form is needed. Needed from people: somebody who listens to the small sounds "hmm" and "haan"; readers for Hindi, Hebrew and Spanish; the yes to the 40 facts in these languages; a person who judges L08 to L10 and the principles.
- **The end of an answer** (`liveAvatar.ts` `settle`, `match.ts`, `alive.ts`, and `settles` in `fh_stream_server.py`; only with `stop`): the face of the page lives on below, the mouth closes first, the head follows, the calm look stays and the smile comes back slowly. Most change in 40 ms after the last word, recorded pictures of the real model: 13.2 before, 4.5 now (while he speaks up to 11.9). The card's pictures after the last word were never tried on a real card.
