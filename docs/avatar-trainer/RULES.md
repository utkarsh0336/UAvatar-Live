# Avatar Trainer: rules

The 18 prompts say "Work by RULES.md" and "Finish as in RULES.md". The kit in Downloads (25 December 2026, 13:44) does not have that file. So these are the owner's rules
from the prompt that came with this kit, put together here on 25 December 2026. **When a newer kit brings its own RULES.md, that one replaces this file.**

## Start

Do the routine "Start" in [worklog/START-HERE.md](../../worklog/START-HERE.md). Then read [STATUS.md](STATUS.md), [PLAN.md](PLAN.md) and the prompt that is next in [prompts](prompts/README.md).

## Work

- One prompt at a time, exactly as it stands in its file. Then stop and report.
- A prompt is done only when every line under "Done when" is true and has really been tried.
- PLAN.md leads for this module, the prompts lead over PLAN.md. The lists in `trainer/data` are finished work: use them, do not invent new ones.
- Something needs the desktop and this is the laptop: note it in STATUS.md under "Waits for the desktop" and go on with what can be done here.
- The owner has to look at something (pictures, voices, clips): show it, and go on with other work until they answer.

## Money

Free first. Prompts 1 to 13 and 18 cost ₹0: no rented GPU, no account, no paid service, no key. Prompts 14 to 17 start only with the owner's place and limit, or their yes.
Free models of `trainer/data/models.json` may be loaded onto the desktop from prompt 9 on: tell the size first, and check that at least 100 GB are free.

## Allowed for this module

- Install free Python and npm packages, for Python in an environment of its own outside the repository.
- Commit and push to `main`: small commits that start with "[trainer]", `git pull --rebase` and all quick tests before each push. Never force a push.

## Not allowed

- Change the sales avatar, Sofia, `backend/`, `benchmark/`, `education/`, `deploy/` or any server. Copy useful code into `trainer/` instead.
- Change the look of the website. Without the switch `VITE_TRAINER=1` the site stays exactly as it is.
- Put photos, clips, sounds, models, keys or the plan PDF into git.
- Say that something works when it was not tried. Everything that is only practice carries a label: still pictures, stand-in voice, example numbers.

## Quality

- Works on Windows. Plain, short code; few packages. Tests need no GPU and no internet.
- Look at the own result: open the pages in a browser, take screenshots, look at every picture and clip before the owner sees it. Hands, fingers and eyes first.
- If something fails twice: write down why, take the simplest other way, or ask one clear question.

## Finish

1. Run the tests. Commit and push, so that the work can go on at the other device.
2. Bring STATUS.md up to date: next prompt, table of the prompts, measured numbers, open questions, money. Then the routine "Finish" in [worklog/START-HERE.md](../../worklog/START-HERE.md).
3. Tell the owner in simple Hindi, in Roman letters: what works now and how they can see it (command or page), what was tested, what was not tested, and what is needed from them.
