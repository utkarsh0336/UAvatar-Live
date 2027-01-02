# What the school needs, and what was measured

Written on 1 January 2027. "Needed" is what we aim at. Fixed are only the 2 to 4 seconds for an answer, the 300 ms of the pages and the 99.5 %; everything else is a proposal that the owner may change. "Measured" stands only where somebody measured it, with the day and the computer. **The laptop** is an i7-1165G7 (4 cores, 15.7 GB) on which four other programs were built and tested at the same time: its processor was 39 to 98 percent busy before each run with many students, and 100 percent in all of them. So its numbers are worse than those of a quiet computer, and they say nothing about a server. **No number on this page comes from a server.**

## The teacher

| What | Needed | Measured | When, where, how |
|---|---|---|---|
| The answer to a written question begins | within 2 to 4 s | 0.1 to 0.3 s, **with the practice teacher** (fixed answers, no language model) | 1 Jan 2027, laptop |
| The answer to a spoken question is heard | within 2 to 4 s | 1.5 to 2.8 s, **with the practice voice** and a recorded question | 1 Jan 2027, laptop |
| The same with the real teacher | within 2 to 4 s | not measured in a class. In the trainer on the desktop: the first ready sentence at once, the answer itself after 6.2 s in the middle, 13.5 s at most: too slow on that card | Dec 2026, desktop, [avatar-trainer/STATUS.md](../../avatar-trainer/STATUS.md) |
| The live face appears after the question | within 3 s | 2.5 to 2.9 s, **with the drawn practice face** | 1 Jan 2027, laptop |
| Lips and voice | at most 100 ms apart | at most 52 ms, with the stand-in face in recordings of the trainer's page; in a class with a real face: not measured | Dec 2026, desktop |
| Pictures of the live face | 25 in a second | 24.6 to 25.1 in the public call (another program, a rented card); in a class: not measured | 31 Dec 2026 |
| A card for a live face is there | not decided; the class goes on without it | not measured: only the stand-in was used | |

## The pages

Two numbers: in the middle, and 95 of 100 were quicker.

| What | Needed | Measured | When, where, how |
|---|---|---|---|
| A call of a page is answered | within 300 ms | 30 students: 14 ms in the middle, 62 ms for 95 of 100. 60 students: 24 and 291 ms. 300 students: 238 to 285 ms and 2.2 to 5.1 s on one copy of the service (two runs), 78 to 234 ms and 2.5 to 3.4 s on two (three runs) | 1 Jan 2027, laptop, all students and the database on it too, [LOAD.md](LOAD.md) |
| From the teacher's button to every screen | within 500 ms | 30 students: 34 and 78 ms. 300 students: 1.7 and 7.3 s on one copy, 0.5 and 2.3 s on two, each measured once | the same |
| The start page | within 1 s | its largest call: 72 and 114 ms with 30 students. A whole page in a browser: not measured | the same |
| Signing in | within 3 s | 1.2 and 1.7 s with the lighter passwords of a PC. With the settings of a server and 60 people within 20 s: 12.9 and 24.8 s, **too slow here**. On a server: not measured | the same |
| Students at once in one class | 30 | 30, nothing wrong in 3,499 calls. Online for 20 minutes with five accidents: nothing lost, 3 of 31,153 calls refused while the service lay dead | 1 Jan 2027, laptop; 2 Jan 2027, desktop, [ONLINE.md](ONLINE.md) |
| Students at once in all | not decided | 300 in ten classes: everything arrived, too slow on one laptop. 1,000: not tried | the same |

## Safety of the work

| What | Needed | Measured | When, where, how |
|---|---|---|---|
| The service is there | 99.5 % of the school hours | not measured. The share of good answers of each day stands in UMaster, System Health, but it counts only while the service runs. The watchman counts from outside once there is a server | |
| A service that ended comes back | within 1 minute | 9.7 s; 40 answers and 20 raised hands were all kept | 1 Jan 2027, laptop, ended in the middle of a lesson |
| An answer is never lost without internet | none | none in the last four runs with the plug pulled by program. The second run lost three raised hands; that was repaired the same day | 1 Jan 2027, laptop, [OFFLINE-TEST.md](OFFLINE-TEST.md) |
| A copy of everything | every night, at most 24 h old | 35 s for 707 MB of practice data | 1 Jan 2027, laptop |
| Everything comes back from a copy | within 1 hour | 134 s, compared with the original after 142 s. Without the time for a new server | 1 Jan 2027, laptop, 707 MB |
| An update that fails goes back by itself | within 1 minute after the change-over | not measured: only tried with a made-up Docker | [SERVER.md](SERVER.md) |
| An alarm reaches the operator | within 5 minutes | not measured. The watchman looks as often as its clock says, and mailed a stand-in of a mail server | |

## What has to be measured next

1. Everything under "The pages" once more on a quiet laptop, and then on the real server: `python -m school.load` ([LOAD.md](LOAD.md)).
2. The answer and the live face in a class with the real teacher and a real card. Needs a yes with a place and a limit.
3. The whole way back on a new server, with a clock.
