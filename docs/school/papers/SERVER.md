# The school on a server: first start, updates, the way back, and when something is wrong

For whoever sets up and looks after the server. Written on 1 January 2027. **Nothing on this page has run on a server yet.** What was tried and what was not stands at the end. What a server needs to be *safe* (the settings, the keys, the headers) stands in [security/SERVER.md](../security/SERVER.md); this page builds on it and says how it is *run*.

All files lie in `deploy/school`. There is no password and no key in any of them.

## What runs

| Container | What | Sees | Reached from |
|---|---|---|---|
| `front` | Caddy: https with a certificate that it gets and renews by itself, http only leads to https, the pages, the headers | the pages, its certificates | the internet, ports 80 and 443. The only one |
| `blue`, `green` | the service, `python -m school serve`. Between updates only one of the two runs, in 1 to 4 copies | the files, the database with the login that owns nothing, the second place **to read** | only `front` |
| `keeper` | `python -m school keeper`: the nightly copy, its proof, the work of the night | the files, the database with both logins, the second place | nobody |
| `database` | PostgreSQL 16 | its own folder | only through a socket on the machine, with a password. It has no network at all |
| `tables`, `lay-pages` | once before each new version: builds the tables, lays out the pages | | |

Every container: a user who is not root, nothing of its program can be written, no rights of the system, a limit for memory and processes, 50 MB of log at most. What ends is started again by Docker; what hangs is started again by `server.py mend` (a clock, below).

## What the server must be

- Linux with Docker (Compose 2.24 or newer) and Python 3.10 or newer. No other program.
- Ports 80 and 443 open, everything else closed; the login of the administrators with a key only.
- The name of the server (for example `school.example.com`) points to it. Without that there is no certificate.
- The disk is encrypted.
- **A second place** for the copies, mounted as a folder: another machine or a storage of another provider. It belongs to the user number 10001.
- Size, as a first guess until a server was measured: 4 processors, 8 GB memory, 80 GB disk. What a class needs stands in [LOAD.md](LOAD.md).

Which provider and which country is the owner's decision, and so is the day.

## The first start

As root on the server, in a folder with this repository, for example `/opt/uavatar`:

```
python3 deploy/school/server.py first --host school.example.com --backup /mnt/second-place
```

It builds the image (this loads Python, Node, PostgreSQL and Caddy from the internet: about 2 GB, a guess), makes the passwords and the four keys into `/etc/school` (readable only for root, nobody sees them), starts the database, builds the tables, starts the service, the keeper and the server in front, and looks through the front door. If it breaks off, say the same command again: it goes on with the same passwords.

**Then at once:** keep `SCHOOL_BACKUP_KEY` out of `/etc/school/keeper.env` a second time in another place. Without it no copy ever comes back.

After that the list "Before the first school" in [security/SERVER.md](../security/SERVER.md).

The two clocks:

```
cp deploy/school/clocks/* /etc/systemd/system/
systemctl enable --now school-mend.timer          # on the server
systemctl enable --now school-watch.timer         # better on another machine, see below
```

## An update

```
git pull
python3 deploy/school/server.py update
```

| Step | What | If it fails |
|---|---|---|
| build | the new version as an image | nobody notices |
| backup | a sealed copy of everything | no copy, no update |
| tables | the new tables, each file whole or not at all | the old version goes on |
| start | the new version beside the old one | it is taken away again |
| check | three questions to each new copy: is it there, does it know that nobody has signed in, does the database give a wrong name its no | it is taken away again |
| change over | the server in front sends everybody to the new one; no line is cut by it | the old one goes on |
| look | from outside through https, three good answers in a row | **everybody is sent back to the old one, by itself** |
| after | the old one ends after 20 seconds; the pages open their line again by themselves and get what they missed | |

It does not start while a lesson runs (`--while-classes-run` if it has to: a live face and a spoken answer stop for a moment, everything else goes on). Every step stands in `/etc/school/record/updates.jsonl`; UAvatar's admin reads it with `GET /machines/updates`. A page for it is not built yet.

**Back by hand**, when a fault is found later: `python3 deploy/school/server.py back`. It takes the version before, with the data of now.

**What neither way does:** bring back old data. New tables stay when the program goes back. So a change of the tables must always fit the version before it too: new tables and columns only, nothing taken away or given another name in the same update. If that was ever broken, the copy of step 2 comes back by hand (`python -m school restore`), and what was written since is lost.

## More than one copy of the service

`SCHOOL_COPIES` in `/etc/school/school.env`, or `--copies` at the first start. Everything that counts lies in the database. What only one copy knows, and what follows from it:

| What | Where | With several copies |
|---|---|---|
| Which screens are open, pictures of the live face | `classroom/live.py` `_bells`, `push` | the server in front sends everything of one lesson to the same copy (`X-School-Lesson` in the Caddyfile). Messages are heard in every copy, through the database |
| Tickets for the live line | were in `classroom/live.py` `_tickets`, now the table `classroom.ticket` | any copy gives one, any copy takes it |
| The sentence that he says just now, his line to the face | `classroom/bridge.py` `_sounds`, `_lines` | the same copy. When it ends, the face comes back with the next "go on" of the teacher |
| The teacher's own board | `classroom/helps.py` `_boards` | the same copy. Lost when it ends in the middle of a take-over |
| The last word of a reminder, the script of a lesson, what he follows | `classroom/remind.py` `_last`, `classroom/api.py` `_scripts`, `classroom/voice.py` `_following`, `classroom/teacher.py` | only a memory to be quicker, or the same copy |
| How often a student may hold "Ask" | `classroom/api.py` `_speaking` | the same copy |
| What a camera counts, who looks away | `camera/api.py` `NOW`, `camera/attention.py` `NOW` | reading and the students' own word go to the same copy. So does the counting device since 2 January 2027: its address names the lesson (`PUT /camera/sessions/{id}/count`). The old address by class stays for pages that were open before; with more than one copy its numbers may reach the wrong one until the page is loaded again |
| How many demo classes one visitor begins | `professions/visits.py` `_begun` | so many times the limit. Harmless |
| Who a school may let in, for 5 seconds | `um/gate.py` `_kept` | a stop of a school reaches the other copy 5 seconds later, as today |
| Steps of a sign-in at Moodle | `links/lti.py` (keys for some minutes), `links/aside.py` | read again by each copy |
| Marking of formulas | `learning/worker.py` `_held` | two marking programs for each copy |
| The looks at the services | `machines/watch.py` `_before`, `machines/keep.py` | every copy looks, so the counts of a day are higher; the share stays right |
| Places for graphics cards | nothing in the memory: `machines/places.py` keeps all in the database, and one copy at a time does the work | fits |
| Work of the day, letters of the evening | `learning/daily.py`, `reports/evening.py` | a lock and a rule in the database see to it that it is done once |

Two copies side by side on one database were tried on the laptop ([LOAD.md](LOAD.md)).

## Places for graphics cards

The live face of a class needs a card. `school/modules/machines/places.py` has a queue and limits for it: a card starts only when the operator has switched it on and typed a price and limits for an hour, a day and a month; when a class asks; and when a place is free. It ends when the lesson is over, when nobody looks for some minutes, when it was too long, when a limit is reached, or by hand. A class without a place goes on without the live face and sees "waiting".

Today only a **stand-in** can be chosen, and only on a PC. Whoever connects real cards writes one class with `start`, `stop`, `running` (`Provider` there) and sees to it that a card ends by itself after the longest time and after silence, also when this server is gone. That needs the owner's yes.

## The watchman

`deploy/school/watcher.py` looks from outside: does the service answer and how fast, is the page there, does http lead to https, how many days the certificate has, how full the disk is, how old the last copy and its last proof are. It needs no login. Settings in `/etc/school-watch.json`; an example stands at the top of the file.

It writes `state.json` (how everything is now) and `changes.log` (a line for each change). Mails only if an address and a mail server are named there. **Let it run on another machine than the server**, for example where the copies lie: a server that is gone cannot say so itself. And look once a week whether `state.json` is fresh: nobody watches the watchman.

## When something is wrong

| It says | Look | Do |
|---|---|---|
| service: does not answer | `server.py state` | `server.py mend`. If it stays so after an update: `server.py back` |
| pages: answers with something else | does the name still point to this server? | the name at your provider |
| certificate: ends in … days | `docker logs school-front-1` | port 80 must be open from the internet, the name must point here |
| disk: only … free | `docker system df` | `docker image prune`; then a larger disk |
| last copy: … hours old | UMaster → UAvatar → Security and log | is the second place mounted? `docker logs school-keeper-1` |
| proof of a copy: … | the same | `docker compose … exec keeper python -m school backup prove` |
| only https: … | somebody changed the Caddyfile | `git status` in the folder |
| A class does not get the live face of the AI teacher | UMaster, page "Servers and GPUs": is there a place, is a limit reached, does the card answer? | Nothing in the class: it goes on without the live face. No card is connected to the school's server yet; for a card of the trainer see [GPU-RUNBOOK.md](../../GPU-RUNBOOK.md), part "Stop" first |
| A key is lost (nobody else has it) | `/etc/school/service.env`, `/etc/school/keeper.env` and the second place of `SCHOOL_BACKUP_KEY` | Every key except `SCHOOL_BACKUP_KEY` stands in both files: take it from the other one. Both gone: with a new `SCHOOL_KEY` the staff sets the phone app up once more; without the old `SCHOOL_FILE_KEY` the files that people brought never open again. `SCHOOL_BACKUP_KEY` gone in both places: a new one and a copy **at once**; the copies made before never open again |
| A key was seen by somebody | | [security/INCIDENTS.md](../security/INCIDENTS.md), part 4 |
| Somebody signed in who should not, or data is lost | | [security/INCIDENTS.md](../security/INCIDENTS.md), parts 1 to 3 |

A whole server is lost: a new one, `server.py first`, then bring the copy back with `python -m school restore --into-database` and the kept `SCHOOL_BACKUP_KEY` ([security/SERVER.md](../security/SERVER.md)).

## What was tried, and what was not

| | |
|---|---|
| **Not built, not started** | The images, the containers, Caddy, a certificate, Linux. On this laptop the program of Docker does not run, nothing was downloaded for it, and no server was touched |
| Read by program | `docker compose config` takes the compose file. A test reads that every path, port, user, setting and command in these files exists and fits the others, and that `python -m school server` names nothing any more with what the first start writes |
| Not even read by a program | The Caddyfile: Caddy is not on this laptop. Its lines are written from memory. Run `caddy validate` before the first start |
| Tried with a made-up Docker | First start, update, every way to fail, the way back: `deploy/school/tests/test_update.py` |
| Tried against a website, a certificate and a mail server of the test | The watchman: `deploy/school/tests/test_watcher.py` |
| Tried for real on the laptop | Two copies of the service on one database, the ticket of one opening the line of the other |

Before the first real start: take the newest fixed versions of `postgres:16`, `python:3.12`, `node:22`, `caddy:2` and write their digests into the files, so that every build is the same.
