# Start here: one log for both devices

This folder is the common memory of the desktop and the laptop. Claude reads this file first in every session, on both devices, and goes on by itself with "Next step".
What was done on which day stands in one file for each day: [2027-01-02.md](2027-01-02.md) is the newest, [2027-01-01.md](2027-01-01.md) the day before, [before-2026-12-25.md](before-2026-12-25.md) holds everything before it.
**Does the name of this folder begin with M and two digits (`.claude/worktrees/M05-quizzes`)?** Then stop here: the session works for one module of the school platform, and [docs/school/START.md](../docs/school/START.md) is its start.
The owner's plan for the work of now is the PDF [Avatar_Trainer_backend_prompts_English.pdf](Avatar_Trainer_backend_prompts_English.pdf). The same 18 prompts as text, one file each: [prompts](../docs/avatar-trainer/prompts/README.md).

**Aapke liye (simple Hindi):**

1. VS Code mein repo folder kholo aur Claude Code start karo.
2. Likho: **start**. Claude khud `git pull` karega, yeh file padhega aur "Next step" se kaam aage badhayega.
3. Device badalna ho to likho: **device change**. Claude test karega, aaj ki file likhega, push karega aur batayega ki koi file haath se copy karni hai ya nahi.
4. Ek time par sirf ek device. "device change" ka jawab aane ke baad hi doosra device chalao.

**Laptop par yeh message Claude ko do** (sirf ek baar, 29 December 2026 ke handoff ke liye; uske baad **start** kaafi hai). Pehle `live-avatars-laptop.zip` laptop ke Downloads mein rakho:

```text
Is repo (UAvatar-Live) par aage ka kaam karo. Desktop ne 29 December 2026 ki shaam ko apna kaam GitHub par daal diya hai. Ab kaam sirf is laptop par chalega.

1. Pehle "git status". Is laptop par do adhoori local branches aur private files hain: unhe mat chhedo. Phir "git pull --rebase origin main". Koi change mile jo kisi log mein nahi likha hai, to pehle mujhse poochho.
2. worklog/START-HERE.md padho aur "Start" karo. Phir worklog/2026-12-29.md ka aakhri hissa "Hand-over", aur docs/STATUS.md ke sabse upar wale hisse.
3. Private zip "live-avatars-laptop.zip" Downloads mein hai. Uska README.txt padho aur waise hi rakho. Zip na mile to mujhe batao.
4. Tests chalao: backend ke "python -m tests.<naam>" (jin files mein __main__ nahi hai unke liye "python -m unittest tests.<naam>"), frontend mein "npm install" aur "npm test", aur "python -m trainer test".
5. Mujhse yeh sawaal ek-ek karke poochho, main jawab dunga, khud se kuch assume mat karna:
   a) Jarvis ki awaaz: 1, 2 ya 3 (zip mein voices\index.html)
   b) SPM mein cards kaun approve karega (unhe zip ka spm\approve-first.html dikhana hai)
   c) catalogue Rev04 sahi hai ya website wala Rev05
   d) UBOSS ke cards theek hain ya nahi: naam aur phone number bol sakte hain? partner commission bol sakte hain? 30 din ka pilot kis product ke liye hai?
   e) public call ke page ke texts theek hain ya nahi (frontend/src/visit/visit.ts aur frontend/src/home/calls.ts)
   f) Jarvis ki tasveer: 1, 2 ya 3 (zip mein jarvis-pictures\all.jpg; sunte hue clips teeno ke liye bane hain)
   g) kaam local branch par ho aur poora hone par main mein jaye: theek hai?
6. Phir PDF (zip ke folder "papers" mein) ka Prompt 0 ka bacha hissa: Modal par kya chal raha hai, kya rakha hai, storage ka roz ka kharcha, bacha credit. Sirf dekhna. Modal par rakhe models 31 December ko delete hone ka plan hai: kuch delete hone se pehle mujhse poochho.
7. Uske baad PDF ka Prompt 2 (chehre ki speed). Pehle docs/LIVE_CALL_NOTES.md padho: AVTR-1 company ke liye bina likhit permission ke nahi, FlashHead Lite public site par nahi, FlashHead Pro theek hai. Pehle cost batao aur meri haan ka intezaar karo. GPU ka ek second bhi meri haan, jagah aur limit ke bina nahi.
8. Ek prompt poora hone par ruko aur report do. Main "next" likhunga.
9. Repo public hai: SPM ya UBOSS ke cards, photo, awaaz, key ya limit git mein kabhi nahi. work\trial ke cards approved nahi hain, server par kabhi nahi. Live website ko mat chhedo.
10. Mujhe chhote, simple Hinglish mein jawab do, time IST mein.
```

## Now

| | |
|---|---|
| **Turn** | the desktop, since 2 January 2027, 09:17 IST |
| **Handed over** | **no: the desktop is at work** ([log](2027-01-02.md)). Private files (faces, films, voices) come in `real-call-laptop.zip`, see [the log](2026-12-30.md) |
| **Next step** | **Before everything else: the last part of [2027-01-02.md](2027-01-02.md)**: what can be done without a card, without a person outside and without a word of the owner is done; the same part names what is left and for whom it waits. With the owner's yes the first things are the run on the rented card and the lists of calls for help with the model of the live call; the design of the panels Admin, Dev, Quality and Live belongs to the owner's own session "Panel-Design" (word of 2 January 2027), other sessions leave it alone; the run on the rented card waits for the owner's place, minutes and limit ([GPU-RUNBOOK.md](../docs/GPU-RUNBOOK.md)). After that: **First: read the log of the owner's first live calls with the new knowledge** (live for Jarvis and Nancy since 31 December, 14:58; [KNOWLEDGE.md](../docs/KNOWLEDGE.md), [log](2026-12-31.md)) and repair what they show; then Sofia's other recordings for the live site, where she answers from the papers since 31 December, 18:30 (end of the [log](2026-12-31.md)). **0. First, on the owner's word of 29 December, the live call with Jarvis and Nancy:** the private paper with the prompts 0 to 10, state in [2026-12-29.md](2026-12-29.md), “Hand-over from the desktop”. State on 30 December, 11:15 IST ([log](2026-12-30.md)): the calls are **live on uavatar-live.ubossai.com with video** on the owner's word, and the owner has made calls there with a picture; all of it is in `main`. What is left needs the owner: SPM's approver for the cards, test callers and real phones (prompts 6 and 9), a yes for LiveKit (prompt 8) and for every GPU test of ours. Next to look at in a call: a question while the avatar still speaks, and Nancy on the live site. **1. The new UI is built** into the education module since the night of 31 December 2026, on the owner's word of 21:07: [M22](../docs/school/status/M22.md) says what is where, what is practice and what is not there yet. Next: what the owner finds in it, then the list “Not there yet”. It runs on this PC only; a server needs the owner's word. **2. Avatar Trainer, [prompt 14](../docs/avatar-trainer/STATUS.md):** all models are decided since 29 December 2026: [MODELS.md](../docs/avatar-trainer/MODELS.md). The code for its first two proofs (the faster live face, his films with AptAvatar) is written since 29 December 2026 and has not run: each run needs the owner's yes and a limit, and AptAvatar first the licence of its weights. A lesson has one fixed camera now, and only his hand writes. The turns to the board and back are the weakest movement: they need the GPU, best with the video of a real adult. Of the yes of 27 December one more round of clips and one recording of his talk are left. Only the lead session starts them, never two at once. **3. School platform:** the open tasks of the [plan](../docs/school/PLAN.md). Prompts 15 to 17 only with a new yes of the owner, a place and a limit in rupees |
| **Waits for the owner** | The list at the end of [2027-01-02.md](2027-01-02.md). The word about the new demo with the fixed camera. A yes with a limit for the first proof (the faster live face). Whether the makers of AptAvatar may be asked about the licence of their weights, and what to do about Vidu S3. What to change in the new pages of the education module, and whether it may be prepared for a server. One question for the design that the owner answers later: does a training start at once, or only after the yes of the platform's owner? Later the choice between the old and the new try of each of the twelve clips. The six pictures of the cards, see “Only on one device” |

## Routine

**Start** (Claude does this without being asked)

1. Which device is this? The graphics card says it: NVIDIA RTX 3050 is the desktop, Intel Iris the laptop.
2. `git status`, then `git pull --rebase origin main`. If there are changes that no log explains, ask the owner before touching them.
3. Read this file, the newest day file, and what "Next step" links to.
4. "Handed over" says no, and the turn belongs to the **other** device? Then its last work may not be on GitHub yet. Ask the owner one question about it before going on.
5. Tell the owner in two lines where we stand and what comes now. Then start.

**While working**

- After every finished step: quick tests, commit, `git pull --rebase`, push to `main`. A limit or a power cut then costs one step at most.
- The first commit of a session puts this device and the time (IST) under "Turn", and "no" under "Handed over". Every push keeps "Next step" true.

**Finish** (also when the owner writes "device change", and before a limit or the context runs out)

1. Run the tests. Nothing half-finished without a note. After the push the checks on GitHub have to be green too: https://github.com/utkarsh0336/UAvatar-Live/actions
2. The file of the day, `worklog/YYYY-MM-DD.md` (date in India): one section for each session with device and time. Done, how it was tried, what is open, what comes next. Short: facts, not stories.
3. This file: "Now", and the table below if a state has changed. Results and numbers of a module stay in its own STATUS file; here is only the link.
4. Commit and push. Look at GitHub's `main` to prove that everything arrived. Then "Handed over" may say yes.
5. Private files that the other device needs are never in git: name each one and where the owner has to copy it.

Only one device works at a time. Never both. (Several sessions on that one device are fine: the modules of the school platform.)

## Everything so far

| Part | What it is | State | More |
|---|---|---|---|
| Website | first page, avatar cards, microphone check, call room | live on uavatar-live.ubossai.com since 25 December 2026, 12:45 IST | [STATUS](../docs/STATUS.md) |
| Jarvis and Nancy, video call | answer from the cards of SPM and UBOSS; a rented GPU starts with the call and ends with it | live since 30 December 2026, 10:11 IST; ready after about 3 minutes | [STATUS](../docs/STATUS.md), [GO_LIVE](../docs/GO_LIVE.md) |
| Nancy, voice call | speaks English like a good salesperson, only with facts from checked cards; can be interrupted | live; natural conversation since 23 December; no call was made on the live site after the deploy of the 25th | [SALES_NANCY](../docs/SALES_NANCY.md) |
| Nancy, knowledge and training | sales library, own small router model, speech on the RTX 3050 | phase 2 closed by the owner on 22 December; learning gestures from video waits for new recordings | [STATUS](../docs/STATUS.md) |
| Nancy, live video call | FlashTalk-14B on eight rented GPUs was fast enough in a test on 22 December | not live; every run needs the owner's yes and a limit | [plan](../docs/FLASHTALK_LIVE_PLAN.md) |
| Sofia | 3D avatar on the first page: 215 recorded lines, chosen by fixed rules, no language model | live | [STATUS](../docs/STATUS.md) |
| Education prototype | Nancy teaches at a chalkboard | a prototype, not part of the website | [README](../education/README.md) |
| **Avatar Trainer** | photos in, a teacher at a smart board out | **being built now**: prompts 1 to 9, 11 and 12 of 18 are done, 10 is ready in code, 13 is ready for Modal, and 14 goes on. All twelve clips of prompt 10 are made again on Modal; two of them passed the three judges on 27 December 2026 (`wait_1`, `write2_1`), the others are not shown. The old ones stay and the owner chooses in the end. The whole way works in the browser. Pictures, poses, the first clips and the voice are real now; the live face is ready, but live it needs a larger card | [STATUS](../docs/avatar-trainer/STATUS.md), [prompts](../docs/avatar-trainer/prompts/README.md), [the owner's PDF](Avatar_Trainer_backend_prompts_English.pdf) |
| **School platform** | sixteen modules after the owner's requirements PDF: classes, people, knowledge, quizzes, reports, languages, offline and more. The Avatar Trainer is module 1 | **being built now** by one Claude Code session for each module, side by side on one PC, each in its own worktree (`.claude/worktrees/M05-quizzes`). A first version of every module is on `main` since 27 December 2026. `npm --prefix frontend run show` starts the whole school with practice data, `school\open` shows how far each one is | [plan](../docs/school/PLAN.md) |
| Work of 23 December on the desktop | sales, education and training as modules, classroom, 20 avatars | set aside, not on GitHub: local branch `backup/studio-classroom-2026-12-23` on the desktop. It clashes with the new website. Do not merge it unless the owner asks | |

## What the owner has decided

- **The twelve clips again** (27 December 2026): some of the twelve clips of prompt 10 look robotic, so none is final. All twelve are made again on a rented GPU (Modal) with the whole Wan 2.2 model: not 4 bit, 20 steps with guidance instead of four. The old ones stay; the owner chooses in the end. No clip is made on the laptop.

- **The new UI** (28 December 2026): today's UI is too full. The new one is first a design in Claude Design, which the owner can change by hand. The UI of the project stays exactly as it is until the owner says “final”; only then it is built. Few large things on a page, the rest one press deeper, no empty space, very easy for everybody, computer and phone. The owner of the platform gives everybody their access, and each person sees only that. A planned class shows itself at its students.

- **GitHub:** the repository is public, and that is fine for the owner (25 December 2026). So nothing private may ever go in. Only `main`. No other branches there, never a forced push. Both devices pull before the work and push after it.
- **Sixteen modules** (26 December 2026): one Claude Code session for each, side by side on the PC that has the turn: from the night of 26 December on the laptop, from 28 December on the desktop. The aim is 20 January 2027. This log, "Now" and "Next step" are only for module 1, the Avatar Trainer. The others keep their status in `docs/school/status`. Only Claude Code, no other AI.
- **Avatar Trainer:** when a prompt is completely done, the next one starts without asking (25 December 2026). The desktop stopped after prompt 4; from prompt 5 on the owner goes on from the laptop. Prompts 14 to 17 still need the owner's yes, with a place and a limit.
- **Clips** (26 December 2026, replaced on 27 December 2026 by “The twelve clips again” above): none of the twelve is final, all twelve are made again on Modal, the old ones stay and the owner chooses in the end.
- **Money:** free first. No rented GPU, no paid service, no new account without the owner's yes to exactly that run, with a limit in rupees. The desktop's own RTX 3050 may be used.
- **Answers to the owner:** simple Hindi in Roman letters, short. Times in IST. Show pictures and demos where there are any.
- **Avatars:** they have to look like a real person: natural, never generated or robotic, and the face must never change. An AI-made teacher is never called a real person. No job labels: any avatar can do anything.
- **Nancy** speaks only English, and behaves the same in voice and video calls. No answer twice in the same words.
- **Teaching:** for the whole world, no NCERT and nothing that looks made for India only. Live video, no voice-only class. The teacher stands at the board, writes, explains, goes on alone, and can be asked at any time.
- **Modules** stay separate, each in its own folder.
- **Real people** only with their signed consent. No recordings of students.

## Only on one device

| Device | What | Needed for |
|---|---|---|
| Laptop | six pictures of the cards in `frontend/public/local-media/`: `noa.jpg`, `eitan.jpg`, `riya.jpg`, `daniel.jpg`, `meera.jpg`, `kabir.jpg` | the cards on the desktop show letters until they are copied |
| Laptop | key and script for the deploy of the website | a new deploy |
| Laptop | `frontend/public/local-media/jarvis.jpg`, the new picture of Jarvis, and the private folder `live-avatars` (cards, pictures, scripts for the calls) | the live call on that device; the card of Jarvis shows a letter without the picture |
| Laptop | the private folders of the trainer and of the school: Eitan's new clips, films and voice, the practice school, the signed PostgreSQL, the tools and a copy of the new design | the same state on the desktop. The code and its tests work without them |
| Laptop | two unfinished pieces in local branches: the fifth round of his live talk (`d609663`, no reviewer has looked at it) and a nearer camera for his films (`812a33a`, no judge has looked at it) | only this work; `main` is complete without them |
| Desktop | `live-avatars-laptop.zip` in the private folder: fact cards of SPM and UBOSS (not approved), 60 answers, voices of Jarvis, the paper | the live call with Jarvis and Nancy; the owner carries it over by hand, never through git |
| Desktop | RTX 3050: prompts 8 to 12 and 18 of the Avatar Trainer | real work on a GPU |
| Desktop | the avatar Eitan (pictures, poses, twelve clips, voice, the lesson) and the page to look at the clips, all in one file: `eitan-laptop.zip` (83 MB), in the private folder of the module | carried over by hand on 27 December 2026, never through git; since then the laptop has the newer state. A README in it says where it goes: `eitan` into `avatars` of the private folder of the module, after the old `eitan` there has been put aside; `demo/index.html` opens in any browser. Everything else (code, tests, prompt 13) works without it |
| Desktop | sales library, router model and GPU speech of Nancy, outside the repository | Nancy at full speed on this PC; the live site does not need them |
| Both, by hand | the newest `avatar-trainer-kit*.zip` in Downloads; `.env` files | the private files of the Avatar Trainer, unpacked by its setup command; keys never go into git or into the chat |

## Hands off

- Never write a key, a password, a photo, a voice, a private path of the server or a person's data into this folder: it is in git, and the repository can be read by others.
- Other projects share the server and the cloud account. Never stop, change or delete anything that this project did not make.
- The project that turns an image and a script into a recorded video is not ours. Do not touch it.
