# Budget

## Known (read-only RunPod inspection, 2026-12-11)
Account and resource identifiers are deliberately left out of this tracked file.
- **Balance:** prepaid, consistent with the ~$105 the user reported (from `get-balance`).
- **GPU price:** RTX PRO 6000 Blackwell Server Edition (96 GB VRAM). From the catalog read: **$2.69/h on Secure cloud**, $1.69/h on Community cloud. The one existing Pod's own price field also reads $2.69/h, for 1 GPU.
- **Pod disk** is billed separately from the GPU price. A past 220 GB-disk Pod in the billing history accrued roughly $0.03/h of disk while running. This is an inference from billing records, not a quoted rate.
- **Network volume storage:** observed at **≈$0.003 per GB per day (≈$0.09/GB/month)**, standard type, from billing history. It bills whether or not any Pod is running.
- **Existing storage:** the account holds 3 standard network volumes totalling 440 GB, ≈$1.32/day (≈$40/month), charged against the same balance. **The user confirmed they belong to the other avatar project.** They are not UAvatar-Live spend and must stay unchanged.
- **Running Pod at inspection:** one Pod was RUNNING at $2.69/h. **The user confirmed it belongs to the other avatar project.** UAvatar-Live must not use it, run commands in it, modify it, stop it or terminate it.

## UAvatar-Live smoke test: AUTHORIZED 2026-12-11 (ref. chat-approval-2026-12-11b-fh-pro-smoke-01): up to $1.39/h, 105 min, $3.00 total; terminate by T+85. Not yet started.

### Earlier history
- An earlier approval reference was **cleared** on 2026-12-11. It arrived in a message that also contained an unfilled template line, so the paid run stays pending until the user re-approves. Not started.
- A **separate, short-lived Pod**: 1× RTX 5090 (32 GB), Secure, **$1.39/h** (catalog read, 2026-12-11), template `runpod-torch-v280`, 30 GB container disk plus a 50 GB Pod volume (deleted on terminate), no network volume.
- Disk: **$0.10/GB/month** while running, ≈$0.011/h for 80 GB. **No ingress or egress fees** (RunPod pricing docs, read 2026-12-11).
- Proposed limits: **105 min and $3.00** total incremental charges. 105 min ≈ $2.45. Planned termination at T+85 ≈ $2.00. Typical run ≈$1.05–$1.40.
- Cutoff schedule and failure path: [FIRST_GPU_RUN.md §3](FIRST_GPU_RUN.md#3-time-cost-and-the-cutoff-schedule). Re-read the rate before launch.
- The shared account balance is **not** a spending authorization.

## Still unknown
- Per-run spend caps. None have been authorized.
- The provider-reported charge for any UAvatar-Live test (none has run).
- Data-transfer charges, if any.

No call-capacity estimate is made until it is measured.

## Formula
```
compute cost = Σ (worker runtime hours × complete worker hourly rate)
```
- "Complete worker hourly rate" = the full price of the Pod/worker as billed (all GPUs in it, plus any per-Pod CPU/RAM charge), not per-GPU price.
- Runtime is counted from when the resource starts billing until it is stopped/terminated — **including idle time, setup, weight downloads, and warm-up**. An allocated GPU that is doing nothing still costs money.

Non-compute charges, tracked separately:
- Container/volume disk and network volume storage (may bill even while Pods are stopped).
- Data transfer, if applicable.
- External ASR/LLM/TTS API usage (none authorized yet).

## Rules
- Each benchmark or test run gets an explicit cap before it starts; caps are never silently raised.
- Do not assume 24/7 operation. Do not estimate concurrent call capacity without measurement.
- Record actual spend per run (start/stop times, rate, total) in `docs/STATUS.md`.

## Spend log
| Date | Run | Resource | Hours | Rate | Cost |
|---|---|---|---|---|---|
| — | none yet by this project | — | — | — | $0 |
