# Avatar Trainer

Turns photos of one person into an avatar that teaches at a smart board. The plan, the stages and the present state are in
[docs/avatar-trainer](../docs/avatar-trainer/STATUS.md).

## Start

In the folder of the repository, with Python 3.12 or newer:

| Command | What it does |
|---|---|
| `python -m trainer` | starts the service on http://127.0.0.1:8788 |
| `python -m trainer test` | runs all tests, under half a minute |
| `python -m trainer practice` | shows one practice run in this window, about a minute |

The first start makes a Python environment of its own beside the private data, with free packages only.

## Folders

| Folder | What it does |
|---|---|
| `data` | the lists: poses, movements, expressions, rules, lesson, voice, checks, models, prices |
| `contract` | every call between the pages and the service, as JSON Schema with examples |
| `service` | avatars, files, the queue of jobs, costs, the web server |
| `steps` | the jobs of the eight steps, and their checks |
| `gpu` | the places where a job can run; now practice mode |
| `tests` | tests without GPU, internet or private files |

Private data lies in `Documents/UAvatar-private/avatar-trainer`, or where the environment variable `UAVATAR_TRAINER_DATA` points. One avatar is one
folder there, and this folder is the truth. The index beside it (`index.sqlite`) is built again at every start.

## Good to know

- A job is saved before it starts and its result as soon as it is there. After a stop or a power cut the run goes on with the next open job.
- The runner counts the money. It starts no job that the rest of the limit does not cover, and holds one minute of all GPUs back for stopping them.
- Practice mode trains nothing. Its pictures and voices come from the kit, its hours and rupees are examples.
