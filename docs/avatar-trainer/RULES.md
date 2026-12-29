# Rules for every session

These rules hold for every prompt in `prompts/`. AGENTS.md holds too. Where the two differ for this module, this file is right.

## Start
1. `git status`, then `git pull --rebase`. Unfinished work of this module: go on with it. Other uncommitted changes: stop and ask me.
2. Read `STATUS.md`, `PLAN.md` and the prompt that I gave you. Do exactly this one prompt. If an earlier prompt is not done, stop and tell me.
3. Find out which device this is (`nvidia-smi`: the desktop has an RTX 3050, the laptop has none). If something needs the other device, write it into STATUS.md under "Waits for the desktop" and do the rest.
4. Tell me in two lines what you do now. Then start. Do not wait for an answer.

## Money
- Prompts 1 to 13 cost 0 rupees. No rented GPU, no paid service, no account.
- A rented GPU needs my yes in the chat for this one run, with a place, a number of GPUs and a limit in rupees. The limit is a wall, not a goal.
- After every rented run: prove that no machine is left, and write the real cost into STATUS.md.

## Git
- You may commit and push to `main` for this module. Small commits that start with `[trainer]`. Before each push: `git pull --rebase` and the quick tests. Never force a push.
- Before the very first push: if the repository opens without a login, the code is public. Tell me and wait for my answer.
- Never in git: photos, clips, sounds, models, consent forms, keys, the private folder.
- `.gitignore` hides folders named private, avatars, inputs, consent, models, weights, checkpoints, outputs, recordings, logs, build, dist and env. Never give a code folder one of these names.

## Hands off
- The sales avatar, Sofia, `backend/`, `benchmark/`, `education/`, `deploy/` and every server. Copy useful code into `trainer/`; do not change it there.
- The look of the website. Without the switch `VITE_TRAINER=1` the site stays exactly as it is.
- `trainer/data` is finished work. Change a value only when a prompt says so, and note the old value in STATUS.md.

## Honest
- Never say that something works when you have not tried it. Never invent a number.
- Label everything that is only practice: still pictures, stand-in voice, stand-in face, example numbers.
- An AI-made teacher is never shown as a real person. The label "AI teacher" is on his picture the whole time he is seen, in full screen and in every film that leaves the page too, not only when somebody asks (the owner, 29 December 2026; requirements 9.3).

## One camera (the owner, 29 December 2026)
- The camera is fixed for the whole lesson, as in a class that is filmed for YouTube. No cuts, no second camera, no zoom.
- Only his hand writes. No word, line or mark appears on the board by itself.

## Quality
- It has to work on Windows. Plain, short code, few packages, exact versions. Tests need no GPU and no internet.
- Before you use a model or a library: read its own page of today. Names and options change.
- Look at your own result: open the page, take a screenshot, look at every picture and clip before I see it. Hands, fingers and eyes first.
- Every message that I can see is one plain sentence: what happened and what I can do.
- Something fails twice: write down why, take the simplest other way, or ask me one clear question.

## Finish
1. Try every line under "Done when". Run all tests. Commit and push.
2. Bring `STATUS.md` up to date: the table, the next prompt, measured numbers, open questions, money.
3. Tell me in simple Hindi, in Roman letters: what works now and how I can see it (command or page), what you tested, what is not tested, what you need from me.
4. If the context or my limit runs out before the end: commit, push, STATUS.md. The next session goes on from there.
