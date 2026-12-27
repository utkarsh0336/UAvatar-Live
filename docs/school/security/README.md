# Security

The data map, how long data stays, the attack test and the list of faults, written by module 14.

| File | What |
|---|---|
| [data.json](data.json) | The data map (task 14.1) of the core and of the modules without a file of their own: every table with what it holds, whose it is, why, who sees it, where it lives and how long it stays, and every column with its kind of data, in English, Hebrew and Arabic. Every other module says it in `school/modules/<name>/data.json`. |
| `waiting/` | The same words for a module that is still on its own branch (`waiting/M<number>-<name>.json`). They count as soon as its tables are there. Empty since 27 December 2026. |
| [faults.md](faults.md) | What the attack test (task 14.3) found, with its danger. While a fault is open, the exact way in stands only in the test that repeats it, not here: the repository is public. |

**The map is compared with the database itself** (`python -m school test safety`): a table or a column without an entry, an entry without a table, an end without a clock, or an end that the clean-up cannot reach makes the tests red. `python -m school.modules.safety draft` prints a start for what is missing. Tables, columns and who can read them on the page "What we store" (`/safety/map`) come from the database, the words from the map.

**How long data stays** stands under `keep` in data.json: a proposal, the shortest and the longest time. The office of a school chooses within these borders on `/safety/keep`, UAvatar's admin for what belongs to UAvatar itself (tries to sign in, sessions). The clean-up there first shows what would go (it deletes inside a transaction and puts everything back, so the numbers are exact), and deletes only after a yes to exactly that; the log says how many. On the command line: `python -m school.modules.safety clean-up [--really]`. Nobody runs it at night yet: that waits for module 15.

**The audit log and the list of deletions are never cleaned up**, also after their 730 and 90 days: the log is a chain of hashes, and a classroom box has to learn of a deletion. The page says so.

**The attack test** (`school/modules/safety/attack.py`): the quick round is in `python -m school test safety`; `SCHOOL_ATTACK=full` before it runs every person with every hostile value. It takes the calls and the roles that may use them from the app itself, so a module that comes later is attacked without a change here.
