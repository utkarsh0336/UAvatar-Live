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
the face finder and the packages of the website (they need Node.js 22 or newer). Everything is free, and nothing is installed into the system. It adds only
what is missing, so it can run again at any time. At the end it prints the command that starts the module.

## Start

In the folder of the repository:

| Command | What it does |
|---|---|
| `python -m trainer` | starts the service and the website. All calls of the service, with what they take and answer: http://127.0.0.1:8788/docs. Until prompt 4 the pages do not speak to it yet, they are the preview |
| `python -m trainer try` | the pages with the first version of the service, in practice mode, with a copy of the sample Eitan: my avatars are not touched, and the copy is deleted at the end |
| `python -m trainer index` | reads the folders of all avatars again and builds the index; every start does this too |
| `python -m trainer test` | runs all tests, a little more than a minute: one of them is a whole practice run; `python -m trainer test -k export` only those with this word in their name |
| `python -m trainer.run_job <folder>` | does one job by hand, for example one of `work/jobs`. The worker does it in the same way |
| `python -m trainer practice` | shows one practice run in this window, about a minute |
| `python -m trainer contract` | writes `openapi.json` and the examples again, after a change in `contract` |

Ctrl+C ends it. After a `git pull` that changed the packages, the next start loads the difference by itself.

The browser test of the pages is `node scripts/verify-trainer.mjs` in the folder `frontend`. The website uses a service only with the switch
`VITE_TRAINER=1`. Without it, and on the public website, the pages stay the preview.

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
| `gpu` | the places where jobs run. `base.py` says what every place can do, `practice.py` is the first one: machines that do not exist |
| `steps` | the work itself, one function for each kind of job. `practice.py` makes the stand-ins |
| `run_job.py` | does one job in one folder, the same way on every place |
| `video.py` | writes and reads clips |
| `checks` | what is checked in a photo and in a clip |
| `files.py` | writes a file under another name first and then renames it: a file that is there is complete |
| `first` | the first version of service, jobs and practice mode. The pages still use it with `try`; it goes with prompt 4 |
| `prepare.py`, `setup.ps1`, `setup.sh` | make a new device ready |
| `tests` | tests without GPU, internet or private files |

Private data lies in `Documents/UAvatar-private/avatar-trainer`, or where the environment variable `UAVATAR_TRAINER_DATA` points:

| Name | What it is |
|---|---|
| `avatars/<id>` | one avatar is one folder, and this folder is the truth: `avatar.json`, `events.jsonl` and its files. A folder that is copied here is there after the next start |
| `work/now` | what is not finished: uploads, imports. Every start empties it |
| `work/jobs` | the jobs that are given out now, one folder each: `job.json`, `in`, `out`, `result.json`. The files `lease`, `lost-1`, `error-1` say who has it and what went wrong |
| `index.sqlite` | a fast index for lists and events. It can be deleted: every start builds it again |
| `logs/service.log` | one line for each call: time, call, a short form of the avatar's id, answer, duration, size. No names, no photos, no texts |
| `logs/jobs.log` | one line for each beginning and each end of a job |

## Good to know

- Only the website of this device and the service itself may ask the service. Every other page gets a 403.
- What is not allowed in a state gets a 409, with one sentence that says what has to happen first.
- Two exports: "only the chosen results", or "everything". Each zip carries a checksum for every file. An import checks them and never overwrites an avatar.
- After every result and every start: first everything that is finished goes into the folder of the avatar and into `avatar.json`, then the rest is planned again. So a power cut loses at most the jobs that were at work, and nothing that is finished is made twice.
- A try that a check or I refused stays on the disk but is never chosen. After eight tries of a clip, or four of anything else, it is given up until I say "go on". The same technical error three times: only this job stops.
- No machine and no job starts that the rest of the limit does not cover, with a quarter as a reserve. At the limit every machine ends, also in the middle of a job.
- Practice mode trains nothing. Its pictures and voices come from the kit, or from the own photos of another avatar. Its machines have a faster clock, its hours and rupees are examples at the price of RunPod.
- As a standard, one clip of a practice run fails its check and is made again, and one machine drops out. `TRAINER_PRACTICE_MISHAPS=0` switches both off, `TRAINER_PRACTICE_PACE=0.02` takes the pauses out.
