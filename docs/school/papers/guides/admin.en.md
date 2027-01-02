# Guide for UAvatar's admin

You are UAvatar's own administrator. You bring each school in, invite the person who runs the system there, and you alone decide what every AI teacher knows and teaches. Version of 2 January 2027. This guide names what works today; what is still practice has a part of its own near the end.

## Sign in

1. Your account is made once on the server, with the command `python -m school.modules.people platform <e-mail> "<name>"`. It prints a start code.
2. Open the address of UAvatar in your browser. On a practice computer `python -m school` starts everything and prints the address.
3. Under "Another way" choose "Card from school", type your e-mail and the start code, choose a password and add UAvatar to an authenticator app on your phone with its QR code.
4. From then on: your e-mail, your password and the six digits from the app.
5. The names in this guide are the names in the menu. If one is not in your menu, that part is not in this app yet.

## Schools, licences and people

- [UDashview](#/um) is your first page: schools, students and lessons, and under "Needs you" what waits for you.
- [Schools](#/um/schools): "Add a school" makes a new school and the invitation for its School Admin. Press a school to see its plan, its classrooms and its people as totals. You never see names, marks or answers there. "Suspend" closes a school for a time; nothing is lost.
- [Subscriptions & Licensing](#/um/plans): what each plan can do, and which school has which one until when. The invoices stand on the page [Schools and licences](#/licences).
- [Platform Users](#/um/users): the people of UAvatar. "Invite somebody" brings somebody in; "Who sees what" decides which pages a role sees.

## The Knowledge base

- [Knowledge base](#/um/books): your folders of files for all schools. "New" brings a file in. "Share with all schools" lets every school see it; until then it stands under "Not shared yet".
- Press a file to give it to an AI teacher: choose "Subject and class level", write the licence and who allows the use. Switch it off there and the AI teacher stops using it at once.
- Files that a school's office has allowed wait at the top for your yes. Your yes is the last one.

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

## Make an avatar from one picture

1. [UAvatar](#/um/avatar): press "New avatar", then "Choose a picture": one adult, from the front. Never a picture of a child.
2. Give a name and say who is in the picture: "Made by AI" or "A real person". A real person needs the signed form: "Print the form", let the person sign it, and add it there.
3. Press "Train", then choose one of the voices: "Take this voice and train". The rest goes by itself; you can close the page.
4. Look and listen at the end, and say whether it is good. On this computer it is a practice training with stand-ins; a real one needs a rented computer and UAvatar's yes.
5. When it is ready, choose what it teaches: "Let Eitan teach". A practice avatar cannot be chosen by a class yet.

## Avatars that people make

- [UAvatar](#/um/avatar): when somebody asks for a real training, a line at the top says so. "Look" opens the page "Real trainings". Press "Look at the pictures": look at every picture and at the signed form, and tick "I looked at every picture.". Then choose where it is made and type "At most, in rupees".
- "Yes, start it" begins the training on a rented computer. It costs money and stops by itself at your limit. "Practice, free" costs nothing. "No" deletes the avatar with everything.
- [Every avatar of the studio](#/studio/queue): if the person in the pictures takes the consent back, delete the avatar here.

## The AI and its languages

- [AI Configuration](#/um/ai): "The mind", "The ears", "The voice" and "The picture" of the AI teacher: which part does the work now, and where it runs.
- [Languages](#/um/languages): each language with its voice, its lessons and its schools. "Add a language" notes a new one; schools see it when its texts are written and read.
- [Integrations](#/um/links): which outside programs a school wants to use, and the keys that are open.

## Links to other programs <!-- links: Links to other programs: keys, and student lists in and out. -->

- [Links to other programs](#/links): which schools let other programs read, with how many keys. You can help a school with its keys, but you see no names of students. [Description of the interface](#/links/docs) is for the people who write such a program.

## How it runs, and who did what

- [System Health](#/um/health): "Check now" looks at every part now. What was not measured says "Not measured yet". The window "Computers" shows the last "Updates" of the school software, and whether each one worked.
- [Security & Audit](#/um/audit): who did what and when, unusual sign-ins, what went wrong, and the copies and deletions that families asked for. A deletion needs you as the second person.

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
- "Accessibility" stands in your account, behind the round button at the top: larger letters, high contrast, captions, simple mode. <!-- access: The button for accessibility: larger letters, contrast, captions, more time. -->

## On a server

- Put `SCHOOL_KEY` (32 random bytes as base64) into the key store, set `SCHOOL_DATABASE` to the address of the database (which role it needs stands in `docs/school/status/M03.md`), and set `SCHOOL_LIVE=1`. Then no practice person and no stand-in works.

## Still practice

- On a PC the practice people of the sign-in page work without a password.
- The answers of an avatar are whole sentences cut out of its books; no language model writes them yet.
- Plans A, B and C cost 0 until UAvatar names their prices; every amount is invented.
- A real training of an avatar was never run from this page yet. The first one needs a rented computer and the owner's yes.
- The computer for a classroom that goes on without the internet was tried only at a desk, never in a school.
- The classroom camera was tried only with practice pictures so far. You switch it on for a school in its licence. On a real server it starts only when the school's office has written down a signed yes for every student of the class; at a practice school that yes is only assumed. <!-- camera: The classroom camera that counts people and raised hands. -->
- The number of days that data stays is a proposal until a lawyer has checked it. <!-- safety -->
- In the demo class he speaks with a practice voice; the page [Professional](#/professions/professional) says that it is still being built. <!-- professions -->

## Not there yet

- A server for real schools: so far everything ran only on practice computers.
