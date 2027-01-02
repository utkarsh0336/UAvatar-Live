# Online classes: one class of 30, each at home

Written on 2 January 2027. **Written and tried with stand-ins on one PC. Proven for real: nothing yet**: no server, no LiveKit, no rented card, no real class of 30 devices.

**What is there.** Students join by code, QR or login, see one AI teacher and one board at the same second, and ask by text or voice; the teacher has the console (module 2). New: what the class waits for is said at the door, his picture can take one of two lines, an avatar has a version number, and a class goes on when something dies. Nothing is recorded; a student's voice is never stored.

**The two lines for his picture**

| | `own` (always there) | `livekit` (off) |
|---|---|---|
| Who passes it on | the service of the school, to each screen | a server of our own in the container `line` |
| State | tried with a stand-in face, 30 screens (numbers below) | the passes, the rooms and the way back were tried against a stand-in that knows only the rules. No picture has ever gone through it |
| A student may | watch, ask the AI teacher by voice | also speak to the class, when the teacher allows it and the parents agreed to the voice |

If LiveKit is away or sends no picture for 4 seconds, every page takes the own line by itself.

**Start LiveKit** (only when it is loaded, see below). As root, beside the settings of [SERVER.md](SERVER.md): fill `/etc/school/line.env` and `line-server.env` after the two examples in `deploy/school` (the secret: `openssl rand -hex 32`), open the ports 7881/tcp and 7882/udp, then `docker compose --env-file /etc/school/school.env --env-file /etc/school/versions.env -f deploy/school/compose.yml --profile line up -d line`, and, when no class runs, the same with `--profile blue up -d blue` (or `green`: the one that runs), so that the service reads `line.env`. The page `#/online` of UAvatar's admin says "Works" or "No answer".
**Stop it:** the same line with `stop line`. The classes go on. For good: take `SCHOOL_LINE` out of `line.env` and start the service once more, as above.

**A new version of an avatar, and back.** On the PC of the trainer `python -m trainer.package make eitan --note "new voice"` and `send eitan 3 eitan-3.zip`; on the computer that gives the classes `take eitan-3.zip` and, between two lessons, `use eitan 3`. Back: `back eitan`. Every file is compared with its checksum; half a package is never used. The program itself: `server.py update` and `server.py back`.

**When something fails**

| What | The class | What to do |
|---|---|---|
| The rented card, or the avatar's service | voice and board go on at once, his films stand in; the face comes back by itself | nothing; the page "Servers and GPUs" shows it |
| The limit of money | the same; the page says that the time for live faces is used up | raise the limit, or wait |
| The service of the school | every page finds its line again, the lesson stands at the same second | nothing; Docker starts it again |
| The line of one student | only this student waits; the page comes back at the right second | nothing |
| LiveKit | the own line | `docker compose ... logs line` |

**Numbers** (2 January 2027, 13:58 IST, one PC with 32 GB, a stand-in face and invented money; not a proof for a server). 30 students, a lesson of 20 minutes, then a second class of 30: **passed**. 31,153 calls, middle 5 ms, 95 of 100 within 23 ms; 3 were refused in the 4 seconds in which the service itself lay dead. The service used 0.15 of a processor in the middle and 238 MB; his pictures were 35 megabits a second for the 30 screens together. Five accidents, and after each the lesson was 0 s off and no screen was lost:

| Minute | What happened | Lines back after | His face back after |
| ---: | --- | ---: | ---: |
| 3.4 | the line of one student broke | 0.6 s | 0.6 s |
| 6.7 | the rented card was gone (the next stand-in was there at once) | stayed | 0.1 s |
| 10.0 | the avatar's service was killed | stayed | 1.6 s |
| 13.4 | the money for faces was used up, then the limit was raised | stayed | 16.2 s |
| 16.7 | the school's service was killed | 4.0 s | 4.0 s |

The minutes that a real card needs to start are in none of these numbers. An earlier try the same morning stopped itself after 8 minutes, because other work had left the PC less than 1.5 GB of memory. Again: `python -m school.load --students 30 --minutes 20 --face --accidents --then 30` (about 24 minutes, at least 4 GB free, nothing else running; it ends with 0 only when everything was good).

**What has to be loaded for LiveKit** (from memory, none of it checked here; all free, Apache-2.0 if not said): the server `livekit/livekit-server` 1.9 (container, about 60 MB, Docker Hub); `livekit-client` 2 for the browser (npm, about 0.5 MB, its file goes to `frontend/public/livekit/livekit-client.esm.mjs`); `livekit` 1 for Python (PyPI, about 15 MB) and `Pillow` 12 (PyPI, about 7 MB, MIT-CMU) in `school/requirements.txt`. Then, before any class: compare `livekit.yaml`, the passes and the calls with this version, and see one picture on a phone in a strict network. There is no TURN: behind a firewall that lets only port 443 out, a page stays on the own line.

**What it cannot promise.** A real card needs minutes to start, and a new one after a death too: the class goes on, the face comes later. How a class looks on 30 real lines at home, and how many classes one server carries, has to be measured there.
