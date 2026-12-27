# Papers

Architecture, guides and the list of licences, written by module 16. Prices, offers, contracts and the requirements PDF are not here: the repository is public.

- `guides/`: short guides for teachers (`teacher`), the school office (`office`) and UAvatar's admin (`admin`), each in English, Hebrew and Arabic (`<who>.<language>.md`). First version of 27 December 2026; the app shows them on the page "Guides".

How a guide is written, so that it stays true by itself:

- What belongs to one module ends with its mark, a comment that no reader sees: `<!-- links: Links to other programs. -->`. On a heading it holds for the whole part, on a step or a point for that line. The first word is the folder in `school/modules`; the words after the colon are what stands under "Not there yet" when the app does not have that module. Without words the line only goes. So nobody changes a guide when a module comes or stays away.
- `[Classroom](#/classroom)` names a page: exactly the name that it has in the menu of that language. In the app it is a link.
- `"Big screen"` in quotes is a word that stands on a button, a tab or a field, in that language. A word that has quotes inside gets «» there.
- One word for one thing, as the app says it: AI teacher, "המורה ה-AI", "المعلّم الذكي"; safety log, "יומן האבטחה", "سجلّ الأمان"; avatar, "אווטאר", "أفاتار"; the school office in Arabic as on the sign-in page, "سكرتارية المدرسة"; practice in Arabic "تجريبي", never "تدريب", which is the training of an avatar.
- The last part of each guide is "Not there yet". What is practice has a part of its own before it.
- The three languages have the same steps in the same order.

The tests of module 16 check all of this, and also that every page in the menu of a grown-up stands in a guide: `python -m school test acceptance`.
