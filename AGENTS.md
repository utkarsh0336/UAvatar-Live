# AGENTS.md — Working rules for UAvatar-Live

These rules apply to every human or AI agent working in this repository.

## A session of one module of the school platform
- If the name of this folder begins with M and two digits (for example `.claude/worktrees/M05-quizzes`), the session works for that module only. Read [docs/school/START.md](docs/school/START.md) and do what stands there. Its rules are in [docs/school/RULES.md](docs/school/RULES.md); the next section and the log in `worklog/` are then not for you.
- Any other name: go on with the next section.

## Every session: one common log for two devices
- The owner works on a desktop and on a laptop, one at a time. The folder `worklog/` is the common memory of both.
- **First thing in every session, before anything else:** do the routine "Start" in [worklog/START-HERE.md](worklog/START-HERE.md) and go on with "Next step" there. A greeting, "start" or "go on" from the owner is enough for that. If the owner asks for something else, do the routine first and then what they ask.
- After every finished step and before the session ends: the routine "Finish" in the same file. The work of the day goes into `worklog/YYYY-MM-DD.md`.

## Scope and process
- Work incrementally, only within the currently authorized prompt/task. Do not start the next prompt early.
- Preserve unrelated work. Read existing files before changing them.
- The separate image + script → recorded-video project is out of scope; never modify it from here.
- Ask for missing information only when it blocks the current task; otherwise proceed and record the assumption.
- After every prompt, update `docs/STATUS.md` (completed work, evidence, blockers, next steps) and `checklist.md`.

## School platform
- `school/`, `frontend/school.html`, `frontend/src/school` and `docs/school` belong to the sessions of the modules 2 to 16, which work side by side in folders of their own. The session of the Avatar Trainer (module 1) leaves them alone, except for a line in a status file there.

## Avatar Trainer
- The custom module in `trainer/` turns photos of one person into a teacher at a smart board. Its rules, plan, 18 prompts and status are in [docs/avatar-trainer](docs/avatar-trainer/STATUS.md): read `RULES.md` and `STATUS.md` there before you work on it.
- One prompt at a time. Prompts 14 to 17 never start without the owner's place and limit, or their yes.
- It keeps its own status in that folder, not in `docs/STATUS.md` and `checklist.md`.

## Honesty and evidence
- Never fabricate generated media, benchmark results, test passes, latency numbers, or deployment status.
- Label any scaffolding (static portrait, prerecorded clip, audio-only reply, mock animation) as scaffolding. It never counts as the live-avatar milestone.
- Performance targets are provisional until measured per `docs/BENCHMARK_PLAN.md`.
- Do not claim knowledge of HeyGen's (or any vendor's) private models or infrastructure.

## Cloud and spend
- Do not launch, stop, terminate, or modify cloud resources (RunPod or other) without explicit authorization for that specific action.
- Treat budgets as hard caps once provided (see `docs/BUDGET.md`); never silently increase them.
- Do not choose, activate, or call paid APIs/services unless explicitly authorized.
- No hosted avatar-rendering APIs (HeyGen, LiveAvatar, Tavus, etc.). Avatar inference is self-hosted.

## Prompt 01 restrictions (foundation only)
- No downloading model weights, installing dependencies, building containers, running inference, or starting paid APIs.

## Repository hygiene
- Never commit secrets, `.env` files, personal media, model weights, generated outputs, or raw conversation recordings.
- `.env.example` may exist with placeholder values only.
- Do not invent Git author details; do not add remotes or push without authorization.

## Assets and licensing
- Use only avatar likenesses/voices with documented consent from the person depicted.
- Check code licences and model-weight licences separately before adoption. Flag unclear or non-commercial terms explicitly.

## Architecture
- Keep vendor-specific voice (ASR/TTS), LLM, avatar-model, and transport integrations behind replaceable interfaces.
