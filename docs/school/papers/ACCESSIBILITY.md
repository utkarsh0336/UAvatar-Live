# Accessibility: what was checked and what came out

2 January 2027, on one PC, by program, in Chrome, with practice data. The base is commit `2ec627e1` with the repairs of this page on top. **No person who uses a screen reader, a keyboard alone or large letters has tried it, and nobody from outside has looked at it.** So this page is no statement that UAvatar conforms to WCAG 2.2 or to a law. It says what a program can find, what it found, and what is left for people.

## The short answer

- The ways of a student, a teacher, the school office, UAvatar's admin and a parent that were tried (they are listed below) can be gone with the keyboard alone, the running class and the big screen too: on a computer, on a phone, on a phone on its side and at 400 % zoom, in English, Hebrew and Arabic.
- On these pages words are at least 4.5:1 against what is behind them, and fields, signs, what is chosen and the line around the focus at least 3:1, in the colours of each role and with "High contrast".
- On the 50 main pages the program finds nothing cut at 320 px, with text of 200 %, or with letters further apart.
- Open: what stands under "Known and open", and everything under "Only people can say".

## How it is checked

Three files in `frontend/scripts/school`. They need the pages and the service with the practice data ([START.md](../START.md)).

| Command (in `frontend`) | What it does |
|---|---|
| `node scripts/school/keys.mjs` | Goes the ways of each role with Tab, Shift+Tab, Enter, Space, the arrows and Esc, and never clicks. At every stop: has it a name, is the focus seen (a line of 3:1), does nothing lie over it, is it 24 by 24 px, does the order follow the page. A window takes the focus, closes with Esc and gives the focus back. After every press the focus is still somewhere. In every window axe-core and the contrast of fields and signs too. |
| `node scripts/school/reads.mjs` | Looks at each page in seven ways: `colours` (axe-core for WCAG 2.0 to 2.2, A and AA; then fields, signs and chosen ones, which axe does not look at), `strong` (the same with "High contrast" and "Simple mode"), `read` (names, headings, parts and languages from Chrome's own accessibility tree), `zoom` (320 by 256 px, which is 1280 by 1024 at 400 %, and letters, words and lines as far apart as WCAG 1.4.12 says), `large` (text of 150 % and 200 %), `forced` (the high contrast of Windows), `motion` (nothing moves when the device asks for less movement). |
| `node scripts/school/reads.mjs write /te teacher@cedar` | Writes a page down as it is given to a screen reader. |

`--he` and `--ar` choose the language; `--phone`, `--side` and `--zoom` the screen of `keys.mjs`. Single ways, looks and groups of pages can be named. `a11y.mjs` is what the two share. The test "the colours of each role are strong enough" in `kit/kit.test.ts` calculates the contrast from the colours themselves, at every `npm test`.

The ways of `keys.mjs`: sign in; a student at home, in the class with all its panels, and in a quiz; a teacher who plans a lesson, makes a quiz and leads a class; the big screen; the school office that adds a student, moves a lesson and opens the privacy page; UAvatar's admin; a parent. The groups of `reads.mjs`: 50 pages that the menus lead to, and with `te2 sm2 um2` 55 pages behind them.

## The runs after the repairs

| `keys.mjs`: stops looked at / faults | Computer, 1366 px | Phone, 390 px | Phone on its side, 844 x 390 | 400 % zoom, 320 x 256 |
|---|---:|---:|---:|---:|
| English | 880 / 0 | 780 / 0 | 780 / 0 | 789 / 0 |
| Hebrew | 880 / 0 | 780 / 0 | 787 / 0 | 780 / 0 |
| Arabic | 859 / 0 | 779 / 0 | 779 / 0 | 797 / 0 |

| `reads.mjs`: looks at pages / faults | `colours` | `strong` | `read`, `forced`, `motion` | `zoom`, `large` | pages behind: `colours`, `read` | pages behind: the other looks |
|---|---:|---:|---:|---:|---:|---:|
| English | 50 / 0 | 50 / 0 | 150 / 3 | 100 / 0 | 108 / 21 | 216 / 0 |
| Hebrew | 50 / 0 | 50 / 0 | 150 / 2 | 100 / 0 | 108 / 21 | 216 / 0 |
| Arabic | 50 / 0 | 50 / 0 | 150 / 3 | 100 / 0 | 108 / 21 | 216 / 0 |

Together 9,670 stops and 2,022 looks. Each number is the last run of that cell. A run was made again when the service was started again in the middle, when the browser had no memory left, or when a page was loaded anew because somebody was writing a file of it: others worked on the pages and on the service at the same time. After the last changes of the day these cells were made again: `read`, `forced` and `motion` in all three languages; the ways on a computer in English, on a phone in Hebrew, and at 400 % in all three; the pages behind in English (all other looks) and Hebrew (`zoom`). The other cells are up to an hour older than these changes.

The faults that the table still counts:

- `read`, main pages: practice data and no fault of a page. Two practice lessons of one class run at the same minute, begun by these checks, so two cards on UAvatar's start page have the same name; and the log has equal lines within one minute. An earlier run of the day, without such lessons and lines, had none.
- Pages behind: see "Known and open".

## What was found and repaired

Before the repairs the same programs found, in English on a computer, 1 fault in 706 stops and 21 in 185 looks; on a phone 7 in 593 stops; at 400 % zoom 27 in 664; on a phone on its side 12 in 667. Some of them were faults of the check itself, see below.

**In the parts that all pages use (`frontend/src/school/kit`)**

- The edge of every field was 1.5:1, now 3.8:1 on white and 3.5:1 on the page. The chosen view, tab or language differed from the others by 1.2:1, now it has a line of more than 3:1.
- Text of 150 % or 200 % set in the browser did not change the page to its narrow form, so that words were cut. It now goes by the size of the letters and not only by the width of the screen.
- A table that is wider than its place becomes cards. With text of 150 % such a page was up to 525 px too wide.
- A button in a table also says what its row is about. In the list of people a screen reader was given the same word 160 times.
- "Saved" and other messages covered the button that had the focus. They now go to the other end of the screen.
- The account menu reached under the menu at the bottom of a phone on its side. The link "To the content" looked out at 200 %. What has the focus is no longer under the bars of a phone.
- A window that only holds text and does not fit is now a stop of the Tab key, so that it can be scrolled without a mouse.
- A page that somebody may not open had no heading.

**In the class**

- At 400 % zoom everything in the student's class was fixed in place, and the panels ("My questions", "Cards", "In writing" ...) opened under the edge of the screen. It is now a page that scrolls. On a phone on its side the panels stand beside the picture.
- The waiting room before the class, its title and the button for his voice were cut or covered on small screens.
- The button for his voice had a name without its visible word, in Hebrew and Arabic: somebody who speaks to the computer could not have pressed it.
- In the list of students on the teacher's page the name that is read was not the name that is seen.

**On single pages**

- Names of modules, lessons and classes in Latin letters on Hebrew and Arabic pages now say that they are English. The buttons of the page "Languages" say which language they are about.
- The timetable, the plan of the office, file names, subjects and the review of a lesson break into lines instead of being cut, and so do the page of all modules, the filters of the log and the licence of a school.
- "Save" on the page "Keep", "Show these lines" in the log and "Open as a teacher" on the page of all modules say what they belong to.
- "Accessibility" in the account menu was a sign without a word on a phone. The card for the first sign-in named a button that is not there any more.
- The sign of the search field lay on the words in Hebrew and Arabic. A row of names has the Arabic comma on Arabic pages.

**Faults of the check itself**, repaired without making it weaker: it waited for a button that only stands there while a class is open; it counted the heading of the class as missing because it stands in a `<header>`; it took a message for a part of the row in which a button stands; it called a picture that stays beside a text a bar that covers it; it missed a message that had gone by itself during the walk; it counted Chrome's own button for a date; it did not wait for the service's answer to a raised hand; it took a part of the page that has no box of its own for an edge that cuts "Offline"; it looked at a page in the moment in which that page was loaded anew, because somebody was writing a file of it. Such a page is now looked at once more, and the run says so. On a way, where that is not possible, the run says that it has to be gone again.

## Known and open

- **Two buttons with the same name that do the same:** the lessons to review have the same row of page numbers above and below the list, and "School data" has two buttons to the same Excel page. Left as they are.
- **Two people with the same name** in the list of people cannot be told apart by the name of their button.
- **The space bar on the big screen always stops and starts the teacher**, also when a button has the focus. That is on purpose: it is the emergency stop. Buttons there are pressed with Enter.
- **Words on pictures** (the board on the cards, "AI teacher", the captions, the name of the class) axe cannot decide. They were measured from the screen, pixel by pixel: 144 places in English. The words themselves are at least 5.8:1 (where a red dot or a round corner lay inside the measured place, the middle value counts). This was with the drawn stand-in and not with a photo of a teacher behind them, and by hand, not by a test.
- The film of the teacher and the writing on the board go on when a device asks for less movement: they are the lesson. Whether that is right for everybody, people have to say.
- What is written on the board is given as text in "Step by step" and "All in writing"; the captions hold only what he says. There is no description of a drawing beyond its name, no sign language and no spoken description of his movements.
- Not looked at: pages that need a number in their address (a single student, lesson, report, invoice, book), apart from those that the ways go through; the printed papers, PDF and Excel files; the website outside of the school platform.

## Only people can say

1. **A real screen reader.** NVDA with Chrome and Firefox, VoiceOver on an iPhone and a Mac, TalkBack. The program only sees what Chrome hands over, not how it is spoken, and not whether the captions and the teacher's voice talk at the same time.
2. **Somebody who uses one every day**, best a student and a teacher: one whole lesson with a question, a quiz, and the way back after the line was cut.
3. **Native readers of Hebrew and Arabic**, also for the words that only a screen reader says. Nobody has read them yet ([LANGUAGES.md](LANGUAGES.md)). The voices of a screen reader for both languages have to be on the device.
4. **Safari and Firefox.** All runs were in Chrome. A real phone in the hand, with its own large letters and its own zoom.
5. **The high contrast of Windows with a person**, with one of its four themes. The program only asks whether chosen and not chosen still differ.
6. **Speaking to the computer** and switches instead of a keyboard.
7. **Whether the lesson itself can be followed** by a student who does not see the board, does not hear the teacher, or needs more time.

If somebody from outside is to examine the platform, they get this page and the three commands, and begin where the list above begins.
