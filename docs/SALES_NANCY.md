# Sales Nancy (opt-in flag `SALES_NANCY`)

Status 2026-12-14: implemented and tested **offline only** (fixtures). Not deployed, not run against Groq, not tried
with a microphone. A passing fixture test is not a successful sales call.

## What it does
With `SALES_NANCY=1`, the system message for each turn becomes:
sales persona (adapted from the kit's `NANCY_SALES_EN.txt`) + the host's unchanged English-only rules
(`LANGUAGE_RULES`, including the `[[REPEAT_IN_ENGLISH]]` fallback) + the unchanged emotion-tag rules
+ (video replies rule if that mode is used) + reviewed product facts + **one** meeting-status sentence.

The call path is unchanged: still one streaming Groq request per turn, the same model, `max_completion_tokens`,
emotion parser, short first TTS clause, speculative start at the 300 ms pause, barge-in cancel and
merge, Whisper/Kokoro/MuseTalk/FlashHead, GPU manager and budgets. Nancy still speaks only after the visitor
does (no automatic greeting is added).

With the flag off (default), the model receives the previous prompt byte for byte
(sha256 `804ff79d…cdd9992`, checked by `tests/test_sales.py`), and no meeting state is tracked.

## Meeting state (per call, server-side, deterministic)
Stages: `open → offered → accepted | declined | deferred`, `requested` (visitor asks to meet), `closed`.
- **Visitor signals** come from fixed patterns on the transcript (`sales.classify`). The last clause wins, so
  "yes — actually no, not now" is a deferral. Negation is handled ("I don't want a meeting"). "Yes" counts as
  consent only when the most recent reply the visitor heard was the invitation. A request for a quote, information
  or an e-mail is not consent. An explicit request to meet reopens a decline or close.
- The signal is applied when the utterance enters the history. If a speculative turn is dropped, or a turn
  is merged into the next one, its signal is never applied. The reply is prepared for the stage that results
  (pure preview), with no extra model call and no wait.
- **Nancy's invitation** counts as `offered` only when the browser reports that the whole reply finished
  playing (`playback ended`). A barge-in during the invitation leaves the stage `open`. The next prompt then
  tells Nancy not to invite again on her own, and a later "yes" is not consent.
- Only `open → offered` is possible, so Nancy cannot invite twice in one call, even if the model invites again.
- Events are keyed `(connection epoch, turn id)`. Stale, older or repeated events are rejected.
- **Reconnect:** if the browser sends `call_id` (16–64 chars `[A-Za-z0-9_-]`) in `hello`, the stage and history
  are kept in process memory for 10 min, keyed by (access session, call id). A different call, a different
  visitor or an expired entry starts clean. Nothing is written to disk. *The current frontend does not send
  `call_id`, so today every call starts clean.*
- This release only proposes meetings. No booking, calendar, e-mail or CRM action exists, and no contact
  details are requested.

## Product facts review (kit `product_context.json` vs this repo)
| Topic | Kept | Narrowed / gaps |
|---|---|---|
| UAvatar-Live | Live two-way conversation, interruption, English only in the pilot, live video with facial animation, voice-only call shows a still portrait. All of these match the project's own pilot evidence (STATUS). | No latency, capacity, uptime, custom avatar, extra language or company-data claims. Booth use stays an *example*. |
| UBOSS | Company behind UCXO and UAvatar-Live. | "business workflows, AI presenter conversations and commerce" comes from the kit's GITEX reference doc. It is **not verifiable in this repo**, and the owner should confirm it. There is no subscription or feature list. |
| UCXO | Workflow and controlled-document example, phrased as "designed to". | Sandbox ERP only. No SAP/Oracle, e-signature or compliance claims. **No UCXO source exists in this repo**: owner review needed. |
| Global | No prices, discounts, hours, dates, results or booking links. | Prices, hours and a booking route are open gaps. They are deliberately absent. |

The external sales guidance (YouTube references, call-recording notes in `REFERENCE_NOTES.md`) is not in the
prompt or the facts. The practice dialogues are not in the prompt: they are used only as tracker test
fixtures. Adding one example would need a live A/B to show that it helps.

## Activate locally
```powershell
# backend/.env (git-ignored)
SALES_NANCY=1
cd backend; python -m uav_backend.server            # log shows: "sales: Sales Nancy instructions ON"
```
For hosted staging later (not done; needs owner approval): add `SALES_NANCY=1` to the web service environment and
restart the web container only. The GPU manager, watchdog and budgets are not affected.

## Staging (ON since 2026-12-14 17:59 IST)
`SALES_NANCY=1` is in `/srv/uavatar-live-staging/private/staging.env`. Before activation, the backup was saved in `/srv/uavatar-live-staging/backup-20261214-sales/`.
- **Rollback, flag only (about 10 s, no rebuild):** check that `curl -s 172.16.1.1:8797/api/health` shows `"active_calls": 0`. Then
  `sed -i 's/^SALES_NANCY=1/SALES_NANCY=0/' /srv/uavatar-live-staging/private/staging.env &&
  cd /srv/uavatar-live-staging/app/deploy/hostinger && docker compose -p uavatar-live-staging -f compose.staging.yml up -d web`.
- **Rollback, code:** copy `backup-20261214-sales/{conversation,config,server}.py` back into `app/backend/uav_backend/`, delete
  `app/backend/uav_backend/sales.py`, restore `staging.env` from the backup, then `docker compose ... build web && ... up -d web`.

## Rollback
Set `SALES_NANCY=0`, or remove the line, then restart the backend. The default prompt and behaviour return exactly,
with no data migration, because the state was in memory only. To remove the code completely, revert
`uav_backend/sales.py`, the marked Sales Nancy blocks in `conversation.py`, `sales_store` in `server.py`,
`sales_nancy` in `config.py` and the `.env.example` lines.

## Tests (offline)
```powershell
cd backend
python -m tests.test_sales      # 227 checks: isolation, 24 kit cases, signals, barge-in, reconnect, 2 callers
python -m tests.sales_eval      # 24 cases, FIXTURE replies, kit reply screen; no model called
```
For a future authorized A/B only (paid Groq, about 48 short requests), use
`python -m tests.sales_eval --live-groq --authorized-by "<approval ref>"`. It runs each case with the flag off and on,
in fresh calls, and writes sanitized replies to `Documents/UAvatar-private/sales-eval/`. A human then grades them blind.

## Still needed before calling it working
1. Authorized Groq A/B on the 24 cases, followed by blind human grading. Count invitations out of eligible turns
   and unwanted invitations out of ineligible turns.
2. Real microphone: interruption during the invitation, a new call after a refusal, and Indian-English speakers.
3. Latency A/B: the system prompt grows from 1,784 to about 5,600 characters (about +950 tokens of prefill per
   request). This is not measured on Groq yet. The local CPU cost is about 30 µs per turn.
4. Owner review of the UBOSS and UCXO statements above.
5. Optional: have the frontend send `call_id` so a dropped socket can resume the same call.
6. Known issue outside this change: a turn interrupted after all its audio was sent is added to the history twice.
