# Security

The data map, the privacy assessment and the list of faults, written by module 14.

| File | What |
|---|---|
| [data.json](data.json) | The data map (task 14.1): every column of every table with its kind of data, whose it is, why, who sees it, where it lives and how long it stays, in English, Hebrew and Arabic. A module adds its own tables in `school/modules/<name>/data.json`. `python -m school test safety` compares it with the database: a column without an entry makes the tests red. `python -m school.modules.safety draft` prints a start for the tables that are missing. The page "What we store" (`/safety/map`) shows it to everybody who signs in. |
| [faults.md](faults.md) | What the attack test (task 14.3) found, with its danger. While a fault is open, the exact way in stands only in the test that repeats it, not here: the repository is public. |

How long data stays is decided in `keep` of data.json and offered as `safety.keep_days(kind)`. The page "When data goes" (`/safety/deletion`) shows a dry run; the deletion at night is `python -m school.modules.safety sweep --really` (a server runs it every night, module 15). The audit log is never deleted by it.

The attack test: `python -m school test safety` runs the quick round (every call of every module on main, about half a minute); `SCHOOL_ATTACK=full` before it runs every person with every hostile value (some minutes). It finds the calls by itself in `/openapi.json`, so a module that comes later is attacked without a change here.
