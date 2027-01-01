# Pull the plug: what was tried and what came out

1 January 2027, on one laptop, by program. The students are invented, the lesson is the practice lesson, the AI teacher's files are an invented folder. No real cable was pulled and no real school was there: that is still to be done with the owner.

## The question

A class is running on a classroom PC and the internet goes away. Does the class go on, and is everything in the school's place on the internet afterwards: nothing lost, nothing twice?

## How it is tried

`python -m school.boxed.plug --seed 3 --seconds 120` does all of it. Another seed is another order of cuts.

- The centre (the school's place on the internet) and the box (the classroom PC) are two programs, each with its own database, on one laptop.
- Between them runs a small program that plays the line: good, cut, slow (24 kB a second, half a second late), lossy (every second connection breaks somewhere), and "deaf" (the question arrives, the answer does not). It changes at random moments.
- Thirty students and a teacher sign in at the box with passwords. The line is already cut then. The lesson begins, the students come in, raise and lower hands, ask questions and answer a quiz.
- In the middle of the class the box is killed hard, as if somebody had pulled its power, and started again. The students' devices keep what they do meanwhile, as the real page does.
- After the lesson has ended the line becomes good and stays so.
- Then two comparisons. First: everything for which a student was told "yes" stands in a list that the test keeps itself, and has to be in the centre exactly once. Second: both databases are compared row by row, in all tables that a class writes (16 in the last run).

## The runs

| | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Seed | 1 | 2 | 2 | 3 | 4 | 5 |
| Length of the class, seconds | 40 | 70 | 120 | 120 | 120 | 120 |
| States of the line, one after the other | 5 | 9 | 13 | 12 | 22 | 11 |
| Connections that broke on the way | 3 | 4 | 5 | 8 | 6 | 4 |
| Times that somebody was told "yes" | 110 | 437 | 524 | 535 | 852 | 478 |
| Rows that waited when the lesson ended | 246 | 432 | 94 | 349 | 535 | 4 |
| Seconds until all of it was in the centre | 8.2 | 10.7 | 7.2 | 20.0 | 31.5 | 2.3 |
| Rows sent a second time and stored once | 0 | 187 | 36 | 0 | 265 | 92 |
| Rows of the lesson in the box / in the centre | 262 / 262 | 658 / 658 | 758 / 758 | 777 / 777 | 1,038 / 1,038 | 666 / 666 |
| Rows that differ | 0 | 0 | 0 | 0 | 0 | 0 |
| Seconds from the kill until the box ran again | 27.7 | 27.1 | 42.0 | 59.7 | 16.8 | 76.0 |
| Against the list of the test | 1 too many | **3 wrong** | all right | all right | all right | all right |

Also right in all six: the 29 files of the lesson were the same on both sides and no private file was among them; a name that the office changed during the cut came down to the box; the chain of the log was whole; the centre refused nothing; the disk of the box was sealed after the kill and at the end.

Runs 3 to 6 are with the repaired program; run 6 was made last of all, with the program exactly as it is now.

## What the runs found

- **Run 2: three raised hands were missing.** A student raised the hand, lowered it and raised it again within ten seconds. The program took the second time for a repetition of the first. Both databases agreed with each other, and both were wrong: only the test's own list showed it. Repaired in `school/modules/classroom/offline.py`, with a test; run 3 is the same seed again, with a longer class.
- **Run 1: one question "too many"** was a fault of the test. The question had been saved, and the kill cut off the "yes". The invented student did not ask again with the same number, as the real page does. They do now.
- **The first installed box did not start.** A file was missing in the packed folder. Three reading calls also missed files. Both are repaired, and a test now opens the packed program without the rest of the project beside it.
- **One line of the log was refused by the centre**: who had looked at a report while sitting at the box. And the count of refused calls stayed on the box. Both arrive now, and a test opens everything that a teacher can open on a box.

## How quickly the box answered

In runs 3 to 6 half of the answers came within 30 to 313 thousandths of a second, 95 of 100 within 1.4 to 4.7 seconds, and the slowest took 14.8 seconds. The laptop was fully busy with other work all the time, and centre, box, line and thirty students ran on it together. So these numbers say nothing about a quiet classroom PC. That has to be measured there.

## Installing, tried the same day

From the packed folder (6,215 files, 246 MB; packing took about one minute), on the same laptop, with the Python and the PostgreSQL of the folder and none of the project:

- a wrong code is refused in one sentence; the right one joins; the script took 23 seconds the first time and 5 the second;
- the box had its class and its lesson 30 seconds after the script; a second start took 19 seconds;
- `look`, `sync`, `stop` and `install.ps1 -Remove` did what they say; afterwards nothing was left in the folder or in the start menu;
- removing is refused while nobody knows whether something still waits; taking it away took 66 seconds.

These are the numbers of the last try, with the repaired folder. On that box a teacher and a student then opened every reading address that needs no number: none of them failed.

## In the browser

In Chrome, with practice people: a class page with a cut line (English, Hebrew and Arabic), a student at home who answers a quiz that was never begun with a line (English, Hebrew, Arabic), and the page of a box with and without internet. What was given without a line arrived once.

## Not tried

- The real cable, a real router, a school's network, a whole school day.
- A clean Windows PC, and the goal "set up in under an hour" with a clock.
- Tablets or phones of the room at the classroom PC: it needs a certificate first.
- Two classroom PCs at once, more than thirty students, browsers other than Chrome.
- Counting with the camera without internet.
- The new class page on a slow or lossy line in the browser; only the cut line was tried there.

## The list for the day with the owner

1. Classroom PC on, class planned, `box.cmd look` says that nothing is missing.
2. Begin the lesson. After five minutes pull the cable.
3. Ten minutes of class: questions, hands, a quiz. The page says "No internet. The class goes on here."
4. End the lesson, still without the cable.
5. Cable in. `box.cmd look` says "Still waiting: 0 rows" after about a minute.
6. Open the lesson in the school's place: the same students, questions and answers.
