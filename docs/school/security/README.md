# Security

The data map, how long data stays, the attack test and the list of faults, written by module 14.

| File | What |
|---|---|
| [data.json](data.json) | The data map (task 14.1) of the core and of the modules without a file of their own: every table with what it holds, whose it is, why, who sees it, where it lives and how long it stays, and every column with its kind of data, in English, Hebrew and Arabic. Every other module says it in `school/modules/<name>/data.json`. |
| `waiting/` | The same words for a module that is still on its own branch (`waiting/M<number>-<name>.json`). They count as soon as its tables are there. Empty since 27 December 2026. |
| [faults.md](faults.md) | What the attack test (task 14.3) found, with its danger. While a fault is open, the exact way in stands only in the test that repeats it, not here: the repository is public. |
| [SERVER.md](SERVER.md) | What a server needs: programs, logins, settings, keys, the server in front with its headers, and what was tried. |
| [INCIDENTS.md](INCIDENTS.md) | When something bad happens: who does what in which hour, and the rehearsal. |

**Before a version goes to a server**: `python -m school release`. It ends with a no while a fault with the danger high or medium is open in faults.md, a key lies in the files, a setting is missing, or no copy was brought back lately. Only the owner may write "accepted" into the last column of a fault, with the day. Then a person reads the two papers above once more.

**The map is compared with the database itself** (`python -m school test safety`): a table or a column without an entry, an entry without a table, an end without a clock, or an end that the clean-up cannot reach makes the tests red. `python -m school.modules.safety draft` prints a start for what is missing. Tables, columns and who can read them on the page "What we store" (`/safety/map`) come from the database, the words from the map.

**How long data stays** stands under `keep` in data.json: a proposal, the shortest and the longest time. The office of a school chooses within these borders on `/safety/keep`, UAvatar's admin for what belongs to UAvatar itself (tries to sign in, sessions). The clean-up there first shows what would go (it deletes inside a transaction and puts everything back, so the numbers are exact), and deletes only after a yes to exactly that; the log says how many. On the command line: `python -m school.modules.safety clean-up [--really]`. The keeper (`school/keeper.py`) can run it every night: `SCHOOL_CLEAN_UP=1`, off until the owner says yes.

**The audit log** ends after its days: the oldest end goes, sealed, into the archive in the data folder, and the chain goes on from a start that is written down. Once a day the newest line of every log is signed with a key outside the database (`safety/marks.py`), so that even the owner of the database cannot rewrite a log unseen; UMaster > Security & Audit says whether all marks fit. **The list of deletions** stays: a classroom PC and an old copy have to learn of a deletion.

**What lies on a device** (written by module 9). In a browser: what a student did and could not send yet, and the lessons and quizzes that were loaded before, for this one person. What waits to be sent is sealed (AES-256, `frontend/src/school/modules/box/seal.ts`) with a key of the person that the service gives after the sign-in and that goes at the sign-out: what has not been sent by then stays, readable for nobody, until the same person signs in on this device again. Loaded lessons and quizzes and drafts that were not sent are not encrypted by us and are deleted at the sign-out. While somebody is signed in, the key lies in the files of the browser: against a stolen device that is on, only its own lock and an encrypted drive help. On a classroom PC: only the classes of its room, in one sealed file (AES-256, the key is kept by Windows for one account) while it does not run. While it runs, and after a power cut until the next start, the database lies open, so the drive should be encrypted by Windows too. Blocked by the office: at its next contact the key goes first, then the rest.

**The attack test** (`school/modules/safety/attack.py`): the quick round is in `python -m school test safety`; `SCHOOL_ATTACK=full` before it runs every person with every hostile value. It takes the calls and the roles that may use them from the app itself, so a module that comes later is attacked without a change here.
