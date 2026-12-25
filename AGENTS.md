# AGENTS.md — Working rules for UAvatar-Live

These rules apply to every human or AI agent working in this repository.

## Scope and process
- Work incrementally, only within the currently authorized prompt/task. Do not start the next prompt early.
- Preserve unrelated work. Read existing files before changing them.
- The separate image + script → recorded-video project is out of scope; never modify it from here.
- Ask for missing information only when it blocks the current task; otherwise proceed and record the assumption.
- After every prompt, update `docs/STATUS.md` (completed work, evidence, blockers, next steps) and `checklist.md`.
- The module Avatar Trainer (`trainer/`) keeps its own status instead: `docs/avatar-trainer/STATUS.md`.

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
