# Nancy Sales Phase 2: local acceptance

Source: Project Mirage 30-Day Launch Playbook, page 3 (Days 8-12).
Scope: one invite-only Sales pilot, one English voice, still Nancy portrait.
No RunPod, deployment, changes to sharing, gesture training or fine-tuning.

1. Verify the local archive and separate PDF reference, synthetic/retail practice, held-out evaluation and raw audio. Extract short public product cards with named source and owner-review status; do not infer features or import raw copyright/consent-pending material.
2. Route supported product questions to fixed source-cited answers. For unknown price, rollout, integrations and unsupported feature claims, state that they are not confirmed. Tie Sales practice to eight skills separately; never turn examples into product facts. Verify fresh and follow-up phrasing through the call turn, not just unit-level retrieval.
3. Verify invite gate, microphone opt-in, captions and end-call with a still portrait. No local network exposure change for a phone test. Capture speech-to-audio, interruptions and gaps with synthetic inputs first, then physical desktop and phone. Targets: about 1 s typical and <=250 ms interruption stop; quote measurements rather than treating targets as met.
4. Prepare the fixed-audio render handoff: portrait authorization, frozen WAV, lip-sync/look/listening/interrupt acceptance and proposed stop/spend limits. Video and gesture learning stay deferred. Do not start or fund a worker.
5. Mark Phase 2 complete only after a source-matched, refusal-safe full conversation on desktop and phone, and owner sign-off on outward-facing facts. Keep the local implementation and release acceptance separate.

## Executed locally

- Full index: SQLite quick-check OK. PDF collection: 2,225 chunks from 27 PDFs; synthetic Sales: 104,834 chunks from 100,000 rows; retail: 45,656 chunks from 44,884 rows. Chunks are not row counts. Sales PDFs are largely methodology references, not authoritative UCXO feature/price documents. Raw call recordings, third-party media and holdout examples are not runtime inputs.
- Customer-facing source cards: UCXO overview, approvals, digital forms, document control, UAvatar AI and the UBOSS demo/contact route. The documents example now describes a workflow the buyer could evaluate, not a claim about product versioning, editing or access. Conservative unknown answers cover sensitive feature claims, unconfirmed pricing and live integrations. Original behavior guidance covers the eight internal Sales skill IDs; the raw archive remains separate. Source cards remain marked owner review pending.
- Synthetic call on the live loopback app: seven checks passed. The six grounded Sales turns began at 1051, 992, 1044, 962, 1056 and 912 ms (median 1018 ms). The unrelated open question using Groq started at 4792 ms. No simulated playout gaps in that sample; these are not pre-release latency statistics. The first attempt to respond to the pause embedded in the long caller question was dropped before audio.
- 32 targeted regressions and the frontend build passed. The invite path was exercised with a disposable code; valid/invalid/revoked/expired behaved as expected. The separate HTTP integration check confirms that a missing invite blocks WebSocket entry. Existing personal localhost access is unchanged. Physical device permission, output audio and echo are not verified by those tests.
- Phase 3 handoff: froze a 5.44 s mono 16 kHz stock-voice WAV, matched the local Nancy still, recorded their hashes and the listen/pause/speak/stop cue labels. Cues are a handoff, not gesture training or animation. The worker remains off. Authorization to animate the likeness, test spend and shutdown time are separate prerequisites; the cap in the roadmap is proposed only.

## Acceptance rehearsal on real devices

1. On the desktop, join Nancy Voice with headphones, mic on and camera off. Ask what UCXO does; then ask for a document control example. Confirm both captions, source links and the still portrait. No version history, permissions or automatic notifications should be claimed.
2. Say "Can UCXO connect to SAP?" and pause briefly before continuing "And what does it cost?" Check the pause isn't answered alone. Expected after both: no confirmed prices or live integration.
3. While Nancy is talking, say "Wait." Check that she stops and waits; say "No meeting, thanks." She should not offer one again. Try a standalone "mm-hm" while she's listening; no new reply should begin.
4. Repeat with speakers to check echo, then press End Call and verify the mic indicator turns off. Repeat on the authorized test phone without exposing this localhost app publicly. The current loopback URL works on the Windows machine only, not on a phone by typing the same URL.
5. Note first-audio and stop times in the call's Voice timings; record source mismatches and gaps. The reviewer signs off the exact source cards before any invite-only acceptance or deployment. Do not use private customer details on the Groq path.

## Complete local knowledge recheck

The source inventory was rechecked against the actual on-device SQLite index. No archive text was exported. The voice path now includes author-written concise coaching answers for all eight Sales skills; they point to the relevant references in the catalogue, covering DS04-DS29 separately from the audio inventory. This is a safe lookup layer, not an LLM fine-tune or a direct adaptation of every document. Buyer/product replies still use only source-controlled facts; practice data does not set product behavior or prices.

Available local requests:
- "What is objection handling?" or "How do I close a deal?" for deterministic coaching.
- "Find local sales notes about objection handling" found DS08 p14.
- "Find synthetic sales examples about sales negotiation" found DS01 row 81432.
- "Find retail examples about refund policy" found DS02 row 23888.
These last three commands return a reference only, not the example, buyer details or a new product assertion. Both indexes passed integrity checks. A general non-Sales answer still uses Groq and may exceed one second; no private reference path calls the provider.

The model-weight training decision is separate. The 7.17 GB CSV is synthetic, retail responses aren't proof of Nancy's commercial policies, and held-out cases remain evaluation only. Don't fine-tune on the raw archive as one batch. Wider training requires document and dataset permissions, product-owner approval, an explicit train/eval split, and evidence the corpus gives better answers than this retrieval path.

## Chrome recheck (latest)

The verify-nancy-phase2.mjs script passed in real Chromium on Windows at desktop (1366 x 768) and phone viewport (390 x 844). This used a generated fake microphone, not first-person audio or a physical phone. Both flows passed: no mic access before click, optional camera unused, full still portrait fit, local voice and captions, official document-control source link, safe price/SAP answer, local objection coaching, caller name recall, and End Call shutting down the mic tracks. Desktop verified audible interruption at 216 ms. The six measured grounded/coaching replies began in 1.13-1.52 seconds (median 1.23 s). No synthesized playout gaps appeared on the five completed measured answers. Open-ended Groq timing was not re-benchmarked in Chromium. 34 offline regressions and the frontend build passed. Physical-device acceptance and owner review remain unevidenced.

## Product cards: ready for owner review

The three first-party pages below returned HTTP 200 on the Windows checkout. Their visible product descriptions support the narrowly phrased replies. This technical check does not approve the replies for an external invite-only pilot.

| Card(s) | What Nancy can say | Source and limits |
| --- | --- | --- |
| UCXO-OVERVIEW-01, UCXO-RECORDS-01, UCXO-FORMS-01 | UCXO helps manage business workflows, approvals, documents, digital forms and records. A safety procedure is an example of the buyer's workflow to evaluate. | [UCXO](https://ubossai.com/products/ucxo); describes URecords, UForms, UApprove and document/SOP workflows. No claim about exact permissions, automation rules, certifications, prices or SAP/Oracle connection. |
| UAVATAR-OVERVIEW-01 | UAvatar AI is a digital avatar for human-AI interaction. The current local call is voice-only. | [UAvatar AI](https://ubossai.com/products/ai-avatar); no promise of live-render availability, quality or latency. |
| UBOSS-DEMO-01 | A demo can be requested via the UBOSS contact page. Nancy cannot book it in this call. | [UBOSS contact](https://ubossai.com/contact); no promised callback, availability, schedule or terms. |

Owner sign-off and physical device calls are separate from this audit. For a quick real-device acceptance run, test document control, interrupt with "Wait", ask about price and SAP, and end the call. Mark laptop and phone separately; note echo, clipped audio or a wrong product claim. Owner can approve the narrow claims above or identify what to change. For Android, Chrome USB forwarding of the device's 5173 to the Windows machine's 127.0.0.1:5173 allows a local-only test without exposing the backend. iPhone requires a separate approved device-access path.

## Framing and browser control recheck
Desktop actual call frame 1324 x 496; phone viewport actual call frame 364 x 562. In both, the full 1672 x 941 image is centered and contains without clipping, while the same image fills the background. Retested the cited link's clickability without navigating externally. Synthetic Chrome calls passed in both layouts, six supported replies at 1.07-1.33 s median 1.11 s, with desktop interruption stop at 214 ms. This is not real-device timing.

## Language response regression recheck

The local call path passed the fixed 14 known questions and 24 further now-known variations after adding explicit limits for bookings, pricing, live integration, refusals and Nancy's AI identity. This grade used injected English transcripts and the real turn-handling code; it is separate from CPU model-only generation and audio recognition. Another 16-probe transfer set found 4/16 locally covered under the same strict grade; it did not evaluate actual Groq replies on the other turns. Do not treat 14/14 on the known cases as release acceptance.

Chrome passed the separate synthetic desktop video-rehearsal and phone-size voice runs, including source links, camera/mic controls, name recall and the added identity, booking and refusal voice checks on desktop. The later restart and desktop recheck returned 817 local test frames and 235 ms interruption stop while CPU training was active. The visual feed is still a rehearsal graphic, not an animated Nancy. The physical laptop/phone checks and approval of outward-facing facts remain open.

## Local implementation closeout (December 21)

- Both local SQLite indexes passed integrity checks in read-only mode: 2,225 PDF chunks and 152,715 chunks in the full reference index. Indexing is retrieval, not parameter training on every document.
- Conversation policy now handles more booking-status and pricing/compatibility paraphrases, AI identity, and refusing outreach without losing a separately requested Forms explanation. The user's refusal still persists in call state. This never makes a booking or sends messages.
- Transcript-driven regression: 14/14 original, 24/24 variants, 16/16 prior transfer (previously 4/16), 18/18 stress cases, and 12/12 additional mixed cases after the routing fixes (84/84 total). These cases were now known to the application engineer and count as regression rather than fresh release evidence. The CPU language adapter's grades are separate.
- Backend: 41 automated tests passed; frontend type check/production build passed; Git whitespace check passed. No run started RunPod or GPU rendering. Fixes are in the local checkout only.
- Personal acceptance: use http://127.0.0.1:5173/ on the connected laptop. Ask for a UCXO document-control example; while Nancy is speaking say “Wait”; then say “Can you confirm SAP integration and the price?” and press End Call. Verify the source, safe unconfirmed answer, no echo, and that the mic turns off. Repeat on the physical phone and record its device type, browser and outcome. A phone-sized Chrome viewport does not satisfy the physical-phone check.
- Product owner: review the narrow fact cards above, especially the wording of document control and the demo route, before releasing an invite-only pilot. This approval is not implied by an automated pass. Preview and voice are local; first real photoreal animated clip and render-worker testing are later and need separate approval.

The end-to-end Chrome run exercised the real free-plan Groq path on one synthetic general question. Its first audio took 3.25 s; grounded/coaching turns on the same run took 1.02-1.43 s. Desktop interruption stopped in 193 ms; completed turns showed no playback gap in that sample. A real phone, a broad open-domain benchmark and a real animated renderer are not established by this run.

## Product introduction follow-up

The owner approved the prior scoped product-answer wording for the invite-only Sales pilot, not launch, spend, or wider claims. A subsequent hands-on video rehearsal reported that short company/product questions sometimes fell into the unverified-feature response. The Windows checkout now resolves the UBoss company overview, UCXO and UAvatar product definitions, alternate spoken brand spellings, and the eight UCXO modules via local sourced facts. New company/module descriptions are local review candidates; the original scope of release approval is unchanged.

Verified public references: https://ubossai.com/, https://ucxo.ai/, https://ubossai.com/products/ucxo and https://ubossai.com/products/ai-avatar. https://www.uboss.com/ describes an unrelated cloud services portal and is excluded. No archive fine-tune, new provider use, real renderer or paid compute was required for this factual routing fix. Use UAV_TEST_BRANDS=1 with the Chrome rehearsal to verify three spoken definitions, source links, and the existing price/ERP negative control.
