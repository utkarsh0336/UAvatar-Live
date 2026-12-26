# Start here: the session of one module

The name of this folder says which module you are, for example `.claude/worktrees/M05-quizzes`. So this session works for one module of the school platform and for nothing else. The routine of `worklog/START-HERE.md`, its "Next step" and its log belong to module 1, the Avatar Trainer; leave them alone.

**Every start** ("start", "go on" or a greeting from the owner is enough)

1. `git status`, then `git pull --rebase origin main`. You are on a branch of your own (`worktree-M05-quizzes`), but everything goes to `main`: push with `git push origin HEAD:main`. Unfinished work of your module: go on with it.
2. Read [RULES.md](RULES.md), [CONTRACTS.md](CONTRACTS.md), your module `docs/school/modules/<module>.md` and your status `docs/school/status/<module>.md`. The first time also `school/modules/pattern` with its pages: a small complete module to copy from.
3. The first time on this PC: `powershell -ExecutionPolicy Bypass -File school\setup.ps1` (Linux: `bash school/setup.sh`), then `python -m school test`. If Windows has no Python: the setup prints the command to use instead of `python`.
4. Look at `python -m school status`: how far are the others? Is something there that you waited for? Then put it in place of your stand-in.
5. Tell the owner in two lines what is done and what you do now. Then begin. Do not wait for an answer.

**Then, task by task, without asking in between**

1. Read the sections of the requirements PDF that the task names, in `papers` (see below). The PDF is the source of truth: if a prompt here says less than the PDF, the PDF counts.
2. Build it. The tests first where a wall, a number or a mark depends on it.
3. Try every word of "Done when" for real. Open the pages, look at them in three languages and on a phone: `node frontend/scripts/verify-school.mjs <folder> <folder for pictures>`.
4. `python -m school test`, `npm test`, commit, `git pull --rebase origin main`, `git push origin HEAD:main`. Bring your status file up to date in the same commit.
5. The next task.

**Nothing left that can be done?** Write "Waits for" into your status, tell the owner in one line which module and which task you wait for, and stop. He starts you again when it is there.

**"Finish" from the owner, or the context or the limit runs out?** Close what you started, commit, push, status. He may go on with this module on his other PC: what is not on GitHub does not exist there. The next session goes on from there.

## Where things lie

| What | Where |
|---|---|
| The requirements PDF, its text, the list of its 83 lines, the owner's idea, Sofia's kit | `papers` in the private folder of this PC: `%LOCALAPPDATA%\UAvatar-school\papers` (Linux: `~/.local/share/uavatar-school/papers`). Never into git: the repository is public |
| The database and files of your session | the folder with the name of your module beside `papers` |
| Order and dependencies of all tasks | [PLAN.md](PLAN.md) |
| All modules at a glance | `python -m school status` |
