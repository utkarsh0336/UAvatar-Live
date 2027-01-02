# Avatar Trainer

Turns photos of one person into an avatar that teaches at a smart board. The plan, the 18 prompts and the present state are in
[docs/avatar-trainer](../docs/avatar-trainer/STATUS.md).

## A new device, once

1. Put the newest `avatar-trainer-kit.zip` into the Downloads folder. It brings the private part: the sample Eitan, the classroom, the sounds of the lesson.
2. Run one command in the folder of the repository:

| System | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File trainer\setup.ps1` |
| Linux | `bash trainer/setup.sh` |

It finds Python 3.12 or loads it, makes an environment of its own with exactly the packages of `requirements.txt`, unpacks the private part of the kit, and loads
the small models of the checks (69 MB) and the packages of the website (they need Node.js 22 or newer). Everything is free, and nothing is installed into the system. It adds only
what is missing, so it can run again at any time. At the end it prints the command that starts the module.

## Start

In the folder of the repository:

| Command | What it does |
|---|---|
| `python -m trainer` | starts the service and the website, and shows the address of the pages. All calls of the service, with what they take and answer: http://127.0.0.1:8788/docs |
| `python -m trainer try` | the same for trying out, on other ports and with a copy of the sample Eitan: my avatars are not touched, and everything is deleted at the end |
| `python -m trainer index` | reads the folders of all avatars again and builds the index; every start does this too |
| `python -m trainer test` | runs all tests, about three minutes: one of them is a whole practice run; `python -m trainer test -k export` only those with this word in their name |
| `python -m trainer.run_job <folder>` | does one job by hand, for example one of `work/jobs`. The worker does it in the same way |
| `python -m trainer practice` | shows one practice run in this window, about a minute |
| `python -m trainer voice` | once, for the desktop: the voice and the ear for questions in the live lesson, 1.3 GB in an environment of their own. The answers come from Ollama: `ollama pull qwen3.5:4b`. Without them questions are typed, answers are read, and what he cannot answer goes to the human teacher |
| `python -m trainer.steps.face film "Hello, class."` | a film of the live face with this text, not live: 20 seconds take about nine minutes on a card with 8 GB. Once before it: `python -m trainer.store get live-face`, 7 GB |
| `python -m trainer.store list` | the large free models: name, size, licence and its page, folder. `get pictures` reads the licence again, says the size and loads the model with its own Python, once; `check` compares every file with its checksum |
| `python -m trainer contract` | after a change in `contract`: writes `openapi.json`, the examples, and the types of the pages (`frontend/src/studio/contract.ts`) again |

Ctrl+C ends it. After a `git pull` that changed the packages, the next start loads the difference by itself.

The browser test of the pages is `node scripts/verify-trainer.mjs` in the folder `frontend`, about a minute.

The browser test of the teacher and his lesson is `node scripts/verify-teacher.mjs`, four minutes. The one of the questions is `node scripts/verify-questions.mjs`
(with `--http` through the stand-in for the knowledge base), about three minutes: it needs the voice and Ollama, so it runs on the desktop only. The one of the live
face is `node scripts/verify-face.mjs`, with `--quick` a shorter one; `python -m trainer lips <recording>` measures how far the lips are from the voice.

The pages use the service only with the switch `VITE_TRAINER=1`. The setup writes it into `frontend/.env.local`, so `npm run dev` has it too, and the commands above set it
themselves. Without it the pages are the preview. A build (`npm run build`) is for the public website and always the preview, whatever stands in `.env.local`.

## The graphics card of this PC

The place "This PC" makes real pictures, poses, movements and the voice on an NVIDIA card with 8 GB, and costs only electricity. It needs one command, once:

```text
python -m trainer.store get pictures clips-draft cutout between tip voice
```

| What | Which model | To load |
|---|---|---|
| missing sides, poses | FLUX.2 [klein] 4B, Apache 2.0 | 16 GB |
| movements | Wan2.2 I2V A14B in 4 bit, with the four-step add-on of LightX2V, Apache 2.0 | 26 GB |
| finishing a clip | BiRefNet (MIT), RIFE 4.25 (MIT), SAM 2.1 small (Apache 2.0) | 0.7 GB |
| the voice | VoxCPM2, Apache 2.0 | 5 GB |

Each group has a Python of its own, about 3 GB. Free on the disk have to be 20 GB more than that.

- The page "Time and cost" offers the place as soon as the model is there and enough graphics memory is free. When another program takes the memory, the page says so and the run waits.
- Only at night: in `trainer.toml` of the private folder `[desktop]` and below it `night = "22:00-07:00"`. What is begun is finished, the next one waits for the evening.
- One job at a time, also with two avatars. The model stays loaded until a run ends.
- A lesson can be open beside it. The model that answers questions leaves the card then and works on the processor, so an answer takes longer until the run ends.
- Four tries for each picture and each pose. The best one that passes all checks stays, and then comes my own look: "Look at every picture in large" on the pages.
- A clip of five seconds takes about ten minutes. The first try that passes every check stays, eight at most. All 96 clips take a few nights: `night` in `trainer.toml` is made for that.
- `python -m trainer.checks.joins <avatar>` measures every pair of clips that can follow each other: nobody must see where one ends.

## Folders and files

| Name | What it does |
|---|---|
| `data` | the lists of the kit: poses, movements, expressions, rules, lesson, voice, checks, models, prices |
| `lists.py` | loads these lists and checks them at every start; a wrong list stops it with one sentence |
| `names.py` | the words that the pages show for the names in the lists |
| `settings.py` | data folder, ports and limits, from `trainer.toml` in the private folder; safe values without it, and never a key in it |
| `contract` | everything that pages, service, jobs and live lesson say to each other: `models.py`, `calls.py`; `openapi.json` and `examples.json` are made from them |
| `service` | the web server with every call of the contract. `store.py` keeps the folders of the avatars, `states.py` has the one table of all states and allowed changes, `transfer.py` sends and takes in a whole avatar as one zip, `runs.py` plans the jobs, enters the results and watches the limit, `watch.py` starts the worker and starts it again when it dies |
| `jobs` | `plan.py`: what an avatar needs minus what is there; `ledger.py`: the money; `worker.py`: the process that does the jobs |
| `gpu` | the places where jobs run. `base.py` says what every place can do; `practice.py`: machines that do not exist; `desktop.py`: the graphics card of this PC. `face_server` is the program of the live face for a large card |
| `steps` | the work itself, one function for each kind of job. `practice.py` makes the stand-ins, `pictures.py` the missing sides of a person, `poses.py` the eight poses with the geometry in `figure.py`, `clips.py` the movements between two poses, `finish.py` what makes a clip of them: colours, cut-out, 25 pictures a second, the tip of the stylus, the head. The files `*_program.py` hold the large models and run in Pythons of their own |
| `store.py`, `tools.py` | the large models of this device; the programs that hold them, one at a time |
| `run_job.py` | does one job in one folder, the same way on every place |
| `live` | the live lesson. `rules.py` and `chooser.py` choose the movements, `session.py` sends the plan, `talk.py` leads through a question, `knowledge.py` is the one door for contents ([KNOWLEDGE.md](../docs/avatar-trainer/KNOWLEDGE.md)), `sums.py` checks every sum, `face.py` is the one door for the live face (the real one behind the address in `TRAINER_FACE`, else a stand-in), `faces.py` keeps it with the voice, `speech.py` speaks and hears, `spoken.py` writes names, signs and units as they are spoken (`data/spoken.json`: add your names there) |
| `video.py` | writes and reads clips |
| `checks` | what is checked in a photo and in a clip; `joins.py` compares the end of each clip with the beginning of the next |
| `files.py` | writes a file under another name first and then renames it: a file that is there is complete |
| `voice_models.py` | loads the stand-in voice and the ear |
| `prepare.py`, `setup.ps1`, `setup.sh` | make a new device ready |
| `tests` | tests without GPU, internet or private files |

Private data lies in `Documents/UAvatar-private/avatar-trainer`, or where the environment variable `UAVATAR_TRAINER_DATA` points:

| Name | What it is |
|---|---|
| `avatars/<id>` | one avatar is one folder, and this folder is the truth: `avatar.json`, `events.jsonl` and its files. `for-the-teacher.jsonl` holds the questions that he could not answer, without names. A folder that is copied here is there after the next start |
| `work/now` | what is not finished: uploads, imports. Every start empties it |
| `models`, `envs` | the large models and the Python environments of the tools. When OneDrive copies the private folder, they lie in `UAvatar-trainer` in the folder of the user instead, or where `UAVATAR_TRAINER_BIG` points |
| `work/jobs` | the jobs that are given out now, one folder each: `job.json`, `in`, `out`, `result.json`. The files `lease`, `lost-1`, `error-1` say who has it and what went wrong |
| `index.sqlite` | a fast index for lists and events. It can be deleted: every start builds it again |
| `logs/service.log` | one line for each call: time, call, a short form of the avatar's id, answer, duration, size. No names, no photos, no texts |
| `logs/jobs.log` | one line for each beginning and each end of a job |

The pages are in `frontend/src/studio/trainer`, and `frontend/src/studio/api.ts` is the only file there that talks to the service.

## Good to know

- "Make again" on the pages only marks a part. The next start makes everything that is marked in one run, and nothing else. A mark can be taken back, and then all is as before.
- When the service does not answer, the pages say so, keep what they show, and go on by themselves when it is back. Two windows with the same avatar always show the same.
- Only the website of this device and the service itself may ask the service. Every other page gets a 403.
- What is not allowed in a state gets a 409, with one sentence that says what has to happen first.
- Two exports: "only the chosen results", or "everything". Each zip carries a checksum for every file. An import checks them and never overwrites an avatar.
- After every result and every start: first everything that is finished goes into the folder of the avatar and into `avatar.json`, then the rest is planned again. So a power cut loses at most the jobs that were at work, and nothing that is finished is made twice.
- A try that a check or I refused stays on the disk but is never chosen. After eight tries of a clip, or four of anything else, it is given up until I say "go on". The same technical error three times: only this job stops.
- No machine and no job starts that the rest of the limit does not cover, with a quarter as a reserve. At the limit every machine ends, also in the middle of a job.
- Practice mode trains nothing. Its pictures and voices come from the kit, or from the own photos of another avatar. Its machines have a faster clock, its hours and rupees are examples at the price of RunPod.
- As a standard, one clip of a practice run fails its check and is made again, and one machine drops out. `TRAINER_PRACTICE_MISHAPS=0` switches both off, `TRAINER_PRACTICE_PACE=0.02` takes the pauses out.
- `TRAINER_REACTIONS=1`: in the live talk he also nods, smiles or looks up at the moment that fits the words and the sound (`live/reactions.py`, the contract is `docs/REACTIONS.md`). Off is the standard, and then everything is as before. He reacts to what was said, never to a student's face or mood, and never praises an answer that nobody has checked.
- `TRAINER_INTERACTION=all`, or a list of `listen`, `stop`, `pause`, `languages`, `manner`: he looks attentive at the first sound of a student and answers the words with his face while they are still said, a real interruption silences him at once ("mm-hmm" and a chair do not) and the lesson goes on at the same word and stroke, a pause for thinking is no end, he talks in English, Hindi (also mixed), Hebrew and Spanish as the student does, while a checked fact stays word for word in the language of the lesson, and he talks about a student's own things in small steps (`live/interaction.py`, the contract is `docs/STRICT_INTERACTION.md`). Off is the standard, and then every byte is as before. `TRAINER_STUDENTS=adults`: his students are grown-ups; without it a sad or private word gets the answer for a pupil. The other three languages by voice need the ear for many languages (`live/speech.py`, `many_languages`); without it they are only understood when they are typed. Hebrew has no stand-in voice: without his own one the answer stands in writing, and the page says so.
