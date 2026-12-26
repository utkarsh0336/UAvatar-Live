# The plan: sixteen modules, side by side

Module 1, the Avatar Trainer, goes on in the main folder of the repository with the 18 prompts of `docs/avatar-trainer`. The other fifteen have a session each, in a worktree of its own: `.claude/worktrees/M05-quizzes`.

**The aim: everything is built, tested and tried by ten adults by 20 January 2027. Quality comes first: a task is done when every word of its "Done when" is true, not when the day is over.**

**To open sessions,** in the main folder: `school\open 3 4 2 5`. Each opens in a window of its own and begins by itself. `school\open` alone shows how far all are.

**How many at the same time:** as many as the PC and Claude's weekly limit carry. They also wait for each other, so fifteen at once would not be faster. The laptop (16 GB): four beside module 1. The desktop (32 GB): begin with six, and more if the memory allows it. When a session says that it waits or is finished, close it and open the next one of the list.

**First the first version, then the rest.** These tasks come before all others of their module, because together they are one school that works, from the sign-in to the lesson, the quiz and the report:

| Module | First |
|---|---|
| M03 | 3.1, 3.2, 3.3, 3.4, 3.7 |
| M04 | 4.1, 4.2, 4.3, 4.4, then 4.7 as soon as module 1 is ready for it |
| M02 | 2.1, 2.2, 2.3, 2.4 |
| M05 | 5.1, 5.3 |
| M07 | 7.1 |
| M06 | 6.1, 6.2 |

**Monday, 28 December 2026, 10:00 IST: the owner shows what is there.** He starts `python -m school` in the main folder and opens the pages. So by then: one task completely rather than two by half; what is not ready does not stand in the menu; the practice data looks like a real school. Write under "For the owner" in your status how he shows your part in one minute: which stand-in, which page, which three clicks.

**The other PC:** the owner writes "finish" in every window and waits for the answer. On the other PC: `git pull` in the main folder, then `school\open` with the same numbers. The sessions read their status and go on.

| Order | Module | Hours | Can begin at once | Waits later for |
|---|---|---|---|---|
| 0 | M01 Avatar Trainer | 49 | prompt 13 | the owner's yes for prompts 14 to 17 |
| 1 | [M03](modules/M03.md) School data and admin (UMaster) | 28.5 | all, one after the other | - |
| 2 | [M04](modules/M04.md) Knowledge base and lessons | 28 | 4.1 to 4.4, 4.6 | 4.5: a maths teacher; 4.7: module 1, prompt 16 |
| 3 | [M02](modules/M02.md) Live classroom | 27 | 2.1, 2.2, 2.3, 2.4 | 2.5 to 2.7: module 1, prompt 17 |
| 4 | [M05](modules/M05.md) Quizzes, exams and homework | 24 | 5.1 to 5.5 | - |
| 5 | [M07](modules/M07.md) Hebrew, Arabic, English | 18 | 7.1 | 7.2: pages of the others; 7.3 to 7.5: module 1, prompts 15 and 16 |
| 6 | [M06](modules/M06.md) Reports and progress (UTemplates) | 16 | 6.1 to 6.4 | - |
| 7 | [M13](modules/M13.md) Sofia, website, Sales, Professional | 37 | 13.1, 13.2, 13.6 | 13.3: nothing any more, prompt 12 is done; 13.7: 3.8 and 4.4 |
| 8 | [M09](modules/M09.md) Offline mode and sync | 24 | 9.1, 9.2, 9.3 | 9.4: 4.4; 9.5: module 1, prompt 17 |
| 9 | [M15](modules/M15.md) Servers, GPUs and load | 16 | 15.1 on this PC | 15.2 and 15.3: module 1, prompt 17 |
| 10 | [M11](modules/M11.md) Links to other school software | 15 | 11.1, 11.2 | 11.3: 3.2 |
| 11 | [M14](modules/M14.md) Security and privacy | 13 | 14.1, 14.3 module by module | 14.2: 15.1; the last round of 14.3: all |
| 12 | [M12](modules/M12.md) Many schools, licences, billing | 8 | both | - |
| 13 | [M08](modules/M08.md) Accessibility | 11 | 8.1, 8.2 | 8.3: pages of the others |
| 14 | [M10](modules/M10.md) Classroom camera (optional, off) | 6 | both | - |
| 15 | [M16](modules/M16.md) Acceptance, documents, trial | 11 | the table for 16.1, the plan for 16.5 | the full round of 16.1: all |

## What has to be on `main` before a task can be finished

Begin it earlier with the stand-ins of [CONTRACTS.md](CONTRACTS.md).

| Task | | After |
|---|---|---|
| 2.1 | Class session: plan, start, pause, mute, take over | 3.1 |
| 2.2 | Joining by code, QR or seat, without face recognition | 2.1 |
| 2.3 | Teacher console: questions, approve, interrupt, participation | 2.1 |
| 2.4 | Student view: speak, type, choose a picture, raise a hand | 2.1 |
| 2.5 | One big screen and one room microphone | 1.10 |
| 2.6 | Second avatar as assistant: open questions, common mistakes | 1.10, 2.3 |
| 2.7 | The class goes on after a broken line | 1.10 |
| 3.1 | Database, U Avatar IDs, strict wall between schools | - |
| 3.2 | Sign-in, four roles, two-factor for staff | 3.1 |
| 3.3 | Masters: school, year, class, subject, curriculum, timetable, devices | 3.2 |
| 3.4 | Masters: students, parents, staff (HR), avatars | 3.3 |
| 3.5 | Consent, withdrawal, data requests, deletion dates | 3.4, 14.1 |
| 3.6 | Audit log that nobody can change | 3.2 |
| 3.7 | Admin screens in the look of uavatar-live.ubossai.com | 3.4, 7.1 |
| 3.8 | Guardrails: what each avatar may teach and say | 3.4 |
| 4.1 | Upload PDF, Word, PowerPoint, pictures; versions; approval | 3.1 |
| 4.2 | Search that names the page it comes from | 4.1 |
| 4.3 | Answers only from approved material; three models compared | 4.2 |
| 4.4 | Lesson maker: from a chapter to a lesson on the board | 4.3 |
| 4.5 | First content: Class 8 Maths, ten lessons | 4.4 |
| 4.6 | Teaching at the student's level | 4.4 |
| 4.7 | Connect it to the teacher's "door for contents" | 4.4, 1.8 |
| 5.1 | Question bank and quiz: by voice, text or picture | 3.1 |
| 5.2 | Question papers with answer key | 5.1 |
| 5.3 | Marking with the teacher's yes | 5.1 |
| 5.4 | Handwriting and drawings, always seen by a person | 5.3 |
| 5.5 | Personal homework with a limit for the whole day | 5.3 |
| 6.1 | Learning events and progress by topic | 3.1 |
| 6.2 | Reports: student, class, subject, over time | 6.1 |
| 6.3 | Recommendations with their reason | 6.2 |
| 6.4 | UTemplates: daily report up to principal and trustee | 6.2 |
| 7.1 | Kit for all new screens: look of the live site, three languages, right-to-left, keyboard | 3.1 |
| 7.2 | Hebrew and Arabic texts, first version | 7.1, 3.7, 2.3, 2.4 |
| 7.3 | Listening: Hebrew, Arabic, accents, classroom noise | 1.8 |
| 7.4 | Voice, lips and board in Hebrew and Arabic | 1.7 |
| 7.5 | Answers and lessons in Hebrew and Arabic | 4.4, 7.4 |
| 7.6 | Native speakers check texts and voices | 7.2, 7.5 |
| 8.1 | Captions, contrast, text size, keyboard, screen reader | 7.1 |
| 8.2 | More time, slower speech, simple mode, other ways to answer | 8.1 |
| 8.3 | Test against WCAG 2.2 AA, with report | 8.2, 7.2 |
| 9.1 | Classroom box: everything as one package on a school PC | 3.1 |
| 9.2 | Store on the spot, sync without loss or duplicates | 9.1 |
| 9.3 | Watch the line, switch between online, weak and offline | 9.2 |
| 9.4 | Teaching without internet | 9.1, 4.4 |
| 9.5 | Pull the plug in the middle of a class | 9.3, 9.4, 1.10 |
| 10.1 | Count people and raised hands on the spot, nothing stored | 3.1 |
| 10.2 | Sheet for the school: what the camera does and does not | 10.1 |
| 11.1 | Public interface with keys and documentation | 3.1 |
| 11.2 | Student lists in and out: OneRoster and Excel | 11.1 |
| 11.3 | Sign-in with Google and Microsoft, ready for a national login | 3.2 |
| 11.4 | LTI, Google Classroom, Teams | 11.1 |
| 12.1 | Plans, licences, seats, limits, invoices | 3.1 |
| 12.2 | Platform admin: schools, usage, health, switches | 12.1 |
| 13.1 | Sofia part 1: body, lips, movement, voices, portraits | - |
| 13.2 | Sofia part 2: she can answer everything | 13.1 |
| 13.3 | Sofia part 3: ten seconds of film | 13.2, 1.4 |
| 13.4 | Sofia part 4: the filmed Sofia | 13.3 |
| 13.5 | Sofia part 5: on the live site | 13.4 |
| 13.6 | Pages for Education, Sales and Professional, demo class | 7.1 |
| 13.7 | Professional module: a new profession by settings | 3.8, 4.4 |
| 14.1 | Data map, privacy assessment, how long data stays | 3.1 |
| 14.2 | Encryption, keys, backups, restore test | 15.1 |
| 14.3 | Own security test: rights, other schools, interface, sign-in | 12.2, 5.5, 6.4, 11.2, 11.3, 2.3, 2.2, 3.5, 3.6, 3.8, 14.1, 15.3 |
| 14.4 | Repairs after the security test | 14.3 |
| 15.1 | Test server, live server, monitoring, alarms | 3.1 |
| 15.2 | GPU for live classes: start, limit, queue, stop | 1.10 |
| 15.3 | Load: 30 students a class, several classes, two hours | 15.2, 2.3 |
| 15.4 | Runbook: new version, way back, what to do when | 15.3 |
| 16.1 | One test for every line of the PDF | 14.4, 6.3, 5.4, 5.2, 4.5, 4.6, 4.7, 7.5, 13.7, 2.2, 2.5, 2.6, 2.7, 9.5, 15.4, 10.2, 7.3, 1.11 |
| 16.2 | Documents: architecture, guides, hardware, costs, 15 answers | 11.4, 8.3, 15.2, 9.3 |
| 16.5 | Trial with ten adults: full school day | 16.3a, 16.3b, 16.3c, 16.3d, 16.3e, 16.3f, 16.3g, 16.3h, 16.2, 13.5, 13.6, 8.3, 1.11, 1.9, 14.4, 2.5, 2.6, 2.7, 7.3, 9.5, 15.4, 10.2, 14.2, 7.5 |

The tasks 1.1 to 1.11 are the prompts of module 1:

| Task | |
|---|---|
| 1.1 | Prompt 9: pictures and poses on your RTX 3050 |
| 1.2 | Prompt 10: movements, from two pictures to a clip |
| 1.3 | Prompt 11: the voice |
| 1.4 | Prompt 12: face and lips |
| 1.5 | Prompt 13: rented GPUs ready, with AceCloud |
| 1.6 | Prompt 14: first test on a rented GPU |
| 1.7 | Prompt 15: full training of Eitan |
| 1.8 | Prompt 16: live lesson, end to end |
| 1.9 | Train Noa, the second teacher |
| 1.10 | Prompt 17: online classes with LiveKit |
| 1.11 | Prompt 18: last check of the module |

After 16.1 each module repairs its own faults; then comes the trial day with ten adults (16.5).
