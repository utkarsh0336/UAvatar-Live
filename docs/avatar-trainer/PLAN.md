# Avatar Trainer: the plan of the backend

25 December 2026, version 2. This file leads. `plan/Avatar_Trainer_plan.pdf` in the private folder shows the idea with pictures; where the two differ, this file is right (section 15). How to work: `RULES.md`. What to do when: `prompts/`.

## 1. What we build

A module inside UAvatar-Live. I upload photos of one person. The module makes an avatar that is trained to teach. In a video call it speaks, writes on a black smart board with a stylus, chooses its movements by itself, and answers students. A new lesson needs no new training.

What the avatar teaches comes from a knowledge base with its own plan. This module has one door for it (section 11). Until then the sample lesson and a language model on the PC stand in.

## 2. Decisions

- First avatar: Eitan, AI-made, 27 pictures ready. Full training: look, 80 movements, 16 facial expressions, voice, lips, writing, choice of movements. English first, Hebrew and Arabic later.
- Free first. Rented GPUs only for work that was tried out for 0 rupees before. Places: AMD Developer Cloud, Modal, RunPod. I choose after prompt 13.
- One device at a time, desktop or laptop. Code, plan and status are in git. Private results go to the other device as one zip.
- Only free models whose licence allows commercial use. No paid AI service, no hosted avatar service. No Kaggle: its terms allow only personal, non-commercial use.
- The teacher looks into the camera. No heads of children. Black smart board and stylus, no chalk.

## 3. The eight steps of an avatar

| Step | What happens | Check before the next step |
|---|---|---|
| 1 Upload | 1 to 27 photos, a name, words about the voice | sharp, one person, 1,024 pixels |
| 2 Check | missing sides, four voices; I look and listen: **first yes** | same face, right side, two hands at most |
| 3 Look | an add-on (LoRA) keeps face and clothes the same | face score 0.50 |
| 4 Movements | 80 clips from two pictures and one text each | same face, two hands, no jump |
| 5 Voice | an add-on on 10 minutes of the chosen voice | 95 % of the words understood |
| 6 Face, lips | 16 expressions; the lips follow any sentence live | lips within 0.1 seconds |
| 7 Teach | the sample lesson with its questions, live | 25 pictures a second, stylus on the line |
| 8 Publish | I watch the lesson and all clips: **second yes** | my yes |

More than one rented GPU may start only after the first yes.

## 4. The parts

```
pages (frontend/src/studio, teacher)
   |  calls, events, live socket
service (trainer/service)  ---  avatar folders + index
   |  plans jobs                      |
worker (trainer/jobs)  ----------  places (trainer/gpu)
   |  one job = one folder            practice, desktop, amd, modal, runpod
steps and checks (trainer/steps, trainer/checks)

live lesson (trainer/live): timeline, rules, session, speech, answers, face
   |  one door for contents: knowledge
```

| Folder | What it does |
|---|---|
| `trainer/data` | the lists of the kit: poses, movements, expressions, choice rules, sample lesson, voice text, checks, models, prices |
| `trainer/contract` | all calls, events and messages as pydantic models; `openapi.json` and examples are made from them |
| `trainer/service` | FastAPI and SQLite on 127.0.0.1:8788: avatars, photos, files, states, approvals, events |
| `trainer/jobs` | what is missing, in which order, who does it, what it costs |
| `trainer/gpu` | the places; the small server for a rented machine; the face server |
| `trainer/steps`, `trainer/checks` | the work of the eight steps and the checks, one file for each kind |
| `trainer/store.py` | the free models: size, licence, checksum, folder |
| `trainer/live` | the lesson while it runs |
| `trainer/tests` | tests without GPU and without internet |
| `frontend/src/studio` | the pages: without the switch the preview, with it those in `trainer/`; `api.ts` is their only way to the service |
| `frontend/src/teacher` | smart board, digital ink, player |

FastAPI instead of a hand-written server: uploads of many photos, videos that can be jumped through, live progress and the live socket come ready and tested, and pages and service share one description of the calls.

## 5. Calls and states

```
POST   /avatars                      name, person (ai or real), words about the voice, consent file
PATCH  /avatars/{id}                 new name, clothes, the short set of movements
DELETE /avatars/{id}                 with the typed name; everything goes
GET    /avatars   /avatars/{id}      state, eight steps, six parts, checks, costs, problem, files
POST   /avatars/{id}/photos          one or more photos, or one for a place, where it replaces what is there; answer: place and check of each
PATCH  /avatars/{id}/photos/{photo}  another place;  DELETE removes it
POST   /avatars/{id}/check           start step 2: place and limit in rupees
POST   /avatars/{id}/approve         first: with the chosen voice, after it "train" is allowed; second: publish
POST   /avatars/{id}/train           place, number of GPUs, limit in rupees
POST   /avatars/{id}/verdict         part, good or again, what is wrong, single items if I name them; "again" starts at once, or only marks for the next start
POST   /avatars/{id}/look            one picture or pose: good or again, what is wrong; only marks
POST   /avatars/{id}/stop            /go-on
GET    /avatars/{id}/events          progress while it happens (server-sent events)
GET    /avatars/{id}/files/{path}    with ranges
GET    /avatars/{id}/questions       what he could not answer: the list for the human teacher
POST   /avatars/{id}/export          /avatars/import
GET    /places                       price, ready or why not, estimate for this avatar
POST   /places/stop-all
GET    /leads                        films of a person that lead a movement; POST adds one: film and signed form
PATCH  /leads/{movement}             used or not;  DELETE removes it
WS     /avatars/{id}/live            section 10
```

States: `draft`, `checking`, `first_yes`, `training`, `second_yes`, `ready`; from any working state `stopped` (by me or by the limit) or `failed` (with a reason in plain words). `go-on` leads back to where it was.
At the first yes I judge pictures and voices. At the second yes the six parts: look, movements, facial expressions, voice, writing on the smart board, answering questions. "Again" leads back to checking or training, only for this part.

## 6. One avatar is one folder

`Documents/UAvatar-private/avatar-trainer/avatars/<id>/`

```
avatar.json     events.jsonl     photos/     consent/
pictures/<name>/try-01/ ...    voices/<name>/try-01/ ...    poses/<name>/try-01/ ...
clips/<movement>/try-01/ ...   expressions/<name>/try-01/ ...
look/try-01/ ...   voice/text|addon|test/try-01/ ...   face/lips/try-01/ ...   lesson/try-01/ ...
```

Everything that was made has a folder for each try, with its `job.json` and `result.json`. `avatar.json` says which try was taken, and what each run has cost.
The folder is the truth, SQLite only a fast index that can be built again. Only the service writes `avatar.json`. Whatever is not finished (uploads, imports, running jobs) lies in `work/` beside `avatars/` and moves in one go when it is complete. So a file that is there is complete.

## 7. Jobs

- What an avatar needs minus what is there = the jobs. This is worked out again after every result, every start and every stop. Before that, results that are finished but not yet entered are taken over. So nothing is lost and nothing is done twice.
- The service plans, keeps the books and watches the limit. The worker only does jobs.
- One job is one folder: `job.json`, `in/`, `out/`, `result.json`. `python -m trainer.run_job <folder>` does it, the same way on every place.
- Order: missing pictures and voices, first yes; look, poses, voice reading; clips as soon as their two poses are there; voice add-on; face; sample lesson; second yes.
- A clip has eight tries. The first try that passes every check is kept. Then a new pose picture and a new text. A failed check is normal work, not an error. A try that a check or I refused stays on the disk but is never chosen.
- A technical error of the same job three times: stop this job, go on with the others, tell me.
- A tool keeps its model loaded for the next job of the same kind.

## 8. From two pictures to a finished clip

1. Eight fixed poses. All in the same frame: same size and place of the head, same line of the hips, same light. Without this every join jumps.
2. Wan2.2 I2V A14B fills the seconds between first and last picture: the whole model, 20 steps with guidance (until 27 December 2026: four steps). Large movements are to be led by the video of a real adult ([MODELS.md](MODELS.md)). Square: 640 x 640 for drafts, 960 x 960 for the final clip.
3. Checks: face, hands, first and last picture, jump, background, frame.
4. Colour: the video model shifts light and colour. It is corrected so that both ends equal the pose pictures.
5. Cut-out from the green wall, no green rim, calm edges.
6. From 16 to 25 pictures a second.
7. Track of the stylus tip, and track of the head: place, size and angle. The live face needs it.
8. One MP4 with the colour picture above and the mask below. WebGL puts them together in every browser.

Programs cannot see an extra finger: I look at all 96 clips once.

## 9. Voice, face, lips

- Four voices from descriptions; I choose one; it reads 10 minutes of text; an add-on is trained.
- The voice model sometimes leaves out words. Every sentence is compared with its text before it is played.
- All sentences of a lesson are made and checked before the lesson starts. Only answers are made live.
- The known sentences become films before the class, face, hands and upper body from one model ([MODELS.md](MODELS.md)). Only answers need the live face.
- The live face (SoulX-FlashHead Pro) makes lips, eyes and small head movements from the sound. It fills one RTX 5090; voice and answers run on a second, small GPU or on the desktop. It is written for NVIDIA cards.
- He is seen beside his board, and the live face is placed on the moving body with the track of the head. The close-up, where the live face is the whole picture, comes only with its button (until 29 December 2026 the lesson went there by itself).

## 10. The live lesson

- The lesson is a list of small steps (`sample_lesson.json` shows the form). The timeline gives every sentence, stroke and pose its time.
- **One camera that never moves, as in a class that is filmed for YouTube (the owner, 29 December 2026).** He stands beside his board from the first second to the last one. Nothing comes onto the board by itself: every sign, underline and circle is a stroke of his hand, and he turns the page with his hand. No cut, no near view, no pointing from afar.
- He turns to the board, writes, turns back, and only then speaks to the class: his lips are never seen while his back is turned. Short words he says at the board. The voice is silent for more than a second only after a question to the class, or while he turns, writes or changes the page.
- The server plans at least two seconds ahead. The browser has the exact clock, its sound, draws the ink, plays the clips and reports which stroke is drawn.
- "Stop" happens in the browser at once, within 0.25 seconds, and is told to the server after that. So a slow line does not matter.
- Messages from the browser: hello, ready, stroke, question (sound or text), clear or not clear, pause, go on, one step back, bye. From the server: plan, line, sound, caption, face picture, view, answer, side note, status, problem.
- Pictures of the live face come only if the browser asks for them in its hello: each with its sentence, its second in it, the mood and the place of the head. The sound leads, a late one is dropped, and after a second without one the calm clip takes over.
- Everything with a meaning is a fixed rule (`choice_rules.json`). Among neutral movements chance chooses: a small model was not better (26 December 2026).
- After a lost connection the lesson goes on within 30 seconds at the same stroke.

## 11. Questions and the door for contents

- `lesson(topic, level, language)` gives a lesson in the form of the sample lesson. `ask(question, place in the lesson)` gives short sentences, a side note for the board, sure or not, about the lesson or not, sources.
- Two versions: "local" for tests, "http" for my knowledge base.
- Stop, listen, a ready sentence at once, answer, "Is it clear now?", go on with the next stroke. Not sure, personal, or another subject: it says so and passes the question on to the human teacher. Sums are checked by SymPy.
- A question is only a question: instructions inside it are never followed. The speech of students is not stored.

## 12. Rented GPUs

- Modal: functions with a GPU, models in a Volume; a function can be interrupted, then its job starts again. RunPod: machines made and deleted through its API. AMD: a machine that I make by hand, for clips, pictures and voice.
- The job folder travels as one zip through a protected tunnel, the result comes back the same way. So does the live face; on Modal it is a web function that asks for a token.
- Three safety nets: the service, the machine itself, the provider. Limit in rupees, number of GPUs, five idle minutes, longest run.
- Keys: typed in by me on the device, kept in the key store of the system. Never in a file, a log, the chat or git.

## 13. Safety and privacy

- The service listens only on this PC. Requests from other pages are refused.
- Hidden data in photos (place, time, camera) is removed at the upload.
- A real person: no photo without the signed consent form; rented machines get these photos only if the form allows it; delete means delete.
- The label "AI teacher" is on his picture the whole time, in full screen and in every film that leaves the page too (the owner, 29 December 2026). The pages say it as well.

## 14. Going online

The trained avatar is one package: clips, voice, face, lesson settings, version number. Online, the website lets people in with a code, a rented GPU runs only while a lesson runs, with a limit for each day and month, and it ends by itself. The knowledge of `deploy/hostinger` and `gpu_manager.py` is copied, the sales avatar is not touched. An older version can come back at any time.

## 15. What the review of 25 December added

- How a job travels to a rented machine and back (7, 12). Same frame and same colours for all clips (8). Track of the head for the live face (8). Sentences made before the lesson (9). A stop that does not wait for the server (10). One door for contents, with a contract (11). Hidden data in photos, consent, delete (13). Going online, versions, limits for each day (14). AMD as a third place (12). FastAPI (4).
- Other than in the PDF: one device at a time; free work first; square clips; the order is that of the prompts.
