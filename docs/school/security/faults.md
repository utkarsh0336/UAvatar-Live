# Faults found by the security test of module 14

While a fault is open, the exact way in stands only in the test that repeats it (`python -m school test safety -k attack`, or `-k walls`), not here: the repository is public. Danger: high (data of another school or of a person can be read or changed), medium (it needs a second fault first, or one person can stop the service for everybody), low (an error answer, nothing is read or changed).

## Round 1, 27 December 2026 (task 14.3, first round)

Attacked: every call of the service on `main` that day, found by itself in `/openapi.json`: 81 calls of the parts classroom (M02), people (M03), knowledge (M04), languages (M07), pattern and the core, and safety (M14). As nobody, as student, teacher, parent and office of one practice school, and as UAvatar's admin; with the other school's ids, with ids that do not exist, with the caller's own ids, and with hostile input (SQL, a script, a formula for Excel, a path, a NUL byte, Unicode tricks, empty, spaces, 300,000 signs, numbers that are too large); every body above 1 MB. Also the walls of the database directly, for every table. The full round: 15,829 attempts in 20 minutes.

| | Fault | Where | Danger | State |
|---|---|---|---|---|
| F1 | A text with a NUL byte reached PostgreSQL, which refuses it, and the service answered 500 "mistake" instead of 422. Nothing was read or changed. | [core] (every module that stores text) | low | closed 27 Dec: `school/app.py` answers 422 `wrong_input` to every `psycopg.DataError`, with a test in `school/tests/test_core.py`; tried again in round 2 |
| F2 | The service logs in to the database as its owner and only then becomes `school_app`. If SQL of an attacker ever ran, it could take the owner's rights back or choose another school. No call let SQL in (81 calls, every hostile value): this is the second fence. | [core], `school/db.py`; a server needs a login of its own that is only a member of the service's roles | medium | closed 1 Jan 2027: the service has a login of its own that owns nothing, has no right of its own and can only put on the roles of the calls. It does not start with the owner's login. Tests in `school/tests/test_pool.py` and `safety/tests/test_walls.py`. What is left of it is F5 |

Not a fault, on purpose:
- On a PC the sign-in page lists the practice people of both practice schools (`GET /people/ways`). On a server (`SCHOOL_LIVE=1`) the list is empty.
- `core.tombstone` has row level security switched on but not forced: a trigger writes it as the owner of the table, and `school_app` may only read the rows of its own school.

Found nothing: no call answers without a sign-in that does not say so, no answer to the people of one school holds an id, U Avatar ID, e-mail or name of the other school, no row of the other school changed, no answer is a page that a browser would run, every body above 1 MB is refused with 413, every table with a school's rows has its wall, and `school_app` has no right that it does not need.

## Round 2, 27 December 2026, afternoon (still task 14.3, first round, after the merge with nine more modules)

New in the attack: the calls and the roles that may use them are read from the app itself, so that every wrong role is tried at every call and must get 403; a call that the service's description hides is a fault; the WebSocket of the classroom without a ticket, with a wrong one and with the other school's lesson; ids of somebody else in the own school; no U Avatar ID and no e-mail of a student may stand in an answer to another student, to somebody else's parent, to the trustee or to UAvatar's admin. Module 1 is closed off: no hostile call can reach a real avatar on the same PC. The test proves itself on a module with four holes built in: it finds all four.

Attacked: 230 calls of classroom, home, knowledge, languages, learning, lessons, licences, masters, pattern, people, reports, safety, studio and the core, and 1 WebSocket. The quick round: 3,204 attempts, no answer 500 or above.

Found: nothing new. F1 did not come back.

Roles that the test cannot read from the call and so does not try one by one: `POST /knowledge/teacher/lesson` and `POST /knowledge/teacher/ask` (a key of module 1, not a person), `GET /licences/invoices/{id}` (asks in the call itself), `GET /me` (everybody).

## Round 3, 1 January 2027 (task 14.3)

New in the attack: one module alone (`SCHOOL_ATTACK_ONLY`), so that the full round can be run in pieces; files that explode, at every call that takes a file (`test_bombs.py`); the keys in the whole history of git (`python -m school release secrets`).

| Round | Calls | Attempts | Time | New |
|---|---|---|---|---|
| full, the modules that are new since 27 December: um, library, st, home (te and sm have pages only) | 54, 1 WebSocket | 12,814 | 156 s | nothing |
| full, um again (now the attack knows who may use its calls) with people and safety | 80 | 7,467 | 256 s | nothing |
| quick, all 25 parts, with the work of all builders of 1 January put together (the classroom PC, attention, exercises of one's own, avatars) | 433, 1 WebSocket | 5,567 | 373 s | nothing |

No answer 500 or above. Each round: without sign-in, every wrong role, ids of the other school, ids that do not exist, hostile texts, bodies just above what a call takes. The five files that explode (a table of 300 MB, a text and a page of 400 MB, a picture of 400 million pixels, 60,000 parts) went to every call that takes a file: each was answered in time, and the service was well afterwards.

| | Fault | Where | Danger | State |
|---|---|---|---|---|
| F3 | A Word file of less than a megabyte could take some gigabytes of memory and many minutes while it was read, and with it the service of every school. Nothing was read or changed. Measured on a small scale (7 MB unpacked: 81 MB of memory); up to 300 MB unpacked were let in. | `knowledge/read.py` (module 4), used by the library too | medium | closed 1 Jan 2027: it reads one paragraph after the other, with limits for paragraphs, for boxes in boxes and for the time, and two files at a time (`knowledge/tests/test_bombs.py`, `school/tests/test_sealed_uploads.py`) |
| F4 | The files of a person who was deleted (books, signed forms) stayed on the disk: the functions of the modules for it were never called by anybody. | library, studio, safety | medium | closed 1 Jan 2027: the keeper looks once a day for files without a row and removes them (`safety/leaving.py`, `sweep`), with a test |
| F5 | What is left of F2. If SQL of an attacker ever ran inside the service, it could still put on another role of the service, or choose another school: the database believes the service which school asks. It cannot become the owner, switch a wall off or change the log unseen. No call let SQL in, in three rounds. | [core], `school/db.py` | medium | open: a decision of the owner. Either it is accepted for the first schools, or each role gets a login and a program of its own (more programs and more memory) |
| F6 | In a school that is closed or an account that is locked, a call that takes a file said "This cannot be read." instead of the reason. | [core], `school/limits.py` | low | closed 1 Jan 2027, with a test; found by the builder of the classroom PC |
| F7 | The office could not end the sign-in of somebody whose tablet or password was stolen: only the person could, and the old password went on working beside a new card. | people | medium | closed 1 Jan 2027: "Stop" on the page of who can sign in, with a test |

**Orders hidden in books.** Without a language model an order in a book is only a sentence that stands there: nothing obeys it. The worst that can happen is that the AI teacher reads it out, when a question fits it. With a language model (prepared by module 4, switched off) the passages go in as data, sentences that are orders are left out, and what comes back is only said when it stands in the book. Left to do by module 4: the search without a model leaves such sentences out too.

**The service of the avatars** (module 1, `trainer/`), in practice mode with an empty data folder of its own: 1,711 hostile calls (foreign pages and host names, 19 hostile values as id, file, name, place and in every body, ranges, JSON in JSON a hundred thousand times, a picture of 400 million pixels, a zip of 2 GB in 2 MB, 60,000 names in one zip, a zip that leads out of its folder). No answer 500, nothing slower than 5 seconds, nothing outside its folder was given out or written. Not called: `/places`, and `/places/stop-all` only from foreign pages, because they ask the providers of rented machines.

**Keys in the history of git**: 6,626 versions of files in every branch. None. (One place looked like one: an invented key in a test of module 1, the alphabet in order.)

**Packages with known holes**: the internet has to be asked (`pip-audit`, `npm audit`). The workflow is in the repository (`.github/workflows/security.yml`, every Monday night and by hand); no run of it was seen until 2 January 2027. Start it once by hand and read what it says. Looked up by hand on 2 January 2027 in the same public lists: no known hole in the packages of the school (`school/requirements.txt`) and of the pages (`npm audit`, also of what only builds them). In the avatars' lists: `pillow` 13.0.0 (no repaired version yet), `pocketsphinx` 5.0.4 (repaired in 5.1.1; `backend/` only), so these two steps of the weekly check will be red; and many in the lists for rented cards, which the check does not read (`diffusers` 0.35.1, `transformers` 4.57.3, `torch` 2.9.1, `vllm` 0.14.0): no machine of theirs may be reachable from outside.

Not attacked: a real server behind a real proxy, the live call of the website (`backend/`, a product of its own), the classroom PC (module 9, being built now; its code was read and the remarks went to its builder), and everything a company for penetration tests would do by hand.
