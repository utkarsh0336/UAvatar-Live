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
| `python -m trainer` | starts the service and the website, and opens "Create your own avatar" with my avatars |
| `python -m trainer try` | the same with a copy of the sample Eitan, to play with: my avatars are not touched, and the copy is deleted at the end |
| `python -m trainer test` | runs all tests, about half a minute |
| `python -m trainer practice` | shows one practice run in this window, about a minute |
| `python -m trainer contract` | writes `openapi.json` and the examples again, after a change in `contract` |

Ctrl+C ends it. After a `git pull` that changed the packages, the next start loads the difference by itself.

The browser test of the pages is `node scripts/verify-trainer.mjs` in the folder `frontend`. The website uses the service only while it is started
from here: the switch is `VITE_TRAINER=1`. Without it, and on the public website, the pages stay the preview.

## Folders and files

| Name | What it does |
|---|---|
| `data` | the lists of the kit: poses, movements, expressions, rules, lesson, voice, checks, models, prices |
| `lists.py` | loads these lists and checks them at every start; a wrong list stops it with one sentence |
| `names.py` | the words that the pages show for the names in the lists |
| `settings.py` | data folder, ports and limits, from `trainer.toml` in the private folder; safe values without it, and never a key in it |
| `contract` | everything that pages, service, jobs and live lesson say to each other: `models.py`, `calls.py`; `openapi.json` and `examples.json` are made from them |
| `service` | avatars, files, the queue of jobs, costs, the web server. This is the first version, with a contract of its own; prompt 2 replaces it |
| `steps` | the jobs of the eight steps, and their checks |
| `gpu` | the places where a job can run; now only practice mode |
| `prepare.py`, `setup.ps1`, `setup.sh` | make a new device ready |
| `tests` | tests without GPU, internet or private files |

Private data lies in `Documents/UAvatar-private/avatar-trainer`, or where the environment variable `UAVATAR_TRAINER_DATA` points. One avatar is one
folder there, and this folder is the truth. The index beside it (`index.sqlite`) is built again at every start.

## Good to know

- A job is saved before it starts and its result as soon as it is there. After a stop or a power cut the run goes on with the next open job.
- The runner counts the money. It starts no job that the rest of the limit does not cover, and holds one minute of all GPUs back for stopping them.
- Practice mode trains nothing. Its pictures and voices come from the kit, its hours and rupees are examples.
