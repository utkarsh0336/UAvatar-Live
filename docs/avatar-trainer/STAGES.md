# Avatar Trainer: the stages

Work from top to bottom. A stage is done only when every line under "Done when" is true and was really tried. Stages 1 to 6 cost ₹0.

| Stage | Device | Cost | I am needed for |
|---|---|---|---|
| 1 Service and practice mode | any | ₹0 | nothing |
| 2 The pages use the service | any | ₹0 | nothing |
| 3 Smart board and teacher | any | ₹0 | a look at the lesson |
| 4 Decisions and questions | desktop for speech, the rest anywhere | ₹0 | a few spoken questions |
| 5 First real parts on the desktop's own card | desktop | ₹0, only electricity | a look at pictures, voices and clips |
| 6 Modal and RunPod, ready but not used | any | ₹0 | the decision: Modal or RunPod |
| 7 First test on a rented GPU | any | see `costs.json` | my yes and a limit, ten people for the look test |
| 8 Full training of Eitan, live lesson, publish | any | see `costs.json` | my yes and a limit, both approvals |

If a stage needs the desktop and we are on the laptop: do the parts that work here, write the rest into STATUS.md under "Waits for the desktop", and go on with the next stage that can be done.

## Stage 1: service and practice mode

Build
1. `trainer/contract`: every call and event of section 5 of PLAN.md as JSON Schema, each with an example. A test compares the real answers of the service with it.
2. `trainer/service`: avatars, files, jobs, costs, events. One command starts it. Data folder: `Documents/UAvatar-private/avatar-trainer`, or the environment variable `UAVATAR_TRAINER_DATA`. The kit's private part is already in the right form: Eitan is its first avatar, a draft with 27 pictures. Origin check as in `backend/uav_backend/server.py`.
3. A queue of small jobs. A job is saved before it starts and its result as soon as it is there. After a stop or a power cut the run goes on with the next open job.
4. `trainer/gpu`: one interface for all places: price, ready or not, start, give a job, read the result, stop. Now with the place "practice".
5. The practice run: all eight steps in about one minute with the files of the kit, through both approvals. It also shows a clip that fails its check and is made again, a GPU that drops out, and a stop at the cost limit.
6. Checks that need no GPU run for real in practice mode too: size, light, one person.
7. `.github/workflows/checks.yml`: after each push, build the frontend and run the tests of the module.

Done when
- a practice run goes from upload to `ready`; a second one is stopped in the middle, the service is started again, and the run goes on without repeating finished work
- the limit in rupees stops a run, and nothing that was finished is lost
- the index is deleted and built again from the folders, and nothing is missing
- all tests pass on this device in under 30 seconds, and on GitHub

## Stage 2: the pages use the service

Build
1. A switch, `VITE_TRAINER=1`: the studio pages use the service through a new path `/trainer` in the Vite proxy. Without the switch everything stays the preview of today, with the same labels. The public website keeps the preview.
2. `frontend/src/studio/api.ts` is the only file that talks to the service. Its types follow the contract.
3. With the switch on: photos really go to the service on this PC; states, progress, checks, costs, pictures, voices and clips come from it.
4. New screen "Your first yes": all 27 pictures, the four voices to listen to, a place for the first live version, and two ways on: start the training, or make pictures or voices again.
5. A limit in rupees next to the number of GPUs, and the choice of the place: practice, my desktop, Modal, RunPod. A place that is not ready says why.
6. Keep the look, the components and the tone of the present pages. Phone, keyboard, Chrome and Edge.

Done when
- `scripts/verify-studio.mjs` passes with the switch off, exactly as before
- a new `scripts/verify-trainer.mjs` passes with the switch on: from the upload to the lesson, both approvals, a clip that is made again, the stop at the limit, a reload in the middle of the training
- `npm run build` passes

## Stage 3: smart board and teacher

Build
1. `frontend/src/teacher/board`: strokes for digits, a to z, A to Z and + − × ÷ = · ( ) . , : ? / % ° ² ³ √ π, three versions each; digital ink with a slightly changing width and a soft glow; white, yellow, blue; underline, circle, new page, old pages.
2. `frontend/src/teacher/player`: classroom, ink, reflection, teacher. `practice/look_like_this.jpg` in the private folder shows how it has to look, with the cut-outs of the kit. It knows two kinds of movement with the same interface: a still cut-out (now) and a real clip with a mask (from stage 5). It finds the way between poses, loads the next movement early, and moves the teacher so that the tip lies on the stroke.
3. The lesson: `sample_lesson.json` with its sounds, the stand-in voice of the kit. Captions, pause, one step back, full screen, a close-up and a board view.
4. A page for it, only with the switch on: `#teacher`. It carries the label "Practice: still pictures and a stand-in voice".

Done when
- the lesson runs from the first to the last step without an error; I can read every line; each part appears when its word is spoken
- the tip lies on the stroke, at most 6 pixels away, measured in the page at ten moments
- a question in the middle of line 2 stops the writing, and it goes on with the very next stroke
- screenshots of six moments were looked at; phone width too

## Stage 4: decisions and questions

Build
1. `trainer/live`: the rules of `choice_rules.json`; every choice is written down with its reason.
2. The small model for the neutral movements: about 1,000 short examples, trained on the desktop in the way of `benchmark/local_llm/router_cls.py`. Compare it with random choice; keep it only if it is better.
3. Questions, typed and spoken: stop, listen, answer, side note on the board, "Is it clear now?", go on. Speech to text and the language model run on the desktop, copied from `backend/`. SymPy checks sums. On the laptop: typed questions and the prepared answers of the lesson.
4. The answer comes through one interface, so that my knowledge base can take the place of the language model later.

Done when
- 200 random lesson steps give no nod, smile or praise before an answer was checked, no movement three times in a row, and no jump between two poses
- 20 questions, among them five that are not about the lesson and three that cannot be known: right answer or an honest "I am not sure", and the lesson goes on at the same stroke every time
- on the desktop: stop within 0.25 seconds, first word within 1.5 seconds, measured 20 times

## Stage 5: first real parts on the desktop's own card

Before: free disk of at least 100 GB, Unreal Editor closed. Own Python environment and models in the private folder, or beside it if that folder is synced by OneDrive. Tell me the size of each download, then load it (`models.json`).

Build
1. The place "desktop" for jobs, one after the other. Long jobs run at night; the PC can be used by day; every result is saved.
2. The checks of `checks.json` for pictures and clips.
3. Pose pictures of Eitan on green, from his photos and cut-outs. Show them to me on one page.
4. The four voices of `voice.json`; my choice; 20 test sentences. If VoxCPM2 does not fit into 8 GB, use the version that runs on the processor.
5. The twelve movements under `first_test`, 640 x 640, first and last picture. The first of them can start at once: the cut-outs `ready`, `write` and `look_back` exist. Write down minutes for a clip, how many tries were good, and why the others failed.
6. Cut-out, 25 pictures a second, stylus tip, and into the player.
7. When these twelve look right: the other movements and the 16 expressions as night work, in the order of the lesson. Their texts are improved here, for ₹0, so that the rented run needs fewer tries.
8. A 20-second film of the talking face with SoulX-FlashHead Pro, not live, if it fits into 8 GB. If not, it waits for stage 7.
9. One command packs an avatar, with only the chosen results, into one zip, and one command unpacks it. So I can take it to the other device without any cloud.

Done when
- the sample lesson runs with at least twelve real movements and the chosen voice
- STATUS.md has a table with real numbers: minutes for a picture, a voice sentence and a clip, share of good tries, memory
- I have looked at the pictures and clips and said what is good

If a clip needs more than one hour or the memory is not enough after two honest tries: stop, write down what happened, go on with stage 6.

## Stage 6: Modal and RunPod, ready but not used

Build
1. The places "modal" and "runpod" behind the same interface, with the machine image, the loading of the models and the way back of the results. RunPod: learn from `backend/uav_backend/gpu_manager.py`.
2. Safety first: limit in rupees, greatest number of GPUs, end after five idle minutes, "stop everything" as a button and as a command. If the service or my PC goes away, the rented machine ends by itself.
3. Tests with stand-ins for both, without an account and without a real call.
4. `python -m trainer.gpu estimate`: hours and rupees for stage 7 and stage 8 on both places, with the numbers measured in stage 5 and today's prices.

Done when
- the same practice job runs on the stand-in of both places with the same result
- a test shows that the limit, the idle end and "stop everything" work, also when the connection breaks
- the estimate is on my screen

**Then stop.** Show me the estimate of both, say which one you would take and why, and wait for my decision.

## Stage 7: first test on a rented GPU

Only after I have chosen a place, typed in the key myself and said yes with a limit.

1. The same movement as 640 x 640 and as 960 x 960, first and last picture, ten times each: seconds for a clip, share of good tries.
2. The live face with the chosen voice, ten minutes: pictures a second, distance between lips and voice, first word.
3. A film of 20 seconds. I show it to ten people.

Done when
- 7 of 10 people call the film real, 25 pictures a second hold for ten minutes, and the size of the clips is decided from the numbers

If the film does not look real or the call is not smooth: stop. Tell me what is missing and what each way out costs.

## Stage 8: full training of Eitan, live lesson, publish

1. The Train button, for real: only what stage 5 has not already made well enough. Look add-on, voice add-on, movements, expressions, checks, repairs, sample lesson.
2. The live lesson with questions, first for one person, then for several in one call (LiveKit).
3. Lessons in five subjects: maths, science, history (serious), geography, English.
4. A second avatar by upload only, with one front photo, to prove that the module works without hand work. Only if I say so.

Done when
- Eitan is trained, nobody had to touch the run, and the bill is under the limit
- he teaches five subjects for ten minutes each and answers five questions in each, and I have pressed Publish
