# UAvatar-Live

A self-hosted, real-time conversational avatar web platform: a user picks an avatar and holds a live, video-call-style conversation with it, including natural interruption. Avatar inference runs on our own cloud GPUs (no hosted avatar-rendering APIs).

## Current stage

**Prompt 03: local benchmark tooling (CPU-only) and re-verified model screening.**

> ⚠️ Live inference is **not implemented and not verified**. No model integration, model download, GPU benchmark run, live call, or deployment exists yet. Model speeds quoted in the screening are upstream published claims, not our measurements. All performance targets are provisional.

## Local commands (verified on Python 3.12, standard library only)

Run these from the repo root. None of them start workers, contact a cloud provider, or run inference. Outputs go to the git-ignored `benchmark/runs/`.

```
python -m unittest discover -s benchmark/tests -v                    # CPU-only tests
python benchmark/bench.py validate-corpus benchmark/corpus.json
python benchmark/bench.py validate-config benchmark/config.example.json --corpus benchmark/corpus.json
python benchmark/bench.py validate-config <config> --mode execute      # readiness check, not authorization
python benchmark/bench.py manifest --kind audio --corpus benchmark/corpus.json --entry A01-en-short=<wav>
python benchmark/bench.py validate-events <events.jsonl>...
python benchmark/bench.py summarize <events.jsonl>... [--rate USD_PER_H --billable-hours H]
```

## Documents

| Document | Purpose |
|---|---|
| [AGENTS.md](AGENTS.md) | Working rules for humans and AI agents |
| [docs/PRD.md](docs/PRD.md) | Product requirements, targets, acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Proposed first-milestone architecture |
| [docs/MODEL_SCREENING.md](docs/MODEL_SCREENING.md) | Realtime avatar model screening and conditional recommendation |
| [docs/BENCHMARK_PLAN.md](docs/BENCHMARK_PLAN.md) | How latency and quality will be measured |
| [docs/BENCHMARK_HARNESS_SPEC.md](docs/BENCHMARK_HARNESS_SPEC.md) | Benchmark contract: result fields, timing, stages, budget gates |
| [docs/FIRST_GPU_RUN.md](docs/FIRST_GPU_RUN.md) | Handoff checklist for the first (smoke) GPU run |
| [benchmark/uavbench/](benchmark/uavbench/) | Local benchmark utilities |
| [benchmark/corpus.json](benchmark/corpus.json) | Benchmark text cases (no audio yet) |
| [benchmark/config.example.json](benchmark/config.example.json) | Example run configuration (unknowns = null) |
| [docs/BUDGET.md](docs/BUDGET.md) | GPU budget and cost formula |
| [docs/STATUS.md](docs/STATUS.md) | What has actually been done; blockers; next step |
| [checklist.md](checklist.md) | Phase checklist |
