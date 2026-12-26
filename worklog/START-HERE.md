# Start here: one log for both devices

This folder is the common memory of the desktop and the laptop. Claude reads this file first in every session, on both devices, and goes on by itself with "Next step".
What was done on which day stands in one file for each day: [2026-12-26.md](2026-12-26.md) is the newest, [before-2026-12-25.md](before-2026-12-25.md) holds everything before it.
The owner's plan for the work of now is the PDF [Avatar_Trainer_backend_prompts_English.pdf](Avatar_Trainer_backend_prompts_English.pdf). The same 18 prompts as text, one file each: [prompts](../docs/avatar-trainer/prompts/README.md).

**Aapke liye (simple Hindi):**

1. VS Code mein repo folder kholo aur Claude Code start karo.
2. Likho: **start**. Claude khud `git pull` karega, yeh file padhega aur "Next step" se kaam aage badhayega.
3. Device badalna ho to likho: **device change**. Claude test karega, aaj ki file likhega, push karega aur batayega ki koi file haath se copy karni hai ya nahi.
4. Ek time par sirf ek device. "device change" ka jawab aane ke baad hi doosra device chalao.

**Laptop par pehli baar** (sirf ek baar; uske baad "start" kaafi hai). Pehle `avatar-trainer-kit (1).zip` (43 MB) laptop ke Downloads mein rakho, phir yeh message Claude ko do:

```text
Is repo (UAvatar-Live) par aage ka kaam karo. Desktop par Avatar Trainer ke prompt 1 se 4 poore ho chuke hain aur GitHub par hain. Ab is laptop par prompt 5 se khud aage badho.

1. Pehle "git status", phir "git pull --rebase origin main". Is laptop par koi aisa change mile jo kisi log mein nahi likha hai, to usse chhedne se pehle mujhse poochho.
2. worklog/START-HERE.md padho aur uska "Start" karo. Phir docs/avatar-trainer mein RULES.md, STATUS.md aur PLAN.md padho.
3. Kit (avatar-trainer-kit (1).zip) Downloads mein hai. Ek baar setup chalao: powershell -ExecutionPolicy Bypass -File trainer\setup.ps1
   Phir saare tests: python -m trainer test (agar laptop par Python nahi hai, to "python" ki jagah wahi command lo jo setup ke ant mein dikhe). Sab pass hone chahiye, tabhi aage badho.
4. docs/avatar-trainer/prompts/05.md ka kaam poora karo: "Done when" ki har line sach mein try karo, saare tests chalao, aur jo bane usse khud dekho.
5. Prompt poora hone par: commit, git pull --rebase, main par push, GitHub ke checks green, phir STATUS.md aur worklog update. Uske baad agla prompt khud shuru karo: 5, 6, 7. Ek time par ek hi prompt.
6. Prompt 7 ke baad ruk jao aur mujhe batao: 8 se 12 desktop par honge. 14 se 17 mere haan aur rupaye ki limit ke bina kabhi shuru mat karo.
7. Kharcha 0 rupaye: koi cloud GPU, paid service ya naya account nahi. Photo, awaaz, key ya private file git mein kabhi nahi. Live website ko mat chhedo.
8. Mujhe chhote, simple Hinglish mein jawab do, time IST mein. Har prompt ke baad batao: kya ban gaya, main kaise dekhu, kya test hua, kya nahi hua.
```

## Now

| | |
|---|---|
| **Turn** | free since the evening of 26 December 2026: the laptop may go on |
| **Handed over** | yes, all code is on GitHub. The desktop may still make clips at night: that changes only its private folder, nothing in git |
| **Next step** | Avatar Trainer, **prompt 13 of 18**, only when the owner says so: [AMD, Modal and RunPod, ready but not used](../docs/avatar-trainer/prompts/13.md), after the [rules](../docs/avatar-trainer/RULES.md) and the [status](../docs/avatar-trainer/STATUS.md) of the module. The desktop stopped after 12. Still open from prompt 10, only on the desktop: the clips that the owner has to accept (table in STATUS.md of the module). Prompts 14 to 17 only with the owner's yes and a limit in rupees |
| **Waits for the owner** | nothing for prompts 6 and 7. The six pictures of the cards, see "Only on one device" |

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

Only one device works at a time. Never both.

## Everything so far

| Part | What it is | State | More |
|---|---|---|---|
| Website | first page, avatar cards, microphone check, call room | live on uavatar-live.ubossai.com since 25 December 2026, 12:45 IST | [STATUS](../docs/STATUS.md) |
| Nancy, voice call | speaks English like a good salesperson, only with facts from checked cards; can be interrupted | live; natural conversation since 23 December; no call was made on the live site after the deploy of the 25th | [SALES_NANCY](../docs/SALES_NANCY.md) |
| Nancy, knowledge and training | sales library, own small router model, speech on the RTX 3050 | phase 2 closed by the owner on 22 December; learning gestures from video waits for new recordings | [STATUS](../docs/STATUS.md) |
| Nancy, live video call | FlashTalk-14B on eight rented GPUs was fast enough in a test on 22 December | not live; every run needs the owner's yes and a limit | [plan](../docs/FLASHTALK_LIVE_PLAN.md) |
| Sofia | 3D avatar on the first page: 215 recorded lines, chosen by fixed rules, no language model | live | [STATUS](../docs/STATUS.md) |
| Education prototype | Nancy teaches at a chalkboard | a prototype, not part of the website | [README](../education/README.md) |
| **Avatar Trainer** | photos in, a teacher at a smart board out | **being built now**: prompts 1 to 9, 11 and 12 of 18 are done, 10 is ready in code and its clips wait for the owner. The whole way works in the browser. Pictures, poses, the first clips and the voice are real now; the live face is ready, but live it needs a larger card | [STATUS](../docs/avatar-trainer/STATUS.md), [prompts](../docs/avatar-trainer/prompts/README.md), [the owner's PDF](Avatar_Trainer_backend_prompts_English.pdf) |
| Work of 23 December on the desktop | sales, education and training as modules, classroom, 20 avatars | set aside, not on GitHub: local branch `backup/studio-classroom-2026-12-23` on the desktop. It clashes with the new website. Do not merge it unless the owner asks | |

## What the owner has decided

- **GitHub:** the repository is public, and that is fine for the owner (25 December 2026). So nothing private may ever go in. Only `main`. No other branches there, never a forced push. Both devices pull before the work and push after it.
- **Avatar Trainer:** when a prompt is completely done, the next one starts without asking (25 December 2026). The desktop stopped after prompt 4; from prompt 5 on the owner goes on from the laptop. Prompts 14 to 17 still need the owner's yes, with a place and a limit.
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
| Desktop | RTX 3050: prompts 8 to 12 and 18 of the Avatar Trainer | real work on a GPU |
| Desktop | the finished pictures, poses, clips and voice of the avatar Eitan, in the private folder of the module (`avatars/eitan`), and the page to look at them | the teacher with real movements on the laptop. Everything else (code, tests, prompt 13) works without them. The owner copies that folder by hand, never through git |
| Desktop | sales library, router model and GPU speech of Nancy, outside the repository | Nancy at full speed on this PC; the live site does not need them |
| Both, by hand | the newest `avatar-trainer-kit*.zip` in Downloads; `.env` files | the private files of the Avatar Trainer, unpacked by its setup command; keys never go into git or into the chat |

## Hands off

- Never write a key, a password, a photo, a voice, a private path of the server or a person's data into this folder: it is in git, and the repository can be read by others.
- Other projects share the server and the cloud account. Never stop, change or delete anything that this project did not make.
- The project that turns an image and a script into a recorded video is not ours. Do not touch it.
