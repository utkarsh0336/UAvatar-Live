# Links to other programs: what the owner has to order, create and type

For the owner. It says how it is on 1 January 2027.

**How far it is.** Everything on this page is built. It was tried only against small practice programs on this laptop that we wrote ourselves. No real Google, Microsoft, Moodle or school program was asked. So the first real one may still show something that we have to repair: plan a day with us for it.

**How sure the steps are.** The steps and the names of the buttons are written from memory, because nothing was opened on the internet for this work. Google and Microsoft move their buttons often. If a button has another name, look for the word in the same place.

**What has to be there first, for all of them:**

1. Our platform stands on a server with its real address and https (see `docs/school/security/SERVER.md`). Google, Microsoft and a Moodle have to reach that address. On this laptop only the practice works.
2. The server has its key for sealing (`SCHOOL_FILE_KEY`, same paper). Without it the pages say "This server is not ready" and take no secret.

Below, `https://SCHOOL-ADDRESS` stands for the address of your server. You never have to put it together yourself: every page shows the finished address with a button "Copy".

## At a glance

| Program | Who creates something | What it costs | Where the values go |
|---|---|---|---|
| Google (sign-in and Classroom) | You, once for all schools | Entry: free as far as we know. Google's check of the app: not known | UMaster, Connections, Google Classroom, "UAvatar's entry" |
| Microsoft (sign-in and Teams) | You, once for all schools. Then the IT of each school says yes once | Entry: free as far as we know. The school needs Microsoft 365 for schools: price not known | the same page |
| Moodle | The person who looks after the school's Moodle | Moodle is free software; its server is the school's | School Master, Other programs, Moodle |
| The school program (student lists every night) | The maker of that program gives the values | not known, ask the maker | School Master, Other programs, Lists that come by themselves |
| Books (EPUB, Common Cartridge) | The publisher gives the file | the price of the publisher | Library |
| A program that asks us | nobody: the school makes a key | nothing from us, if the licence has the interface | School Master, Other programs, Keys |

"Not known" means: we have not read it in the program's own papers. Please look at the price there before you order.

## 1. Google: sign-in and Google Classroom

**You do this once. It is then there for all schools.**

1. Open `console.cloud.google.com` with a Google account that belongs to the company, not to a person who may leave.
2. Make a new project, for example "UAvatar School".
3. Under "APIs & Services", "Library": switch on **Google Classroom API**. (Only for Classroom. For signing in alone it is not needed.)
4. Under "OAuth consent screen" (or "Google Auth Platform"): kind of users **External**; name of the app, e-mail for help, your domain, the address of your privacy page.
5. On the same page under "Scopes" or "Data access", add exactly these:
   - for signing in: `openid`, `email`, `profile`
   - for Classroom:
     - `https://www.googleapis.com/auth/classroom.courses.readonly`
     - `https://www.googleapis.com/auth/classroom.rosters.readonly`
     - `https://www.googleapis.com/auth/classroom.profile.emails`
     - `https://www.googleapis.com/auth/classroom.coursework.students`
6. Under "Credentials": "Create credentials", "OAuth client ID", kind **Web application**.
7. At "Authorized redirect URIs" put in the address that our page shows: `https://SCHOOL-ADDRESS/school-api/links/accounts/google/back`
8. Google now shows a **client ID** (it ends with `.apps.googleusercontent.com`) and a **client secret**.
9. Type both on our page: UMaster, Connections, Google Classroom, "UAvatar's entry". The secret is sealed and never shown again. Do not send it by mail or in a chat.
10. Press "Publish app". For the rights of Classroom Google checks the app first. This may take weeks. Until then only the test users that you name there can use it. Begin early.

**Then each school** (School Master, Other programs, Google): type the domain, for example `school.example.org`, and switch on "Sign in with Google", "Google Classroom" or both. In the school's own Google admin console the app may have to be allowed for students under 18 ("App access control").

**Then each teacher**: page "Classroom and Teams", "Say yes at Google Classroom".

## 2. Microsoft: sign-in and Teams

**You do this once.**

1. Open `entra.microsoft.com` with an account of the company that may make app registrations.
2. "App registrations", "New registration". Name: "UAvatar School".
3. Kind of accounts: **Accounts in any organizational directory** (every school has its own).
4. Redirect URI: kind **Web**, and the address that our page shows: `https://SCHOOL-ADDRESS/school-api/links/accounts/microsoft/back`
5. Note the **Application (client) ID**. It looks like `00000000-0000-0000-0000-000000000000`.
6. "Certificates & secrets", "New client secret". Copy the **Value** at once; it is shown one time. Not the "Secret ID". Write its end date into your calendar: after that day nobody can sign in with Microsoft until you type a new one.
7. "API permissions", "Microsoft Graph", "Delegated permissions", add exactly these:
   - for signing in: `openid`, `email`, `profile`
   - for Teams: `offline_access`, `EduRoster.Read`, `EduAssignments.ReadWrite`
8. Type client ID and secret on our page: UMaster, Connections, Microsoft Teams, "UAvatar's entry".

**Then each school**: its IT says yes to the app once for the whole school ("Grant admin consent"). The School Admin types two values in School Master, Other programs, Microsoft: the **domain** and the **tenant ID** (Entra admin center, "Overview"), and switches on what the school wants.

**Good to know:** the calls for Teams work only with Microsoft 365 for schools (Education), and only for teams of the kind "Class". Microsoft may also ask you to confirm your company ("publisher verification"). Cost: not known.

## 3. Moodle

Nothing has to be ordered from us or from Moodle. It needs a Moodle with LTI 1.3 (as far as we know, 3.7 or newer) and https.

**The person who looks after the school's Moodle:**

1. With us: School Master, Other programs, Moodle, "Connect a Moodle". Our page shows four addresses to copy.
2. In Moodle: "Site administration", "Plugins", "Activity modules", "External tool", "Manage tools", "configure a tool manually".
3. Choose **LTI 1.3** and kind of key **Keyset URL**. Paste our four addresses: Tool URL, Initiate login URL, Public keyset URL, Redirection URI.
4. Switch on "Supports Deep Linking". Under "Services": "IMS LTI Assignment and Grade Services": use it for grade sync. Under "Privacy": share the name and the e-mail of the person.
5. Save. At the new tool press the small list sign ("View configuration details"). Moodle shows six values.
6. Type them with us on the second tab: Platform ID, Client ID, Deployment ID, Public keyset URL, Access token URL, Authentication request URL. Switch on.

**Then a teacher** adds an "External tool" to a course and presses "Select content": our page opens, the teacher chooses a quiz or a lesson. After the quiz is closed, the marks go to Moodle by themselves.

**"Know people by their e-mail"** may be switched on only if nobody can change their own e-mail in that Moodle. Otherwise a student could come in as somebody else. Without it each person signs in with us once, and after that one click is enough.

Other learning programs with LTI 1.3 (Canvas, Blackboard, itslearning and others) use the same page. They were not tried.

## 4. The school program: student lists every night

Ask the maker of the program: "Do you have OneRoster 1.2 (or 1.1) over REST, with OAuth 2 client credentials? Is it in our contract?" Cost: not known.

Values to type in School Master, Other programs, "Lists that come by themselves":

| Our field | What the maker calls it |
|---|---|
| Address of the lists | OneRoster base URL, often ending with `/ims/oneroster/rostering/v1p2` |
| Address for signing in (token) | Token URL |
| Client ID, Client secret | the same |
| School's number there | `sourcedId` of the school; only if that program holds several schools |

Ask for the right to read lists only. If marks are to go back, ask for the right `gradebook.createput` too.

Then press "Look at the list": you see name by name what would change. Nothing comes in before your yes. After that only the changes come, every night. If a night would take away more people than you allow (10, until you change it), nothing is changed and the page says so.

If the program has no OneRoster over REST: it can often save a OneRoster or an Excel file. "Lists as a file" takes both, today already.

## 5. Books: EPUB and Common Cartridge

Ask the publisher for the book as **EPUB 3 without a lock (DRM)** or as **Common Cartridge** (`.imscc`), and in writing what the school may do with it: may an AI read the text and teach from it? Price: the publisher's.

The file goes into the library like a PDF, with the same questions about the licence. A locked book is refused, and the page says why. Films, sound and programs inside a book are not taken over.

## 6. A program that asks us

Nothing to order. School Master, Other programs, "Keys for other programs": the school makes a key, gives it a narrow right and an end date, and hands it to the other program. The right to change students is separate, and it has a limit for each day.

## If a key or a secret was seen by somebody

- A key of ours: press "Revoke" at once. It stops in the same second.
- A secret of Google or Microsoft: make a new one there, type it on our page, then delete the old one there.
- A secret of the school program: ask its maker for a new one and type it on our page.
