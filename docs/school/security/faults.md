# Faults found by the security test of module 14

While a fault is open, the exact way in stands only in the test that repeats it (`python -m school test safety -k attack`, or `-k walls`), not here: the repository is public. Danger: high (data of another school or of a person can be read or changed), medium (it needs a second fault first), low (an error answer, nothing is read or changed).

## Round 1, 27 December 2026 (task 14.3, first round)

Attacked: every call of the service on `main` that day, found by itself in `/openapi.json`: 81 calls of the parts classroom (M02), people (M03), knowledge (M04), languages (M07), pattern and the core, and safety (M14). As nobody, as student, teacher, parent and office of one practice school, and as UAvatar's admin; with the other school's ids, with ids that do not exist, with the caller's own ids, and with hostile input (SQL, a script, a formula for Excel, a path, a NUL byte, Unicode tricks, empty, spaces, 300,000 signs, numbers that are too large); every body above 1 MB. Also the walls of the database directly, for every table. The full round: 15,829 attempts in 20 minutes.

| | Fault | Where | Danger | State |
|---|---|---|---|---|
| F1 | A text with a NUL byte reached PostgreSQL, which refuses it, and the service answered 500 "mistake" instead of 422. Nothing was read or changed. | [core] (every module that stores text) | low | closed 27 Dec: `school/app.py` answers 422 `wrong_input` to every `psycopg.DataError`, with a test in `school/tests/test_core.py`; tried again in round 2 |
| F2 | The service logs in to the database as its owner and only then becomes `school_app`. If SQL of an attacker ever ran, it could take the owner's rights back or choose another school. No call let SQL in (81 calls, every hostile value): this is the second fence. | [core], `school/db.py`; a server needs a login of its own that is only a member of the service's roles | medium | open, known: M03 "Next", module 15 for the server |

Not a fault, on purpose:
- On a PC the sign-in page lists the practice people of both practice schools (`GET /people/ways`). On a server (`SCHOOL_LIVE=1`) the list is empty.
- `core.tombstone` has row level security switched on but not forced: a trigger writes it as the owner of the table, and `school_app` may only read the rows of its own school.

Found nothing: no call answers without a sign-in that does not say so, no answer to the people of one school holds an id, U Avatar ID, e-mail or name of the other school, no row of the other school changed, no answer is a page that a browser would run, every body above 1 MB is refused with 413, every table with a school's rows has its wall, and `school_app` has no right that it does not need.

## Round 2, 27 December 2026, afternoon (still task 14.3, first round, after the merge with nine more modules)

New in the attack: the calls and the roles that may use them are read from the app itself, so that every wrong role is tried at every call and must get 403; a call that the service's description hides is a fault; the WebSocket of the classroom without a ticket, with a wrong one and with the other school's lesson; ids of somebody else in the own school; no U Avatar ID and no e-mail of a student may stand in an answer to another student, to somebody else's parent, to the trustee or to UAvatar's admin. Module 1 is closed off: no hostile call can reach a real avatar on the same PC. The test proves itself on a module with four holes built in: it finds all four.

Attacked: 230 calls of classroom, home, knowledge, languages, learning, lessons, licences, masters, pattern, people, reports, safety, studio and the core, and 1 WebSocket. The quick round: 3,204 attempts, no answer 500 or above.

Found: nothing new. F1 did not come back.

Roles that the test cannot read from the call and so does not try one by one: `POST /knowledge/teacher/lesson` and `POST /knowledge/teacher/ask` (a key of module 1, not a person), `GET /licences/invoices/{id}` (asks in the call itself), `GET /me` (everybody).

Not attacked yet (round 3): the full round with every person and every hostile value on the new modules, the service of module 1 (`trainer/`, its own port and its own tests), uploads that unpack to far more than they weigh, orders hidden in books for the language model, old packages (`pip-audit`, `npm audit`), secrets in the whole history of git.
