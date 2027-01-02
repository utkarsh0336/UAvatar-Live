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
| L01 | he is seen listening while the person speaks | story of 8 s: first attentive picture within 200 ms (p95) of the first loud sample, and more during it | same, filmed and measured | no face shown while listening: BLOCKED, her signed consent | logic PASS; here p95 181 ms (own picture), 1333 ms (picture of the server, bent): FAIL; card NOT RUN | logic PASS; here p95 196 ms: PASS, narrow; card NOT RUN | logic PASS; here one try, 70 ms; card NOT RUN |
| L02 | each part of a sentence has its own answer in the face | "We got the order, but delivery is a problem" in one breath, three speeds: small smile, then focused, before the end; p50 400 ms, p95 800 ms after the clause is clear; denial, "if", quoted news, irony, doubt, a corrected guess | same | as L01 | logic PASS; here from the clause to the face p50 302, p95 1280 ms: FAIL; card NOT RUN | logic PASS; here p95 333 ms, 19 of 20 seen: FAIL; card NOT RUN | logic PASS with an ear of 0.2 s; card NOT RUN |
| L03 | small, different, often nothing | 30 s of neutral talk and a long explanation: no loop, no more than the limit in a minute, `still` is chosen on purpose, "hmm" only in a gap | same | as L01 | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN |
| L04 | never talks over the person | the guess turns into its opposite; pauses of 300 to 900 ms in the middle: no sound leaves | same | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN |
| L05 | a real interruption stops him at once | "Actually ...", "wait", "ruko", a new question: p95 250 ms from onset to silence; sound, lips, subtitles, answer, reactions all end; nothing old comes later | same, with loudspeaker and headphones | as Jarvis | here p50 602 to 621, p95 923 to 1160 ms, 28 of 31 stopped: FAIL; with the real ears p50 0.25, p95 0.74 s: FAIL; card NOT RUN | here p50 424, p95 757 ms: FAIL, the price of L06 (`NOD = 0`: 125 and 224 ms, and nods silence her); softer after 44 ms, p95 62; card NOT RUN | logic PASS, p95 200 ms with a stand-in; here one try, 180 ms; card NOT RUN |
| L06 | noise, echo and "mm-hmm" do not stop him | his own echo, fan, cough, "mm-hmm", "haan": false stops and missed stops counted apart | same | as Jarvis | noises 0 of 24; spoken hums 5 of 32 stop him, all of one made-up voice: FAIL; card NOT RUN | 0 of 20 end her answer, 4 of 20 silence her for a moment; card NOT RUN | logic PASS, 0 of 72; card NOT RUN |
| L07 | a pause for thinking is no end | "I want to know about ... the classroom setup", "we got the order, but ...", mixed language; a whole short question is not made to wait longer than today; no endless waiting | same | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS; card NOT RUN | logic PASS, greetings 0.4 s slower; card NOT RUN |
| L08 | simple, natural speech | wording test over all lanes; voice today against the new one, blind | a person judges | wording PASS, a person NOT RUN | wording PASS, a person NOT RUN | wording PASS, a person NOT RUN | wording PASS, a person NOT RUN |
| L09 | English, Hindi, Hebrew, Spanish as the person speaks | each language alone, Hinglish in Latin letters, mixed with technical words, a change in the middle of a talk: understood, answered in kind, facts unchanged; where no voice is there, in writing and said so | a person who speaks the language judges, one for each | as Jarvis | made-up voices: English 5 of 5, Spanish 13 of 14, Hindi and mixed 36 of 40 in the right language; the Hindi ear needs 2.3 s: FAIL; Hebrew only as text; card NOT RUN | Spanish and Hindi in her own voice, Hebrew in writing; real recognition of a browser NOT RUN | text PASS; by ear about 5 s a sentence: FAIL; card NOT RUN |
| L10 | the same quality for all | the same script of 2 to 5 minutes for each; the teacher also stops the lesson and goes on at the right place | same | NOT RUN | NOT RUN | NOT RUN | goes on at the same place, 5 of 5 page tests; whole talk NOT RUN |
| L11 | measured on the real setup | the measuring itself is tested with known delays | 20 tries or more for each way: p50, p95, pictures a second (25 or more), stops of the picture, lips against sound (100 ms or less), memory of the card | BLOCKED: the rented card needs the owner's yes ([GPU-RUNBOOK.md](GPU-RUNBOOK.md)) | BLOCKED: same | here 12 to 14 pictures a second: FAIL; card NOT RUN | here 14.9 pictures a second: FAIL; BLOCKED: same |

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
- **The four languages** (`language.py`, `speakable.py`), also in the captions of the call, right to left for Hebrew. Notices and the sheets before and after a call are still English.
- **The ten principles** (`manner.py`): 82 of 82 answers in the written talks in Hebrew and Spanish, 30 of 34 held-out talks in English and Hindi. **Calls for help in words that nobody had thought of: 14 of 40 found at the first try.** The sentences are known now, new ones will be missed again; the second net, the language model, has to be tried before anything goes live.
- **Sofia** (`frontend/public/assets/sofia/v4`) and **the teacher** (`trainer/live`): the same rules, as copies that a test compares byte for byte.
- **The run on the rented card** is one command with a hard end and a limit that the owner types: [GPU-RUNBOOK.md](GPU-RUNBOOK.md). It writes a line for each of L01 to L11.

Needed from people: a yes to bend Nancy's picture and her signed consent; somebody who listens to the small sounds "hmm" and "haan"; readers for Hindi, Hebrew and Spanish; the yes to the 40 facts in these languages; a person who judges L08 to L10 and the principles.
