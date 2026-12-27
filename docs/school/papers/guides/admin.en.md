# Guide for UAvatar's admin

You are UAvatar's own administrator. You invite one person at each school who runs the system there, and you alone decide what every AI teacher knows and teaches. First version of 27 December 2026. This guide names what works today; what is still practice has a part of its own near the end.

## Sign in

1. Your account is made once on the server, with the command `python -m school.modules.people platform <e-mail> "<name>"`. It prints a start code.
2. Open the address of UAvatar in your browser. On a practice computer `python -m school` starts everything and prints the address.
3. Choose "First time here", type your e-mail and the start code, choose a password and add UAvatar to an authenticator app on your phone with its QR code.
4. From then on: your e-mail, your password and the six digits from the app.
5. The names in this guide are the names in the menu. If one is not in your menu, that part is not in this app yet.

## Schools

- [Administrators of schools](#/people/schools): choose a school and give the person who runs the system there an "Invitation". The school office then gives cards and invitations to its own people.
- [Schools and licences](#/licences): all schools side by side, with plan, seats used, lessons this month and switches. "Open" shows one school with its licence, its history, its switches and its invoices ("New invoice").

## What the AI teacher knows

Only you see the page [Knowledge admin](#/knowledge). The service refuses everybody else, also teachers and the school office. It has six tabs and opens with "Avatars". A new book goes this way:

1. Tab "Books": under "Upload a book" choose a PDF, Word or PowerPoint file, a picture or a text, then "Upload and read". You see how far it is.
2. When it is read, press "Check" in the row of the book. Read what was taken from each page, then "It was read right: mark as checked".
3. Then "Approve" stands in the same row: press it, and write down the licence of the book and who allows the use.
4. Tab "Sets": "New set" with subject, class level, language and version, and the approved books in it.
5. Tab "Avatars": "Attach" gives a set to an avatar, "Take away" removes it. An avatar answers only from its sets; without one it says that it has no lessons yet.
6. Tab "Try a question": you see the answer with book and page.
7. Tab "Proposals": material that teachers handed in. Accept or refuse it.
8. Tab "History": every change, with who and when.

## Avatars that people make

- [Training requests](#/studio/queue): somebody asks for a real training of an avatar. Look at every picture and at the signed form, tick "I looked at every picture.", then answer. A yes only notes your decision; it starts nothing that costs money.
- If the person in the pictures takes the consent back, delete the avatar on the same page, under "Every avatar of the studio".

## Links to other programs <!-- links: Links to other programs: keys, and student lists in and out. -->

- [Links to other programs](#/links): which schools let other programs read, with how many keys. You can help a school with its keys, but you see no names of students. [Description of the interface](#/links/docs) is for the people who write such a program.

## Servers and money <!-- machines: The page of the servers, the alarms and the money counter. -->

1. [Servers and GPUs](#/machines): "Check now" looks at every service. "Works" stands only beside a service that answered.
2. "Alarms": what needs you. "Mark as seen" says that you know about it; the alarm ends by itself when the fault is gone.
3. "Money": what rented computers cost this month, and what is left.

## Safety and data <!-- safety: The page of the safety log, and of how long data stays. -->

1. [Safety](#/safety): "Worth a look" shows what was unusual, the safety log who did what. You see UAvatar's own log; each school sees its own.
2. "How long data stays": "Look what would go" only shows it. Then comes a button with the number, such as "Delete these 18 entries", and only after it "Yes, delete them": that deletes them for good.
3. [What we store](#/safety/map): every kind of data, whose it is, why it is kept and for how long.

## For visitors <!-- professions: The pages for visitors, with a demo class. -->

- [Education, Sales, Professional](#/professions) and [Demo class](#/professions/demo): anybody opens them from the sign-in page, without signing in. The visitor sees a short sample lesson in English and can ask the AI teacher about it.

## Where everything stands

- [All modules](#/home/modules): the sixteen modules, each with its state: "Works", "Practice data" or "Being built".
- [What is done](#/acceptance): every line of the requirements with its state of today, read from the private folder of this computer. Only you see it. On another computer or a server the page says that the table is not there.
- "Accessibility" at the top of every page: larger letters, high contrast, captions, simple mode. <!-- access: The button for accessibility: larger letters, contrast, captions, more time. -->

## On a server

- Put `SCHOOL_KEY` (32 random bytes as base64) into the key store, set `SCHOOL_DATABASE` to the address of the database (which role it needs stands in `docs/school/status/M03.md`), and set `SCHOOL_LIVE=1`. Then no practice person and no stand-in works.

## Still practice

- On a PC the practice people of the sign-in page work without a password.
- The answers of an avatar are whole sentences cut out of its books; no language model writes them yet.
- Plans A, B and C cost 0 until UAvatar names their prices; every amount is invented.
- A real training of an avatar and a rented computer wait for the owner's yes.
- The classroom camera was tried only with practice pictures so far. You switch it on for a school in its licence. At a practice school the yes of the students is only assumed. On a real server the camera cannot start yet, because the page that asks for this yes is not built. <!-- camera: The classroom camera that counts people and raised hands. -->
- The number of days that data stays is a proposal until a lawyer has checked it. <!-- safety -->
- In the demo class he speaks with a practice voice; the page [Professional](#/professions/professional) says that it is still being built. <!-- professions -->

## Not there yet

- A page that makes a new school.
- The box for the classroom that goes on without the internet.
