# Papers

Architecture, guides and the list of licences, written by module 16. Prices, offers, contracts and the requirements PDF are not here: the repository is public.

- `guides/`: short guides for teachers (`teacher`), the school office (`office`), UAvatar's admin (`admin`), students (`student`) and parents (`parents`), each in English, Hebrew and Arabic (`<who>.<language>.md`). First version of 27 December 2026, students and parents of 2 January 2027; the app shows them on the page "Guides", to students and parents only their own. The Hebrew and Arabic ones were read by no native speaker yet.
- `MODES.md`: what works online, on a weak line and offline. `OFFLINE-TEST.md`: how the plug was pulled by program, and the numbers.
- `LANGUAGES.md`: English, Hebrew and Arabic: what there is, what is missing, what the native readers do, how the ear is measured.
- `ACCESSIBILITY.md`: keyboard, screen reader, contrast, 400 % zoom and large text: what was checked by program, what was repaired, what is open, and what only people can say.
- `LINKS.md`: what the owner orders, creates and types for Google, Microsoft, Moodle, a school program and digital books.
- `ONLINE.md`: an online class: the two lines for his picture, a new version of an avatar and the way back, what to do when something fails, what has to be loaded for LiveKit.
- `CLASSROOM-PC.md`: which computer, screen, loudspeaker and microphone a classroom needs, and how it is set up.
- `SERVER.md`: first start on a server, updates and the way back, and what to do when something is wrong. `LOAD.md`: how many students at once, as measured. `TARGETS.md`: how fast and how reliable it has to be.

How a guide is written, so that it stays true by itself:

- What belongs to one module ends with its mark, a comment that no reader sees: `<!-- links: Links to other programs. -->`. On a heading it holds for the whole part, on a step or a point for that line. The first word is the folder in `school/modules`; the words after the colon are what stands under "Not there yet" when the app does not have that module. Without words the line only goes. So nobody changes a guide when a module comes or stays away.
- `[Classroom](#/classroom)` names a page: exactly the name that it has in the menu of that language. In the app it is a link.
- `"Big screen"` in quotes is a word that stands on a button, a tab or a field, in that language. A word that has quotes inside gets «» there.
- One word for one thing, as the app says it: AI teacher, "המורה ה-AI", "المعلّم الذكي"; safety log, "יומן האבטחה", "سجلّ الأمان"; avatar, "אווטאר", "أفاتار"; the school office in Arabic as on the sign-in page, "سكرتارية المدرسة"; practice in Arabic "تجريبي", never "تدريب", which is the training of an avatar.
- The last part of each guide is "Not there yet". What is practice has a part of its own before it.
- The three languages have the same steps in the same order.

The tests of module 16 check all of this, and also that every page in the menu of a person stands in the guide of this person: `python -m school test acceptance`.
