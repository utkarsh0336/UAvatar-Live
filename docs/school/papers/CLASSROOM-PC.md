# How strong does a classroom PC have to be?

Measured on 1 January 2027 by program, with practice data. No real classroom PC was used: one laptop (Intel i7-1165G7, 16 GB, built-in graphics, Windows 11), with its processor slowed by Chrome itself.

## Short answer

- **Graphics:** any graphics chip, the one built into the processor is enough. Without one the class does not run smoothly.
- **Processor and memory:** an older office PC (about a quarter to a sixth of this laptop's speed) is enough **after the change "cut out by the graphics chip"** below. Before it, the teacher moves only 7 to 12 times a second there.
- **Memory:** Chrome with one class took 0.5 to 0.9 GB. A PC with 4 GB has room for that and for Windows, if nothing else runs on it. 8 GB is the safe choice. Tried was only Chrome's own mode for weak devices, not a PC with 4 GB.
- **Browser:** Chrome or Edge, kept up to date.

Not in these numbers: the classroom PC of the offline mode (`MODES.md`), which also holds the service and a database, and the camera that counts the people in the room.

## What was measured

The big screen of a class (`/classroom/screen/...`) and the student's page (`/st/class/...`), 1366 x 768, a real practice lesson. "Pictures a second": how often the page shows a new picture. His films have 25, so below 25 he visibly stutters. "95 of 100 within": how long the slow ones take.

**The laptop was busy:** other programs and test runs used 50 to 100 of 100 of its processor during nearly all of it. So the numbers are rather too bad than too good, and one run differs from the next. Before and after were measured in turn.

### He stands and speaks, or waits

| Processor | | Before | After |
|---|---|---|---|
| 4 times slower | pictures a second | 9 to 12 | 53 to 60 |
| | 95 of 100 within | 133 to 184 ms | 17 ms |
| 6 times slower | pictures a second | 8 | 56 to 57 |
| | 95 of 100 within | 233 ms | 17 ms |
| 6 times slower, Chrome's mode for weak devices, little memory for the page | pictures a second | 7 | 53 |
| Student's page on a small screen, 6 times slower | pictures a second | 7 | 53 |

Two things that do not fit into the table. One of the six runs after the change, 4 times slower, showed only 12 pictures a second; the laptop was at 87 of 100 then, and the next runs were good again. And at another moment of the lesson the page before the change reached 53 (4 times slower) and 31 (6 times slower): how slow it was depends on which film runs.

### He writes at the board

| Processor | Before | After |
|---|---|---|
| 4 times slower | 21 | 56 |
| 6 times slower | 20 | 50 |

One run each.

### Without a graphics chip

| Processor | Pictures a second |
|---|---|
| Full speed | 51 |
| 4 times slower | 10 |

The change does not help here: it needs the chip. Less shine on the writing did not help either.

### Loading and memory

| | Full speed | 4 times slower | 6 times slower |
|---|---|---|---|
| First thing seen, built pages | 0.6 to 0.7 s | 1.1 to 1.7 s | 1.2 to 2.0 s |
| The board with the teacher is there, built pages | 0.7 to 1.2 s | 1.9 to 2.8 s | 2.6 to 3.7 s |

The files came from the same laptop, so the time on the school's line comes on top: the program has 2.5 MB and its style 0.3 MB before packing. The built pages were those of 31 December. One page took 37 to 290 MB, the whole browser 280 to 910 MB.

After the change the board came 1.6 to 2.9 s after the first thing seen, before it 1.6 to 1.8 s (4 times slower). In one run, with the laptop fully busy, it took 19 s; that did not happen again in the next three.

## What was too slow, and why

A clip of the teacher holds his colours above and his outline below. For every picture of the film the page copied both halves from the graphics chip to the processor and put them together there. That alone took 47 of 100 of one processor core **at full speed**. Now the graphics chip puts them together itself (`classroom/cutout.ts`). Where there is no chip, the old way goes on.

A slow processor also made the page say "Weak line" although the line was good, because its own question for the line was answered late.

State: the change is written and was measured in the test browser. It counts for a school once it is merged and the pages are built anew.

## Browsers

| Browser | State |
|---|---|
| Chrome 159, Windows | tried: every number above |
| Edge 159, Windows | tried: big screen and student's page, both right; 57 pictures a second with the processor 4 times slower, after the change |
| Chrome or Edge from about version 114 on | should work: the newest thing the pages need is the small window that opens by itself ("popover"). Not tried |
| Safari from about 17 on, iPad and iPhone | should work by the same list. Not tried |
| Firefox from about 125 on | should work by the same list, but asking by voice is not there: this browser has no speech recognition. Not tried |
| Browser inside a smart board or TV | not tried. Often old: use a PC on the board |

The version numbers come from what the pages use, not from a trial.

## An ear and a voice without internet

A classroom PC that was packed with `python -m school.boxed.pack <folder> --ear` hears spoken questions in English and answers them aloud when the internet is gone. Without `--ear` there is no ear, and everything is as before.

- **The ear** is a small model for speech (Whisper base.en), copied into the folder, 253 MB with its programs. It runs on the processor, needs no graphics chip and loads nothing.
- **The voice** is the one that Windows has on that PC. The page calls it "the voice of this PC". It is not the teacher's own voice. What was recorded for a lesson is still said in his own voice.
- **Hebrew and Arabic:** this ear does not know them. The page says so, and the student types.
- **Nothing is kept:** the sound goes from the page to a program on the same PC and is thrown away there. No file and no line of a log holds it or its words.

**Measured on 2 January 2027 on the desktop of the owner (Ryzen 9 5950X, 32 GB). That is far stronger than a PC in a school, so a school PC takes longer: how much longer is not measured.** The questions were read by a made-up voice of Windows. No person spoke, and no microphone was used.

| What | Number |
|---|---|
| Six questions, quiet room | six of six understood |
| The same six with four strengths of noise over them (24 questions) | 20 right. One had a small mistake that the ear did not notice ("high 4" for "height 4"). Three were wrong, all in the two loudest rooms: these are now taken for "not understood", and the student says it again |
| Only silence, noise or a hum (five trials) | no words made up |
| Time to understand one question of 2 to 5 seconds | 0.5 to 0.7 s with 4 threads; 0.8 to 1.1 s with 2 threads in another run |
| Getting ready after the start | about 1.5 s for the ear alone |
| Memory of the ear | 192 MB afterwards, 324 MB at most |
| The voice of Windows | 0.55 s for a sentence of 5.9 s |

The limit for "not understood" was set from these same questions, so it is fitted to them. Real students, accents and a full classroom can give another result.

The ear that Windows itself has was tried on the same six questions: quicker (about 0.1 s), but one of six was wrong ("basics in high for" instead of "base six and height four"). So the model was taken.

### From the sound to the spoken answer, with the centre gone

By program (`python -m school.boxed.spoken`): the folder is packed with `--ear`, set up with `install.ps1` like in a school, the PC gets its class, and then the centre is ended for good. That stands for the pulled cable; the cable of this PC itself was not pulled. No program of the classroom PC held a line to another computer afterwards. Two runs on 2 January 2027, same desktop. In the second one other programs kept it busy.

| What | First run | Second run, PC busy |
|---|---|---|
| Spoken questions understood (4 by the teacher's microphone at the big screen, 1 by a student's device) | 5 of 5 | 5 of 5 |
| From the end of the recording until the first sentence of the answer is there | 1.0 to 1.2 s | 1.7 to 4.0 s |
| Setting the PC up | 47 s | 77 s |
| The service answers after the start / the ear is ready | 21.6 s / 22.0 s | 37.9 s / 38.6 s |
| Memory | ear 176 MB, voice 115 MB, service 208 MB, database 315 MB: about 0.8 GB | the same |

In these runs the sentences that are recorded in a lesson were silence of one second, because the avatar was invented. What the voice of Windows said was heard again by the ear and was right each time, but for one first name ("Lena" for "Lina").

- In Chrome, on the big screen: the page names the voice of this PC, a question from a stand-in microphone (a file) is understood, and the answer is fetched. In Hebrew and Arabic the page says that this PC does not know the language, and there is no button to ask aloud. For these two the service's word was put in by the program, because the practice lesson is in English.
- No file with a sound was found in the folder of the classroom PC or in its temporary folder, no word of a question in its log, and nothing ran on after the end. A page of the internet is refused by the ear (403).
- **Open fault:** in a run before these two the centre, not the classroom PC, did not answer within 180 seconds after its start. Four starts right after that were fine (16 to 24 s). The reason is not known.

## Still open

- The ear on a real classroom PC, with real students and a real microphone, and on a clean Windows.
- The texts of three licences (the model, ctranslate2, tokenizers) have to be laid into the folder before a school gets it.
- A real classroom PC with 4 and with 8 GB, for a whole school day.
- The built pages with the change in them.
- A big screen of 1920 x 1080 and of 4K on a slow PC.
- Sound and camera on a slow PC. Neither was used here.
