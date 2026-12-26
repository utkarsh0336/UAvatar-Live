# The school part of UAvatar

Everything around the avatar that a school needs: people, classes, knowledge, quizzes, reports, languages, offline work. Sixteen modules, each built by a session of its own; the plan and the rules are in [docs/school](../docs/school/PLAN.md).

**Set up a PC, once** (Windows, in the folder of the repository; finds or loads Python 3.12, needs Node.js 22 or newer for the pages):

```
powershell -ExecutionPolicy Bypass -File school\setup.ps1
```

Linux: `bash school/setup.sh`

| Command | What it does |
|---|---|
| `python -m school` | starts the database, the service and the pages, with two practice schools |
| `python -m school test` | all tests in a database of their own; `test learning` only one module |
| `node frontend/scripts/verify-school.mjs` | opens every page of every module, in three languages, on a computer and a phone (the app has to run) |
| `school\open` | how far each module is on GitHub (the same as `python -m school status`) |
| `school\open 3 4 2` | opens the Claude Code sessions of modules 3, 4 and 2, each in a window and a worktree of its own (Windows) |
| `python -m school sql "select ..."` | asks the practice database of this folder |
| `python -m school fresh` | throws that database away |

How it is built: one service (FastAPI, `school/`), one database (PostgreSQL with a wall between the schools), one page app (`frontend/school.html`, `frontend/src/school`). The modules are found by themselves. `school/modules/pattern` is a small complete one to copy from.
On a PC everybody is a stand-in and all data is invented. A server sets `SCHOOL_LIVE=1` and `SCHOOL_DATABASE`, and nobody gets in without signing in.
