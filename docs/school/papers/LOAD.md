# How many students at once

Measured on 1 January 2027 by program: `python -m school.load`. Invented students sign in with a password, go into the lesson, get the board live, raise the hand, ask, and answer a quiz; one teacher and one big screen for each class of 30; every page measures its line, as the real one does. No language model, no live face, no real voice: those have their own limits.

**On a busy laptop.** i7-1165G7, 4 cores, 15.7 GB. Service, database and all students ran on it together, and four other programs were built and tested beside them: the processor was 39 to 98 percent busy before each run began, and 100 percent in all of them. So the milliseconds are too high, and the number of students that fits is too low. They have to be measured again on a quiet laptop and then on the server. Compare the runs with each other, not with a server.

## The short answer

- **One class of 30:** no difficulty at all. The service needed 0.18 processors, half of all calls were answered within 14 ms.
- **60 students in two classes:** good, on one copy.
- **300 students in ten classes, all at the same minute:** nothing was lost and nobody was refused, but this laptop was full: half of all calls within 0.24 to 0.29 s, and one in twenty took longer than 2.2 to 5.1 s. With two copies 0.08 to 0.23 s and 2.5 to 3.4 s, although service, database and students shared the same four cores. Before the changes of this page it was 2.5 s and 13 s, measured once. From run to run the numbers differ up to three times, so take them as a size, not as a value.
- **1,000 students:** not tried. Calculated from these numbers: about six copies at their limit, ten to be comfortable, so more than one server or fewer calls for each student (5 and 6 below).
- **The morning is harder than the lesson:** a whole school that signs in at once waits for its passwords (3 below).

## The runs

| Students | Copies of the service | Program | Began | Calls a second | All calls | Button of the teacher until the screen | Raise the hand | Sign in | Processors | Lines to the database | Mistakes |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 1 | as it was | 13:11 | 26 | 23 / 194 | 92 / 384 | 99 / 400 | 995 / 1,176 | 0.9 | 40 | 0 |
| 30 | 1 | with one look for a class | 13:13 | 26 | 14 / 62 | 34 / 78 | 26 / 81 | 1,236 / 1,684 | 0.18 | 13 | 0 |
| 60 | 1 | with one look for a class | 13:31 | 51 | 24 / 291 | 74 / 435 | 38 / 116 | 1,072 / 1,406 | 0.49 | 29 | 0 |
| 300 | 1 | as it was | 14:21 | 83 | 2,501 / 12,954 | 39,492 / 46,077 | 12,307 / 15,185 | 2,019 / 3,582 | 1.49 | 40 | 0 |
| 300 | 1 | with the changes of this page | 14:12 | 148 | 238 / 5,126 | 1,738 / 7,332 | 1,770 / 4,965 | 3,991 / 6,981 | 1.41 | 36 | 0 |
| 300 | 2 | with the changes of this page | 14:17 | 168 | 78 / 2,829 | 515 / 2,296 | 486 / 3,554 | 1,339 / 2,824 | 1.84 | 42 | 1 |

One lesson lasted 2 minutes (1 minute with 60 students). In the first three runs each invented browser had one line to the service, in the others six, as a real one. That touches only the page of the teacher, which asks many things at once. The one mistake was a connection that Windows refused in a moment with very many new ones; a page asks again.

Every row above is **one** run. With 300 students there were four more, all with the changes of this page, but with the load program as it was before 14:11 (one line for each browser, so the teacher's button waits too long in them and is left out here):

| Copies | Began | Calls a second | All calls | Raise the hand | Sign in | |
|---:|---|---:|---:|---:|---:|---|
| 1 | 13:51 | 152 | 285 / 2,207 | 608 / 2,044 | 2,098 / 4,619 | |
| 1 | 13:56 | 93 | 540 / 4,112 | 3,658 / 4,671 | 2,180 / 8,154 | a trial with ten threads; it stopped itself when less than 1.5 GB were free, so it does not count |
| 2 | 14:00 | 141 | 234 / 3,393 | 665 / 3,633 | 1,670 / 4,544 | |
| 2 | 14:07 | 165 | 172 / 2,523 | 360 / 2,064 | 3,446 / 7,836 | a lesson of 1.5 minutes |

The run "as it was" began on the quietest laptop of all (39 percent busy; the others 54 to 90), so that did not speak for the changes. After these runs one small thing in the live line changed (the last screen closes the room of its class); with it only 30 students on two copies were tried, half a minute, 14:32: 14 / 115 ms, no mistake.

With the settings of a server, 60 students on two copies (13:46): all calls 12 / 132 ms, but a sign-in 12,916 / 24,808 ms. Why, and what was done: see 3 below.

What stands where after a run: every call by its name, in a table and as JSON (`--write`).

Milliseconds: in the middle / 95 of 100 were quicker. "Processors": how many the service used in the middle of the run. One copy of the service can use little more than one, whatever the computer has: that is the ceiling.

## The ceilings, one by one

**1. One copy of the service has one processor.** Python does one thing at a time in one process. About 150 calls a second were the most here, and a class makes nearly one call a second for each student. So 60 students are well served by one copy on this busy laptop (measured), about 100 should be (calculated), and with 300 everything still arrives, but most calls of a lesson take one to two seconds.
*Change:* more copies, `SCHOOL_COPIES` in [SERVER.md](SERVER.md). They need the new live line (2), because before only one copy could be there.

**2. The live line asked the database once for every screen.** Each message rang for 32 screens, and each of them looked by itself: 0.9 processors and all 40 lines to the database for one class.
*Changed:* one look for a class serves all its screens, and the database itself calls out a new message to all copies (`school/modules/classroom/live.py`). The same class now needs 0.18 processors and 13 lines. Tests: `classroom/tests/test_rooms.py`.

**3. A password costs a whole processor and 134 MB, on purpose.** On a server the work is four times that of a PC. Here it took 2.2 s alone and 4 s when four came together: one sign-in a second. Forty at once, as many as the service has threads, would take 5.4 GB, more than its container has, and no other call would be answered.
*Changed:* at most four at once in each copy; the others wait and hold neither a thread nor memory (`people/api.py`, `AT_ONCE`, test `people/tests/test_at_once.py`). With it 62 people signed in on two copies within 27 s, and all other calls stayed at 12 ms in the middle. *What is left:* a school of 300 that signs in at eight o'clock needs about 300 times one password, divided by what the server can do. Measure it there first. If it is too slow: more processors, or a session that lasts the day (today it ends after 2 hours without use), or less work for a password. The last two are a decision about safety.

**4. Every call asked the database too often before its own work:** who is this, may this school in, is the session too old, each with its own way there and back.
*Changed:* the rule of the school about old sessions is asked together with the session, and a line is cleaned in one trip instead of two (`um/gate.py`, `people/api.py`, `db.py`). "Who am I": 8.6 ms of processor before, 6.9 ms after; the start page 12.1 and 10.6 ms. Measured on both versions at the same time, 1,200 calls each, in turn.

**5. Half of all calls only measure the line.** Every open page asks `/box/ping` every 2.5 seconds: 2 ms of processor each.
*Changed:* it needs no thread any more (`box/api.py`). *Not changed, a proposal:* every 5 seconds while all is well (`frontend/src/school/modules/box/line.ts`, `beat`: `2500` becomes `5000`). Then "Offline" appears up to 2.5 seconds later, so whoever owns that page decides.

**6. The teacher's page loads the whole class again with every hand.** Ten classes: 1,840 times in two minutes. When many raise the hand at once, the teacher's own button waits behind these calls.
*Changed since (2 January 2027: also for the questions and the answers to a quiz):* one load at a time, and what comes meanwhile is one load more (`oneByOne` in `kit/api.ts`, used in `te/Live.tsx` and `classroom/pages.tsx`). Not measured again.

**7. Lines to the database.** Each copy opens up to 40, and one more that listens. 37 were used with 300 students. The database of the server allows 360: enough for four copies and four new ones beside them during an update; a test counts that.

**8. Reading calls in Python.** The service reads HTTP with a part written in Python, because the faster one (`httptools`, and `uvloop` on Linux) is not installed. It is a new package, so it needs a yes. What it brings is not measured.

## How to run it

```
python -m school.load --students 30 --minutes 2
python -m school.load --students 300 --minutes 2 --copies 2 --write numbers.json
```

It makes a database and a service of its own and deletes both at the end. With 300 students or more it does not begin below 3 GB of free memory, and it stops when less than 1.5 GB are free. One run at a time.

With `--cuts 24` somebody loses the line 24 times at a random moment, for half a second to twelve: one student, five, the teacher, the board or everybody. Afterwards it is counted in the database: nothing lost, nothing twice. `--seed` gives the same moments again. The calls that were cut stand in the table as "cut"; they are no faults. The run of 2 January 2027 stands in [the status of module 2](../status/M02.md) at 2.7.

It never loads another computer. For a new server before its first school, and only by somebody who may do that:

```
python -m school.load --to https://school.example.com/school-api --people people.json --other-computer school.example.com
```

`people.json` is what `python -m school.load.data 300` printed on that server. That way through the server in front was not tried yet.

## Not measured

- Two hours with several classes (M15, 15.3): the longest run here had a lesson of 2 minutes.
- 1,000 students: one laptop cannot play them and serve them at the same time.
- Anything with a real teacher's model, a real voice or a live face; the camera; a real browser. A page in a browser needs more than its calls.
- Linux. There the service can use a faster reader of calls, see above.
