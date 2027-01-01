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

## Still open

- A real classroom PC with 4 and with 8 GB, for a whole school day.
- The built pages with the change in them.
- A big screen of 1920 x 1080 and of 4K on a slow PC.
- Sound and camera on a slow PC. Neither was used here.
