# A call as if a person sat there

Work of 30 December 2026 on the desktop, branch `real-call`. Order of the owner: Jarvis and Nancy shall look, hear, think and talk like a person. On 31 December 2026, after calls of their own on the laptop's page with the real live face, the owner gave the word to put it live; what then went to the server stands in the [log of that day](../worklog/2026-12-31.md).

No rented GPU ran for this. Where the live face is needed, two stand-ins take its place: a made-up face server (coloured pictures, right times) and recorded pictures that the real model FlashHead Pro drew slowly on this PC's RTX 3050 (right pictures, only for the sentences that were recorded, only Jarvis).

## What changed

| | Before | Now | How it was measured |
|---|---|---|---|
| Nod after the caller's pause | by itself every 8 to 16 s, Jarvis only | 0.07 to 0.17 s after the pause is noticed, all 8 pauses answered, Jarvis and Nancy | page check with made-up speech |
| Face for the mood of his words | none | glad after thanks and hello, serious after a trouble, by rules | 1,688 private card questions and lists in the tests |
| Blinks | even | 12 to 14 a minute, uneven gaps | 10 simulated minutes |
| Speaks into a pause for thought | 14 of 24 new lines, 11 of 32 with real pauses | 4 of 24, 2 of 32 | the real ear, computer voices |
| Stops at "stop", "wait", "no" | median 0.44 s, 28 of 96 within 0.3 s | 0.25 s, 64 of 96; no false stop | the real ear, computer voices |
| The quick ear knows "stop", "wait", "hold on" | 33 of 56 | 38 of 56; of 284 other short words and noises only "weight" was taken for "wait" | four computer voices |
| Silent after "Wait." in the filmed call | 0.4 s after the word | with the end of the word | whole filmed calls; in some films in between 0.8 s, because the quick look waited behind a usual one (518 ms, now 176 ms) |
| Card answers in the last filmed call, from the caller's last sound to his first | 1.90 to 2.29 s | 1.75 to 1.77 s | whole filmed calls, quiet PC; line and drawing included |
| "I am sorry to hear that" in the same films, pause in the caller's line | 2.80 s | 2.54 s | the same |
| Between the live face and the listening one | a cut in one picture, eyes suddenly shut | his picture is bent from one pose into the other in 0.26 s, one outline all the way | pictures of the film, 30 a second |
| Card answer in a video call, line 100 ms | 2.1 s | 1.8 s; 0.95 s with kept first pictures (off, never tried with the real model) | made-up face server |
| Card answer said for the first time, line 100 ms | 3.2 s | 2.5 s | the same |
| Open answer, line 100 ms | 4.1 s | 3.4 s | the same, stand-in for the language model |
| Picture of the live face | jagged folds and jaw, green in the teeth | smooth, green nearly gone, sharper (655 to 719 against 584 to 593; the photo has 759) | 3 recorded sentences |

**The targets of 1.5 s (card) and 2.5 s (open question) are not reached.** The largest part is the face itself: the first 28 pictures need about 1.01 s on the rented card; the ear needs about 0.35 s, and the line comes on top.

## Three judges who did not know which film is older

The same call was filmed before and after: made-up caller, real ear, real voice, the real cards, recorded pictures of the live face. Three separate judges got both films without names and in mixed order. **All three took the new one**, in listening, thinking, changes, sound and page; speaking was nearly equal. What they found in the new film:

| Fault | Now |
|---|---|
| Two faces for 0.16 s when he was stopped, weaker at the end of other answers | repaired: bent, not faded |
| "Wait." heard, but he spoke on for 1.2 s | repaired: silent with the end of the word |
| Stands frozen for 0.6 s before he speaks | repaired: he listens and thinks until about 0.3 s before the first picture |
| Thinking, listening, thinking in the status line | repaired |
| A smile just before and in "I am sorry to hear that" | repaired, see "The serious picture" |
| His face is sharper while he speaks than while he listens | both are brought to the detail of the photo at the size of the screen; detail (variance of the Laplacian) listening / speaking, before and now: eyes and nose 272 / 645 and 488 / 615, hair 554 / 1407 and 1127 / 1474, cheeks and mouth 180 / 466 and 301 / 405 |
| The mouth begins about 0.2 s after the sound (0.35 s before) | the first six pictures are mixed with the listening face; not mixed where both lie the same |

## The serious picture

The face model begins every sentence from the portrait, and the portrait smiles, so "I am sorry to hear that" began with a grin. Now the server may have a second picture, `portrait_serious.png` beside the portrait (private folder, made from the listening face at 65 per cent of the serious look), and begins from it when the caller's words are serious. Without the file nothing changes; Nancy has none.

| Sentence "I am sorry ...", offline on the desktop's card | From the portrait | From the serious picture |
|---|---|---|
| Mouth corners up in the first second | 0.053 | 0.017 |
| The same over the whole sentence | 0.089 | 0.045 |
| Eyes shut in 12 s | 4 times, longest 0.12 s | 8 times, longest 0.28 s |

He blinks more than before, and the forehead is up to 5 grey levels darker. Not tried: the change between the two pictures inside the running model on a rented card (by calculation 1.2 MB and one more encoding at the start).

## A second look at the code

A separate reviewer read the whole branch before it goes anywhere. Nothing in it starts or keeps a rented GPU, no key, number or private file is in it. Six faults were found, all repaired with tests:

| Fault | Now |
|---|---|
| "I have trouble breathing" was sent to the company's telephone number | the emergency sentence; for other troubles of the body: the medical staff |
| "Bye, my wife is bleeding" got a goodbye | the medical staff |
| "Pardon, are you a human?" repeated the last answer | "I am an AI avatar" |
| An answer that he spoke over before its first sound counted as given | it is given again in full, with the telephone number |
| The name of the caller stood in the history for the language model | taken out |
| "Sorry?" over the welcome could cut it before the words "AI avatar" | the welcome is never cut by the quick ear |

Found by a test that failed 1 time in 8, and also in the code of the live site: when the line to the face server breaks and a sending thread sees it first, the page never heard that the video is gone. Now it is told once, from whichever thread sees it first (16 of 16).

Also: a line said just before the caller hangs up starts no answer any more, and three threads cannot end a call by reading the same field.

## Phones and slow computers

Chrome in the size of a phone, a made-up caller, recorded pictures of the live face for Jarvis; not a real phone. Tool: `frontend/scripts/verify-devices.mjs`.

| | Seen |
|---|---|
| 390 x 844, both avatars | label, buttons and captions fit. The table of codes lay over the whole face; now it lies below the mouth with all its columns |
| 844 x 390, both avatars | the table hid its column of codes and showed one row; now it stands beside the face with all its columns |
| No WebGL, or the graphics card taken away and given back in the call | the photo stays, the call goes on, the listening face comes back |
| Processor four and six times slower | listening face 28 and 20 pictures a second while he speaks, lips 24 and 20 of 25, no hole in the sound. After this measurement a rule was added: on a slow computer the face draws less, at last the photo stands still (tested only in the unit test) |
| Five calls one after the other in one page | 0.3 MB more, no drawing, clock or sound left behind |

One crash of the browser (Nancy, 844 x 390) was seen once, not again; its cause is not known.

## Voices to choose from

The same 8 sentences, 6 voices for each avatar, on one page without names (private folder, `films/voices/index.html`). The owner chooses; nobody may tell the names before. How the choice comes into the call: the next section.

| Voice | Clips fully right (an ear program, all tries) | First sound | Work for a second of sound | Card memory | Licence, code and weights |
|---|---|---|---|---|---|
| Kokoro as before | 10 of 16 | 0.9 s | 0.24 s, processor | none | Apache-2.0 |
| Kokoro, a mix of two voices with pauses | 16 of 16 | 0.95 s | 0.24 s, processor | none | Apache-2.0 |
| VoxCPM2 | 42 of 44 | 0.17 s | 0.65 s | 5.5 GB | Apache-2.0 |
| Qwen3-TTS CustomVoice (two voices each) | 14 to 22 of 24 | 1.07 s | 3.2 s | 4.2 GB | Apache-2.0 |
| Chatterbox Turbo, only to compare | 46 of 48 | about 3 s, no streaming | 0.8 s | 3.7 GB | MIT, hidden watermark |

Measured on an RTX 3050. Qwen ran in its plain package, so this is not its limit; Chatterbox was timed once, under load. The page plays the best try, a call has only one. No voice is a copy of a real person.

Beside the face on one card (an estimate, not tried): the memory is enough, the computing time is doubtful, because the face alone uses about 95 per cent of an RTX PRO 6000 while he speaks. The safe way for VoxCPM2: the sentences of the cards are made beforehand (about 1.4 h for each avatar), only free sentences live. VoxCPM2 and Qwen say "Vein" in a product name as "Vine": write "Vane" for them in `brain.spoken`.

## Choose the voice

One line for each avatar in `backend/.env` (`VOICE_EITAN` is Jarvis, `VOICE_NANCY` is Nancy), then start the server again. Its first lines say who speaks with what. Empty: the voice as before, to the last sample.

The result text of the page has only letters, and they change from sentence to sentence. "Kaun sa kaun tha?" (or `key.json`) turns them into names. The name that was chosen most often is the voice:

| Name on the page | Setting | What happens |
|---|---|---|
| Kokoro, jaisa call mein pehle tha | empty, or `kokoro` | as before |
| Kokoro, sudhara hua | `kokoro-best` | two Kokoro voices as one, the pace after the kind of sentence, short pauses between sentences. Since 31 December 2026 made on the rented card when there is one, else on the processor |
| VoxCPM2 | `ready:voxcpm2` | sentences that were made beforehand, from `VOICE_READY_DIR/<avatar>/` (`index.json` and FLAC files, written by `benchmark/voices/ready_make.py`). Processor only |
| Qwen3-TTS, Chatterbox | none yet | their sentences would have to be made first, in the same form; then `ready:<the first word of "voice" in index.json>` |

**What is not there:** when one sentence of an answer is missing, the whole answer is said by kokoro-best, so two voices never speak in one answer. The same for every open answer of the language model, because nobody knows its sentences beforehand, and for the welcome with the caller's name. So with `ready:` a caller hears two voices in one call, in different answers. `ready:voxcpm2+kokoro` takes the voice as before for the rest.

**Ready now** (private folder, made on the desktop until 18:11 on 30 December): 270 of 1,662 sentences for each avatar: all 135 that belong to no card, the main cards of both companies, and the general, sterile and size cards of 23 of 40 SPM products. Missing: 17 SPM products, 13 of 14 UBOSS products and nearly all single codes (`missing.txt`). The rest needs about an hour and a quarter for each avatar on the desktop's card: `make.ps1` in that folder goes on where it stopped. Only programs have listened to them, no person.

**VoxCPM2 for free sentences too needs a graphics card.** It is not built into the call; the laptop cannot do it.

A wrong name or a missing folder does not stop the server: the log says "is NOT used" and why, and the avatar keeps the voice as before. New files in the folder count after the next start. The chosen voice is always made on the computer of the server, not on a rented card, whose worker has only the plain voices. All chosen voices are as loud as on the page (-20 LUFS); before, Jarvis was about 2 dB louder and Nancy about 1.5 dB softer.

First sound on this PC with other work beside it, middle of 8 sentences, best of 4 tries each, two rounds, voice as before against kokoro-best: Jarvis 0.54 against 0.63 s and 0.94 against 1.19 s, because this voice speaks more slowly; Nancy 0.55 against 0.54 s and 0.73 against 0.74 s. Sentences laid ready beside the call have no wait with either. From the folder: 2 to 8 ms, the worst 0.1 s. Not tried: the laptop, a real call with a person, the live face with these voices.

## How it works

- `frontend/src/visit/cues.ts`: the page hears the caller itself and tells the face: he speaks, he pauses, he is loud, what mood his words have.
- `alive.ts` decides what the face does, `facePainter.ts` draws it: a private file per avatar holds a few poses (made with LivePortrait from the photo), WebGL moves the photo between them. No file, no such face: then the photo moves as before. Tool: `benchmark/liveportrait/face_keys.py`.
- `patience.py`: by the words of a line, how long the caller may think. A whole question gets nothing extra, a line that stops in the air up to 2.4 s in all. In a line with several parts the last question decides. The silence is counted until he hears the answer, not until it is sent: with a live face that is 1.6 to 2 s later, measured in every call. If he goes on before he hears it, the answer is taken back and both parts are one question.
- `mood.py`: glad, serious or neutral. `brain.py`: complaint first heard, then the right team; small talk in changing words; the caller's name only for this call.
- `conversation.py`: after 0.13 s of silence the answer is prepared, and the live face begins to draw; it is thrown away when he goes on. The language model, whose requests are counted, is asked only after 0.3 s.
- `benchmark/flashhead/pod/fh_stream_server.py` and `speech_worker.py`: the server's side on the rented card. **Both files must go into the container together with the backend.**
- `Clear` instead of `Detail` for the model Pro: an even light sharpening and a limit for green.

## Private files (never in git)

`Documents/UAvatar-private/live-avatars/faces/<avatar>/`: `jarvis-face.bin`, `nancy-face.bin`. The page looks for them in `frontend/public/local-media/`. A build of the site copies that folder, so **`nancy-face.bin` goes to a server only with the owner's word for the live site** (the owner's word of 2 January 2027: her picture is made by AI, and the file says so itself, so no consent form is needed).

## Tools

- `node frontend/scripts/film-call.mjs <out.mp4> [Jarvis|Nancy]`: a whole call with a made-up caller, picture and sound, with the times in a table.
- `python -m tests.film_face_server <port> <folder>`: recorded pictures as a stand-in for the live face.
- `node frontend/scripts/measure-answer.mjs`: where the wait for an answer goes. `verify-listening.mjs`: the listening face.
- `benchmark/voices`: the same lines by several voices, on one page without names.

## Not tried

- Jarvis on the real card with the changes of 31 December (the voice made on the card, the way over Mumbai); Nancy was called with them. Times of single parts: the log of 31 December.
- A real person, microphone, room or phone; other browsers than Chrome.
- The language model at Groq (tests use a stand-in, because the free key has about 100 requests a day and the live site shares it).

## Known weak points

- After a statement (not a question) he waits up to 1.4 s, because people often go on.
- No short word such as "let me see" before a late answer in a video call: it would need its own pictures and cost as much time as it saves.
- "Jarvis, stop" takes about 1.1 s: the name comes first.
- When he is stopped in a serious sentence, the smile of the portrait is there for about 0.3 s: the portrait is the neutral face, and it smiles a little.
- At twice the screen size (2x) one recording of the live face is sharper than the photo (hair 1.20 to 1.36 times), and `verify-seams` fails there; at 1x it is within 0.96 to 1.20.
- A thin bright rim at the left of the hair of the listening face.
- At the start of the welcome a hole of 0.14 to 0.27 s in "Hello" in every film, old and new; not known whether it comes from the film tool.
- On a busy computer everything takes longer: with other work beside it the same film needed 3 to 12 s for an answer.
- A slight bend of the background beside Jarvis' hair when he turns; tiny specks in Nancy's lashes when her eyes are closed.
- The hands lie still. The live model draws only the face; false hands would look worse than still ones.
