# What works in which mode

For the school office and for whoever looks after the PCs. It says how it is on 1 January 2027, with practice data on a laptop. What was not tried is called not tried. The same table, shorter, stands in the app: School Master or Teacher, page "Connection and answers".

## The four states

| State | What it means | How the app knows |
|---|---|---|
| Online | the line is good | the page measures there and back, losses and speed |
| Weak | slow, or parts get lost: over 700 ms, over 30 % lost, or under 300 kbit/s | the same, when it stays so for 3 seconds |
| Offline | no answer from the school's place on the internet | no answer for 3 to 10 seconds |
| Offline, with a classroom PC | no internet, and a PC of the school holds the class of its room | the room's devices speak with that PC and not with the internet |

The sign at the top of every page names the state in one word. Nobody has to choose it.

## The table

| | Online | Weak | Offline, without a classroom PC | Offline, with a classroom PC |
|---|---|---|---|---|
| Begin a class | yes | yes, slower | no | yes |
| Go on with a class that runs | yes | yes | yes, on every device where it was open, also after a reload | yes |
| End a class | yes | yes | only when the line is back | yes |
| The lesson on the board | yes | yes | yes, where it was open | yes |
| The AI teacher's recorded voice, pictures, clips and films | yes | yes: they were loaded at the beginning | yes, if they were loaded before the cut; about 50 files in half a minute on a good line | yes, for lessons that were prepared with a voice |
| The AI teacher's live face | when a strong computer is rented for it; today as prepared | poor | **no** | **no** |
| Presence ("I am here"), raised hands | at once | kept on the device, then sent | kept on the device, sent once when the line is back | at once |
| Questions to the AI teacher | answered from the lesson and the school's books | slower | kept; the teacher gets them afterwards | answered when they were prepared in the lesson, or when a simple search finds it in the school's books; the others are kept for the teacher |
| Asking the AI teacher aloud | where an ear is set up; today in English only | the same | no: type it, it is kept | in English, if the PC was packed with an ear; what nobody recorded is said by the voice of that PC, not by the teacher's own. Hebrew and Arabic: type it or choose a picture; the page says so |
| Quiz in class: answering | at once | kept, then sent | the question on the screen can be answered; the next one comes only with the line | yes |
| Quiz at home | yes | yes | yes, if it was open or loaded before, and has no time limit | not on the classroom PC |
| Lessons in writing for a student | yes | yes | yes, loaded before by themselves | not on the classroom PC |
| Marks by machine | at once | at once when it arrives | when it arrives | at once |
| Marks by the teacher, new quizzes, lessons, people, timetable, passwords | yes | yes, slower | no | no: only in the school's place on the internet |
| First sign-in with a start code | yes | yes | no | no |
| Sign in with a password | yes | yes | who is signed in stays signed in | yes, for the people of the room's classes; a teacher sets up the second step once more on this PC |
| Sign out | yes | yes | yes | yes |
| Counting how attentive a class is, with the camera | yes | yes | not tried | not tried |
| Reports for parents, e-mails, links to other programs | yes | yes, slower | no | no |

"Loaded before" means: a student's page that is open with a good line loads, after some seconds, the list of quizzes, the questions of the open quizzes for home, and the lessons in writing. It lies in the browser for this one person and is deleted when they sign out.

## Why there is no live face without internet

The live face is calculated by a strong graphics card far away, picture by picture. A school PC cannot do it. So the page does not pretend: it shows the pictures, clips and films that were made before, with the recorded voice.

## The classroom PC

- **What lies on it.** Only the classes of its room: names of their students and teachers, what a student needs as help and has agreed to, the timetable, the approved lessons with their files, the school's books that belong to them, the quizzes for class, the passwords in a form that cannot be read back, and what happened in class until it is saved in the school's place and the agreed days are over (usually 14). No e-mail of a student, no marks of other years, no photos, no reports. No password of somebody who runs the school.
- **How it is protected.** While the box does not run, everything is one sealed file (AES-256, the key is kept by Windows for that one account). While it runs, its database is open on the disk, and after a power cut it stays so until the next start. So the drive should be encrypted by Windows too (BitLocker or device encryption); the office sees for each PC whether it is.
- **If it is lost.** The office presses "Block it". At its next contact with the internet the PC deletes the key first and then the rest. A thief who keeps it away from the internet has the sealed file, or an open database if the drive is not encrypted and the PC was running. The teachers of its classes get new passwords then.
- **One way for each thing.** People, classes, lessons and quizzes change only in the school's place and go down to the PC. What happens in class goes up. So two places never change the same thing, and nothing has to be decided afterwards.
- **If a lesson was begun in both places** (the PC had no line, and somebody began it on the internet): both are kept and the office sees it in the log.
- **If the PC's clock is wrong:** the times are put right by the clock of the school's place.

## Setting one up

1. On a PC with the project: build the pages (`npm run build:school` in `frontend/`), then `python -m school.boxed.pack <folder>`, and that folder onto a USB stick. It needs no internet afterwards except for the next step. With `--ear` behind it the classroom PC also hears spoken questions in English (`CLASSROOM-PC.md`, "An ear and a voice without internet"); without it nothing is different from before.
2. Office: page "Connection and answers", "Add a classroom PC": name, room, classes. It shows a code; it works once, for 24 hours.
3. On the classroom PC: `powershell -ExecutionPolicy Bypass -File install.ps1`. It asks for the address of the school and the code, and needs no administrator.
4. The first time it loads its class and the lessons. `box.cmd look` says when everything is there, and why the last start did not work if it did not.

For the other devices of the room to reach it, the PC needs a name and a certificate in the school's network. That needs a decision and is not set up. Until then the class is held on that one PC: the big screen and the teacher.

## Not tried yet

A real school's network, the real cable pulled out, other devices in the room reaching the classroom PC, a clean Windows, other browsers than Chrome, a whole school day.
