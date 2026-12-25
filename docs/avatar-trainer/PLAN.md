# Avatar Trainer: the plan

25 December 2026. This file leads. `plan/Avatar_Trainer_plan.pdf` in the private folder shows the same plan with pictures. Where the two differ, this file is right (section 13).

## 1. What we build

A module inside UAvatar-Live. I upload photos of one person. The module makes an avatar that is trained to teach. In a video call it speaks, writes on a black smart board with a stylus, chooses its movements by itself, and answers students. A new lesson needs no new training.

What the avatar teaches comes from a knowledge base with its own plan. It is not part of this module. Until then the sample lesson and a local language model stand in.

## 2. Decisions

- **First avatar:** Eitan, AI-made, 27 pictures ready. **Full training**, not a small version: look, 80 movements, 16 facial expressions, voice, lips, writing, choice of movements. English first, Hebrew and Arabic later.
- **Free first.** Everything that can run on my own devices runs there. A GPU is rented only for work that has already been tried out for ₹0.
- **Rented GPU: Modal or RunPod.** I decide after stage 6. Both get the same jobs through one interface.
- **One device at a time**, desktop or laptop. Code, plan and status are in git. Private results go to the other device as one zip (stage 5).
- Only free models whose licence allows commercial use. No paid AI service, no hosted avatar service.
- Kaggle is not used: its terms allow only personal, non-commercial use.
- The teacher looks into the camera. No heads of children in the picture. Black smart board and stylus, no chalk.
- An AI-made teacher is never shown as a real person. A real person needs a signed consent form before the first photo is stored, and their photos never leave my devices without it.

## 3. The eight steps of one avatar

| Step | What happens | Tool | Check before the next step |
|---|---|---|---|
| 1 Upload | 1 to 27 photos and a name; I may describe the voice | web page | sharp, one person, 1,024 pixels |
| 2 Check | missing sides and four voices are made; I look at all pictures, choose a voice: **first yes** | FLUX.2 [klein] 4B, VoxCPM2 | same face, right side, two hands at most |
| 3 Look | a small add-on (LoRA) keeps the face and the clothes the same | ai-toolkit | face score 0.50 |
| 4 Movements | 80 clips from two pictures and one text each | Wan2.2, LightX2V | same face, two hands, no jump |
| 5 Voice | add-on on 10 minutes of the chosen voice | VoxCPM2 | 95 % of the words understood |
| 6 Face, lips | 16 expressions; the lips follow any sentence live | Wan2.2, SoulX-FlashHead Pro | lips within 0.1 seconds |
| 7 Teach | three-minute sample lesson with questions | all parts | 25 pictures a second, stylus on the line |
| 8 Publish | I watch the lesson and all clips: **second yes** | web page | my yes |

Six rented GPUs may start only after the first yes. The lists behind the steps are data, not code: `trainer/data/`.

## 4. Folders

| Folder | What it does |
|---|---|
| `trainer/data` | poses, 80 movements, 16 expressions, choice rules, sample lesson, voice text, checks, models, prices (from the kit) |
| `trainer/contract` | the calls between pages and service, as JSON Schema with examples |
| `trainer/service` | avatars, jobs, files, costs; Python standard library and SQLite; 127.0.0.1:8788 |
| `trainer/steps` | the work of the eight steps, each with its check |
| `trainer/gpu` | the places where a job can run: practice, desktop, modal, runpod |
| `trainer/live` | choice of movements, questions, voice and face in a call |
| `trainer/tests` | tests without GPU and without internet |
| `frontend/src/studio` | the pages; they exist as a preview |
| `frontend/src/teacher` | smart board, digital ink, avatar player |

Copy what is useful from `backend/` (origin check, spending limits, conversation, speech), `benchmark/flashhead/pod/` (face server) and `benchmark/local_llm/` (small classifier). Do not change it there: the sales avatar uses it.

`.gitignore` hides folders named `private`, `avatars`, `inputs`, `models`, `weights`, `checkpoints`, `outputs`, `recordings`, `logs`, `build`, `dist`, `env`, and all pictures, sounds, videos and `*.jsonl`. Never give a code folder one of these names. After each commit check with `git status --ignored` that no code file was left out.

## 5. Calls and states

```
POST   /avatars                      name, person (ai or real), voice words, consent file
POST   /avatars/{id}/photos          one or more photos; answer: the check of each
POST   /avatars/{id}/check           start step 2
POST   /avatars/{id}/approve         which (first or second), voice
POST   /avatars/{id}/train           place, number of GPUs, limit in rupees
POST   /avatars/{id}/again           part, item, what is wrong
POST   /avatars/{id}/stop            stop everything, keep every finished result
PATCH  /avatars/{id}                 new name
DELETE /avatars/{id}
GET    /avatars   /avatars/{id}      state, eight steps with progress, checks, costs, files
GET    /avatars/{id}/events          progress while it happens (server-sent events)
GET    /avatars/{id}/files/{path}
GET    /places                       price, ready or not, and why not
WS     /avatars/{id}/live            lesson, questions, sound, movements
```

States: `draft`, `checking`, `first_yes`, `training`, `second_yes`, `ready`, and from any of them `stopped` or `failed` with a reason that I understand and a way to go on.

## 6. One avatar is one folder

`Documents/UAvatar-private/avatar-trainer/avatars/<id>/` holds `avatar.json`, photos, pictures, poses, every try of every clip with its check, the chosen clips, voices, add-ons, the lesson, costs and the consent form. This folder is the truth. SQLite is only a fast index and can be built again from the folders. So a copy of the folder moves the avatar to the other device, and an older version can come back.

Every result is saved at the moment it is ready. After a power cut, a closed laptop or a lost GPU the run goes on with the next open job.

## 7. Movements

- Eight fixed poses (`poses.json`). Every movement starts and ends in one of them, so any movement can follow any other. The longest way between two poses has two movements.
- One clip = first picture, last picture, one text. Square, because the stretched arm needs the width: 640 x 640 for drafts, 960 x 960 for the final clip. Final size in the call: one pixel of the clip is one pixel of the stage of 1536 x 864.
- The first try that passes every check is kept. Eight tries at most, then a new pose picture and a new text.
- Programs cannot see an extra finger. So I look at all 96 clips once.
- Then cut-out, more pictures (16 to 25 a second) and, for writing, the track of the stylus tip.
- Store a clip as one MP4 with the colour picture above and the mask below, and let WebGL put them together. That runs in every browser.

## 8. Voice, face and lips

- Four voices from descriptions, I choose one, it reads 10 minutes of text, an add-on is trained (`voice.json`).
- The voice model sometimes leaves out words. So faster-whisper compares every sentence before it is played.
- The live face makes lips, eyes and small head movements from the sound. In the close-up it is the picture. In the board view it is placed on the moving body. If the seam is visible, the avatar talks in the close-up and uses the board view to write and point.
- One RTX 5090 is full with the live face. Voice and answers run on a second, small GPU or on the desktop.

## 9. Smart board

- Code draws the writing, so it is always correct. It is drawn in the browser, on both devices.
- A line becomes strokes, in the order in which a person writes them, three versions of each sign. A free start for the shapes: the Hershey single-line fonts (keep their notice).
- The voice gives the time of every part, its strokes start then. Writing takes longer than speaking, so the voice waits between the parts, as a teacher does.
- The player moves the whole teacher so that the tip of the stylus stays on the stroke. Order from back to front: classroom, ink, faint reflection, teacher.
- White for text, yellow for what matters, blue for drawings. New page by a swipe; old pages are kept and can come back.

## 10. Live decisions

`choice_rules.json`. Everything with a meaning is a fixed rule, timed to its word. A small model chooses only among neutral movements. The lesson also has to work with the rules alone. The next clip is loaded before the present one ends.

## 11. Questions

Button "Ask" or the microphone. The avatar stops within 0.25 seconds and remembers the exact stroke. It listens, answers with voice, face and a line at the side of the board, asks "Is it clear now?", and goes on with the next stroke. Not sure, personal, or not about the lesson: it says so and passes the question on to the human teacher. Sums are checked by SymPy. Recordings of students are not stored.

## 12. GPUs and money

- Order of the places: practice, desktop, then the rented place that I chose. Prices and estimates: `costs.json`.
- A rented run starts only after my yes to this one run, with a limit in rupees and a number of GPUs. It stops by itself at the limit, when the work is done, and after five idle minutes.
- A job knows its input files, its settings, its memory and its result. The same job runs on every place.
- Keys are typed in by me, on the device, never into the chat and never into git.

## 13. What changed since the PDF of 25 December

- One device at a time instead of two at once. One prompt for all stages instead of two a week.
- Free work first: stages 1 to 6 cost ₹0. Vast.ai is out; Modal or RunPod is decided after stage 6.
- Clips are square. Kaggle is out because of its terms.
- The order is that of `STAGES.md`, not that of page 14.
